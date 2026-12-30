"""移行元（vCenter）の設定の読み取りと、OVF の確認。変更系の処理は実装しない"""
import ipaddress, json, re
import xml.etree.ElementTree as ET
from common import ConfigError, MAC_RE, MAX_DISKS, Refuse, Stop, gib
from messages import N, t

FORM = N("/DATACENTER/vm/FOLDER/VM")


def target_name(raw, given=None):
    name = given or re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", name) or len(name) > 50:
        raise ConfigError(t("The destination VM name \"{name}\" cannot be used. Use --target-name to specify a name of up to 50 lowercase letters, digits, and hyphens", name=name))
    return name


def check_path(p):
    """移行元の VM の指定が、フルパスの形式かを確認する"""
    if re.search(r"[*?\[\]\\]", p) or not re.fullmatch(r"(/[^/]+)+/vm(/[^/]+)+", p):
        raise Refuse((t("The source VM is not specified by its full path"), t("Input: {p}", p=p), [t("Use the following format. If there are several folder levels, include all of them"), f"  {t(FORM)}", t("The characters * ? [ ] \\ cannot be used")]))
    return p


def pick_vm(doc, path):
    """govc vm.info -json の出力から、1台だけを取り出す。なければ None"""
    vms = doc.get("virtualMachines") if isinstance(doc, dict) else None
    if not vms:
        if isinstance(doc, dict) and "VirtualMachines" in doc: raise Stop(t("This version of govc is not supported. Use version 0.56"))
        return None
    if len(vms) > 1: raise Stop(t("{count} VMs match \"{path}\"", path=path, count=len(vms)))
    if not vms[0].get("config"): raise Stop(t("Cannot read the settings of the VM. Check the permissions and the connection state of the VM"))
    if vms[0]["config"]["name"] != path.rsplit("/", 1)[-1]: raise Stop(t("The name of the VM that was read is different: {name}", name=vms[0]['config']['name']))
    return vms[0]


def needs_portgroups(v):
    return any("macAddress" in d and not (d.get("backing") or {}).get("deviceName") and ((d.get("backing") or {}).get("port") or {}).get("portgroupKey")
               for d in v["config"]["hardware"]["device"])


def usable_ip(g):
    """VMware Tools が通知した IPv4 のうち、最初の1つ。リンクローカルと IPv6 は、起動の確認に使用できないため除外する"""
    for x in [g.get("ipAddress")] + [i for n in g.get("net") or [] for i in n.get("ipAddress") or []]:
        try: a = ipaddress.ip_address(x or "")
        except ValueError: continue
        if a.version == 4 and not (a.is_link_local or a.is_loopback): return str(a)
    return None


def parse_vm(v, cfg, name, portgroups):
    """移行元の設定を整理する。err があれば停止する。warn は管理者への通知"""
    c = v["config"]; hw = c["hardware"]; rt = v.get("runtime") or {}; sm = v.get("summary") or {}
    dev = {d["key"]: d for d in hw["device"]}; err, warn, disks, nics, snap, state = [], [], [], [], [], []; tpm = bool((sm.get("config") or {}).get("tpmPresent"))          # snap・state：err のうち、スナップショットと、接続の状態が理由のもの
    order = ["scsi", "sata", "ide", "nvme"]
    for d in hw["device"]:
        label = (d.get("deviceInfo") or {}).get("label", t("Device {key}", key=d['key'])); b = d.get("backing") or {}; typ = d.get("_typeName", "")
        if "capacityInBytes" in d:
            ctl = dev.get(d.get("controllerKey"), {}); cl = (ctl.get("deviceInfo") or {}).get("label", "").lower()
            kind = next((k for k in order if k in cl), "?")
            if kind == "?": err.append(t("{label}: the controller type cannot be identified ({controller})", label=label, controller=cl or t("no name")))
            if b.get("sharing", "sharingNone") not in ("", "sharingNone") or ctl.get("sharedBus", "noSharing") != "noSharing": err.append(t("{label}: shared disk", label=label))
            if "compatibilityMode" in b or "lunUuid" in b: err.append(t("{label}: RDM (raw device mapping)", label=label))
            if b.get("parent"): snap.append(t("{label}: delta disk (snapshot or linked clone)", label=label))
            mode = b.get("diskMode", "")
            if mode == "independent_nonpersistent": err.append(t("{label}: independent disk (nonpersistent)", label=label))
            elif mode.startswith("independent"): warn.append(t("{label}: independent disk ({mode})", label=label, mode=mode))
            if b.get("keyId"): err.append(t("{label}: encrypted disk", label=label))
            disks.append({"sort": (order.index(kind) if kind in order else 9, ctl.get("busNumber", 0), d.get("unitNumber") or 0),
                          "size": int(d["capacityInBytes"]), "label": label, "kind": kind, "key": d["key"], "file": b.get("fileName") or "", "ctl": (ctl.get("deviceInfo") or {}).get("summary") or cl})
        elif "macAddress" in d:
            net = b.get("deviceName"); key = (b.get("port") or {}).get("portgroupKey")
            if not net and key: net = portgroups.get(key, key)
            if not net: err.append(t("{label}: the connected network cannot be identified", label=label))
            mac = d["macAddress"].lower()
            if not MAC_RE.fullmatch(mac): err.append(t("{label}: the format of the MAC address is invalid", label=label))
            if not (d.get("connectable") or {}).get("startConnected", True): warn.append(t("{label}: not connected at power-on at the source. It will be connected at the destination", label=label))
            nics.append({"mac": mac, "net": net, "label": label, "pg": key})
        elif typ == "VirtualTPM" or re.search(r"\bTPM\b", label, re.I): tpm = True
        elif typ == "VirtualPCIPassthrough" or re.search(r"PCI device|vGPU", label, re.I): err.append(t("{label}: PCI passthrough or vGPU", label=label))
        elif re.search(r"USB (?!.*controller)|Serial port|Parallel port", label, re.I): warn.append(t("{label}: device not migrated", label=label))
    disks.sort(key=lambda x: x["sort"])
    if tpm: err.append(t("Virtual TPM: its data cannot be migrated"))
    if c.get("template"): err.append(t("This is a template, not a VM"))
    if v.get("snapshot"): snap.append(t("The VM has snapshots"))
    if rt.get("consolidationNeeded"): snap.append(t("The disks need consolidation (snapshot data remains)"))
    if c.get("keyId"): err.append(t("Encrypted VM"))
    if rt.get("connectionState", "connected") != "connected": state.append(t("The connection state with vCenter is not normal ({state})", state=rt['connectionState']))
    if not disks: err.append(t("The VM has no disks"))
    if len(disks) > MAX_DISKS: err.append(t("The VM has {count} disks (up to {limit} are supported)", count=len(disks), limit=MAX_DISKS))
    if len(disks) > 1: warn.append(t("{count} disks: {label} is treated as the boot disk. The order is checked against the OVF after the export", count=len(disks), label=disks[0]['label']))
    boot = [x["deviceKey"] for x in (c.get("bootOptions") or {}).get("bootOrder") or [] if "deviceKey" in x and "capacityInBytes" in dev.get(x["deviceKey"], {})]
    if boot and disks and boot[0] != disks[0]["key"]: err.append(t("The first device in the boot order is not {label}. This version does not support it", label=disks[0]['label']))
    if not nics: warn.append(t("The VM has no NICs"))
    macs = [n["mac"] for n in nics]
    if len(set(macs)) != len(macs): err.append(t("MAC addresses are duplicated in the VM"))
    if (c.get("cpuAllocation") or {}).get("reservation") or (c.get("memoryAllocation") or {}).get("reservation"): warn.append(t("CPU and memory reservations: not migrated"))
    if c.get("nestedHVEnabled"): warn.append(t("Nested virtualization: not migrated"))
    fw = c.get("firmware")
    if fw not in ("efi", "bios"): err.append(t("The firmware type cannot be identified ({firmware})", firmware=fw))
    gid = c.get("guestId", ""); win = gid.lower().startswith("win")
    if not win and not re.match(r"rhel|redhat|centos|oraclelinux|fedora|debian|ubuntu|sles|suse|opensuse", gid.lower()):
        warn.append(t("OS type {guest}: check whether virt-v2v supports this OS", guest=gid))
    if win:
        for n in nics:
            if n["mac"] not in cfg["windowsStaticIPs"]: warn.append(t("{label} ({mac}): no static IP address is specified for Windows. If Windows uses a static IP address, the setting is lost after the migration", label=n['label'], mac=n['mac']))
        warn.append(t("Windows: if BitLocker is enabled, turn it off before the migration. Do not use fast startup or hibernation, and shut down completely"))
    cps = hw.get("numCoresPerSocket") or 1
    if hw["numCPU"] % cps: err.append(t("The number of CPUs is not divisible by the cores per socket"))
    if name != c["name"]: warn.append(t("The destination VM name is {name} (source: {name2})", name=name, name2=c['name']))
    total = sum(d["size"] for d in disks); used = ((sm.get("storage") or {}).get("committed")) or total
    g = v.get("guest") or {}; text = " ".join((c.get("annotation") or "").split())
    drop = [(t("Setting that exposes disk UUIDs to the guest OS"), t("Enabled"))] if (c.get("flags") or {}).get("diskUuidEnabled") else []
    drop += [(t("Notes of the VM"), text[:200])] if text else []
    drop += [((d.get("deviceInfo") or {}).get("label", t("Device")), (d.get("deviceInfo") or {}).get("summary", "")) for d in hw["device"] if re.search(r"CD/DVD|Floppy drive|Serial port|Parallel port|USB (?!.*controller)", (d.get("deviceInfo") or {}).get("label", ""), re.I)]
    return dict(drop=drop, host=(rt.get("host") or {}).get("value"), ip=usable_ip(g), tools=g.get("toolsRunningStatus") == "guestToolsRunning", raw=c["name"], name=name, uuid=c["uuid"], id=c.get("instanceUuid") or c["uuid"], sockets=hw["numCPU"] // cps, cores=cps, mem=hw["memoryMB"], efi=fw == "efi",
                sb=bool(fw == "efi" and (c.get("bootOptions") or {}).get("efiSecureBootEnabled")), win=win, guest=gid, disks=disks, nics=nics,
                power=rt.get("powerState", t("unknown")), change=c.get("changeVersion"), total=total, export_max=int(min(used, total) * 1.05), err=snap + state + err, snap=snap, state=state, warn=warn)


def ovf_nics(path):
    """OVF から NIC の種類を順に返す（govc の vm.info には含まれない）"""
    try: root = ET.parse(path).getroot()
    except (OSError, ET.ParseError): return []
    items = [{x.tag.rsplit("}", 1)[-1]: (x.text or "").strip() for x in e} for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "Item"]
    return [f.get("ResourceSubType", t("unknown")) for f in items if f.get("ResourceType") == "10"]


def parse_ovf(path):
    """OVF のディスクを、記載順に返す（virt-v2v はこの順に sda、sdb … へエクスポートする）"""
    def ln(e): return e.tag.rsplit("}", 1)[-1]
    def attr(e, n): return next((v for k, v in e.attrib.items() if k.rsplit("}", 1)[-1] == n), None)
    try: root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e: raise Stop(t("Cannot read the OVF: {error}", error=e))
    files = {attr(e, "id"): attr(e, "href") for e in root.iter() if ln(e) == "File"}; caps = {}
    for e in root.iter():
        if ln(e) == "Disk" and attr(e, "diskId"):
            u = (attr(e, "capacityAllocationUnits") or "byte").replace(" ", ""); m = re.fullmatch(r"byte(?:\*2\^(\d+))?", u)
            if not m: raise Stop(t("The unit of a disk in the OVF cannot be identified: {unit}", unit=u))
            caps[attr(e, "diskId")] = (int(attr(e, "capacity")) * 2 ** int(m[1] or 0), files.get(attr(e, "fileRef")))
    out = []
    for it in root.iter():
        if ln(it) != "Item": continue
        f = {ln(x): (x.text or "").strip() for x in it}
        if f.get("ResourceType") != "17": continue
        did = f.get("HostResource", "").rsplit("/", 1)[-1]
        if did not in caps: raise Stop(t("The file of a disk in the OVF ({disk}) cannot be identified", disk=f.get('ElementName')))
        out.append({"label": f.get("ElementName", ""), "size": caps[did][0], "file": caps[did][1]})
    return out


def check_ovf_order(ovf, disks):
    """OVF のディスクの順序と、PVC の割り当ての順序を照合する。不一致の場合は停止する（誤った PVC への書き込みを防止）"""
    want, got = [d["size"] for d in disks], [d["size"] for d in ovf]
    if want != got: raise Stop(t("The order or capacity of the disks in the OVF does not match the settings of the source (settings {want} / OVF {got}). This version does not support it", want=want, got=got))
    num = lambda x: (re.findall(r"\d+", x["label"]) or [None])[-1]
    dup = [i for i, d in enumerate(disks) if want.count(d["size"]) > 1]
    if any(num(ovf[i]) != num(disks[i]) for i in dup):
        raise Stop(t("Some disks have the same capacity, so the order of the disks in the OVF cannot be confirmed against the settings of the source. This version does not support it"))


def find_same_name(r, path):
    """同名の VM のパスを検索する（指定したパスになかったときの参考）"""
    try: return [x.strip() for x in r.read("govc", "find", "/", "-type", "m", "-name", path.rsplit("/", 1)[-1]).splitlines() if x.strip()]
    except Stop: return []


def get(r, path):
    try: v = pick_vm(json.loads(r.read("govc", "vm.info", "-json", path) or "{}"), path)
    except Stop as e:
        if "not found" not in str(e): raise
        v = None
    if v: return v
    near = find_same_name(r, path)
    raise Refuse((t("The source VM was not found"), t("Source: {path}\nThe name or folder may have changed after the list was displayed.", path=path), [t("Select \"Migrate\" again. The list is read from vCenter again")] + [t("For reference, a VM with the same name is at: {value}", value=x) for x in near[:5]]))


def power(r, path): return (get(r, path).get("runtime") or {}).get("powerState", t("unknown"))          # 電源の状態だけを読む


def read(r, path, cfg, name):
    """移行元の設定を読み、整理して返す"""
    v = get(r, path); pg = {}
    if needs_portgroups(v):
        for p in r.read("govc", "find", "/", "-type", "DistributedVirtualPortgroup").splitlines():
            if p.strip(): pg[r.read("govc", "object.collect", "-s", p, "key").strip()] = p.rsplit("/", 1)[-1]
    s = parse_vm(v, cfg, name, pg); used, how = disk_used(r, s)
    s.update(path=path, export_max=int(min(used, s["total"]) * 1.05), used_from=how); return s


def vlans(r, s):
    """移行元のポートグループの VLAN ID を、{ポートグループ名: VLAN ID} で返す。不明な場合は None"""
    out = {n["net"]: None for n in s["nics"]}
    def walk(x):
        if isinstance(x, dict):
            if "vlanId" in x and x.get("name") in out: yield x["name"], x["vlanId"]
            for v in x.values(): yield from walk(v)
        elif isinstance(x, list):
            for v in x: yield from walk(v)
    if s["host"] and any(not n["pg"] for n in s["nics"]):
        try: out.update(walk(json.loads(r.read("govc", "object.collect", "-json", f"HostSystem:{s['host']}", "config.network.portgroup"))))
        except (Stop, ValueError): pass
    for n in s["nics"]:
        if not n["pg"]: continue
        try: v = r.read("govc", "object.collect", "-s", f"DistributedVirtualPortgroup:{n['pg']}", "config.defaultPortConfig.vlan.vlanId").strip()
        except Stop: continue
        if v.isdigit(): out[n["net"]] = int(v)
    return out


def disk_used(r, s):
    """ディスクの使用量を、データストアの実際のファイルサイズから算出する。vCenter の統計（committed）は更新が遅れ、実際より小さい値になる場合がある。特定できない場合は、ディスクの容量の合計とみなす（多めに見積もる）"""
    n = 0
    for d in s["disks"]:
        m = re.fullmatch(r"\[(.+?)\] (.+)", d["file"])
        try: f = json.loads(r.read("govc", "datastore.ls", "-l", "-json", "-ds", m[1], m[2]))[0]["file"] if m else []
        except (Stop, ValueError, LookupError, TypeError): f = []
        if len(f or []) != 1 or not f[0].get("fileSize"): return s["total"], t("total capacity of the disks, because the used space is not available")
        n += int(f[0]["fileSize"])
    return n, t("based on {size} used in the datastore", size=gib(n))


def inventory(r):
    """vCenter にある VM の一覧を（{フォルダ: [（VM 名, パス, 稼働中か）]}, フォルダの外にあり選択できない台数）で返す。テンプレートは除外する"""
    find = lambda *a: [x.strip() for x in r.read("govc", "find", "/", "-type", "m", *a).splitlines() if x.strip()]
    every = find(); on = set(find("-runtime.powerState", "poweredOn")); tpl = set(find("-config.template", "true")); out = {}; skip = 0
    for p in sorted(every):
        folder, _, name = p.rpartition("/")
        if p in tpl: continue
        if re.fullmatch(r"(/[^/]+)+/vm(/[^/]+)*", folder): out.setdefault(folder, []).append((name, p, p in on))
        else: skip += 1          # vApp の中の VM など
    return dict(sorted(out.items())), skip


def place(path):
    """フルパスを（データセンター, フォルダー）に分ける"""
    dc, _, rest = path.partition("/vm/"); return dc, rest.rpartition("/")[0]
