"""PVC・Pod の定義と、VM の定義の合成・修正・照合"""
import copy, json
import config
from common import DISK_BUS, NIC_MODEL, Stop, VMSPEC, Y_BEGIN, Y_END, qty
from messages import join, t


VCT = "harvesterhci.io/volumeClaimTemplates"


def pvc_names(s): return [f"{s['name']}-disk{i}" for i in range(len(s["disks"]))]
def pod_name(s): return f"{s['name']}-v2v"


def nic_names(s, cfg):
    """移行先の NIC の名前。指定がなければ nic-0、nic-1 …"""
    given = cfg.get("nicNames") or []; return [given[i] if i < len(given) else f"nic-{i}" for i in range(len(s["nics"]))]


def meta(name, cfg): return {"name": name, "namespace": cfg["namespace"]}


def build_pvcs(s, cfg):
    return [{"apiVersion": "v1", "kind": "PersistentVolumeClaim", "metadata": meta(n, cfg),
             "spec": {"accessModes": [cfg["accessMode"]], "volumeMode": "Block", "storageClassName": cfg["storageClass"],
                      "resources": {"requests": {"storage": str(d["size"])}}}} for n, d in zip(pvc_names(s), s["disks"])]


def disk_notes(s, cfg):
    """VM に設定する、ディスク（PVC）のテンプレート情報。Harvester UI で作成した VM と同じ形式で、Harvester がストレージ移行などで使用する。値は PVC の定義と同じ"""
    return {VCT: json.dumps([{"metadata": {"name": p["metadata"]["name"]}, "spec": p["spec"]} for p in build_pvcs(s, cfg)], separators=(",", ":"))}


def build_pod(s, cfg):
    n = s["name"]; out = "/var/tmp/v2v"; count = len(s["disks"])
    macs = "".join(f"--mac {x['mac']}:ip:{cfg['windowsStaticIPs'][x['mac']]} " for x in s["nics"] if s["win"] and x["mac"] in cfg["windowsStaticIPs"])
    links = "\n".join(f"ln -s /dev/block{i} {out}/{n}-sd{chr(97 + i)}" for i in range(count))
    # 変換後に、出力先がブロックデバイスへのリンクのままかを確認する（別のファイルに書き込まれた場合、PVC が空のまま正常終了と判定されるため）
    script = (f"set -e\nmkdir -p {out}\n{links}\nset +e\nvirt-v2v {macs}-i ova /ova/{n}.ova -o kubevirt -os {out} -on {n}\nrc=$?\necho V2V_RC=$rc\n[ $rc = 0 ] || exit $rc\n"
              f"c=0\nfor f in {out}/{n}-sd*; do\n  [ -L \"$f\" ] || {{ echo \"NG: ${{f}} was written as a file, not to the PVC\"; exit 91; }}\n  c=$((c+1))\ndone\n"
              f"[ $c = {count} ] || {{ echo \"NG: the number of disks does not match (${{c}})\"; exit 92; }}\n"
              f"echo {Y_BEGIN}\ncat {out}/{n}.yaml || exit 93\necho {Y_END}\n")
    return {"apiVersion": "v1", "kind": "Pod", "metadata": meta(pod_name(s), cfg),
            "spec": {"restartPolicy": "Never", "nodeSelector": {"kubevirt.io/schedulable": "true"},
                     "containers": [{"name": "virt-v2v", "image": cfg["v2vImage"], "securityContext": {"privileged": True},
                                     "resources": {"requests": {"cpu": "1", "memory": "1Gi", "devices.kubevirt.io/kvm": "1"}, "limits": {"cpu": "4", "memory": "8Gi", "devices.kubevirt.io/kvm": "1"}},
                                     "env": [{"name": "LIBGUESTFS_BACKEND", "value": "direct"}], "command": ["sh", "-c"], "args": [script],
                                     "volumeDevices": [{"name": f"disk{i}", "devicePath": f"/dev/block{i}"} for i in range(count)],
                                     "volumeMounts": [{"name": "ova", "mountPath": "/ova", "readOnly": True}]}],
                     "volumes": [{"name": f"disk{i}", "persistentVolumeClaim": {"claimName": p}} for i, p in enumerate(pvc_names(s))]
                     + [{"name": "ova", "nfs": {"server": cfg["nfsServer"], "path": cfg["nfsPath"], "readOnly": True}}]}}


def spec_pod(s, cfg, name, digest):
    """vm-import-controller の関数を呼び出すプログラムを実行する Pod（特権なし）。プログラムは OVA の格納先から読み込む。資格情報はマニフェストに記載せず、実行時に標準入力で渡す"""
    script = f"set -e\ncp /ova/{name} /tmp/{VMSPEC}\necho '{digest}  /tmp/{VMSPEC}' | sha256sum -c -\nchmod 755 /tmp/{VMSPEC}\ntouch /tmp/ready\nexec sleep 600\n"
    return {"apiVersion": "v1", "kind": "Pod", "metadata": meta(f"{s['name']}-vmspec", cfg),
            "spec": {"restartPolicy": "Never", "activeDeadlineSeconds": 1800, "automountServiceAccountToken": False,
                     "containers": [{"name": "vmspec", "image": cfg["v2vImage"], "command": ["sh", "-c"], "args": [script], "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
                                     "readinessProbe": {"exec": {"command": ["test", "-f", "/tmp/ready"]}, "periodSeconds": 1}, "resources": {"requests": {"cpu": "100m", "memory": "128Mi"}, "limits": {"cpu": "1", "memory": "512Mi"}},
                                     "volumeMounts": [{"name": "ova", "mountPath": "/ova", "readOnly": True}]}],
                     "volumes": [{"name": "ova", "nfs": {"server": cfg["nfsServer"], "path": cfg["nfsPath"], "readOnly": True}}]}}


def official_input(s, cfg, folder):
    """vm-import-controller の入力リソース（VirtualMachineImport）を生成する。手動入力値を格納する。クラスターには作成しない"""
    nets = list(dict.fromkeys(n["net"] for n in s["nics"]))
    return {"apiVersion": "migration.harvesterhci.io/v1beta1", "kind": "VirtualMachineImport", "metadata": {"name": s["name"], "namespace": cfg["namespace"]},
            "spec": {"virtualMachineName": s["raw"], "folder": folder, "storageClass": cfg["storageClass"], "networkMapping": [{"sourceNetwork": n, "destinationNetwork": cfg["networks"][n], "networkInterfaceModel": NIC_MODEL} for n in nets]},
            "status": {"importedVirtualMachineName": s["name"]}}


def merge(vic, v2v, s, cfg):
    """vm-import-controller と virt-v2v の定義を合成する。計算するのは、vCPU の合計だけ"""
    try:
        vm = copy.deepcopy(vic); vm.pop("status", None); vm["metadata"] = {k: vic["metadata"][k] for k in ("name", "namespace", "labels") if vic["metadata"].get(k)}; vm["metadata"]["annotations"] = disk_notes(s, cfg)
        (vm["spec"]["template"].get("metadata") or {}).pop("creationTimestamp", None); spec = vm["spec"]["template"]["spec"]; d = spec["domain"]; w = v2v["spec"]["template"]["spec"]; wd = w["domain"]
        # 1ソケットに集約する。Harvester v1.8.2 は、ソケット数の上限（maxSockets）を 1 に書き換え、2ソケット以上の VM の作成を拒否する
        d["cpu"].update(sockets=1, cores=wd["cpu"].get("sockets", 1) * wd["cpu"].get("cores", 1)); mem = wd["resources"]["requests"]["memory"]; d["memory"]["guest"] = mem; d["resources"]["limits"]["memory"] = mem
        names = pvc_names(s); disks, vols = wd["devices"]["disks"], w["volumes"]
        if [x["name"] for x in disks] != [x["name"] for x in vols] or len(vols) != len(names) or any(not x["hostDisk"]["path"].endswith(f"-sd{chr(97 + i)}") for i, x in enumerate(vols)): raise Stop(t("The disks in the virt-v2v definition do not match the order of the PVCs"))
        d["devices"]["disks"] = [{**x, "bootOrder": i + 1} for i, x in enumerate(disks)]            # 採番の規則は、vm-import-controller と同じ
        spec["volumes"] = [{"name": x["name"], "persistentVolumeClaim": {"claimName": n}} for x, n in zip(vols, names)]
        ifs = d["devices"].get("interfaces") or []; new = dict(zip([i["name"] for i in ifs], nic_names(s, cfg)))          # NIC の名前だけを置き換える（MAC アドレスと接続先は変更しない）
        for x in ifs + (spec.get("networks") or []): x["name"] = new[x["name"]]
        if wd["devices"].get("useVirtioTransitional"): d["devices"]["useVirtioTransitional"] = True        # 古い OS のドライバー向け
        # timezone の名前では反映されないため、秒で指定する（実環境で確認）
        if s["win"]: d["clock"] = {"utc": {"offsetSeconds": cfg["utcOffset"]}}
        return vm
    except (KeyError, TypeError, AttributeError) as e: raise Stop(t("The format of the definition from vm-import-controller or virt-v2v is not as expected ({name}: {error})", name=type(e).__name__, error=e))


def check_values(vm, s, cfg):
    """定義の値を、vCenter の設定と照合する。（項目, 移行元, 移行先, 一致したか, 説明, 定義の場所）を返す"""
    f = facts(vm); spec = vm["spec"]["template"]["spec"]; d = spec["domain"]; dv = d["devices"]; ifs = dv.get("interfaces") or []; net = {n["name"]: (n.get("multus") or {}).get("networkName") for n in spec.get("networks") or []}; c = d.get("cpu") or {}
    sock, core = c.get("sockets", 1), c.get("cores", 1); n = sock * core * c.get("threads", 1); want = s["sockets"] * s["cores"]; lim = (d.get("resources") or {}).get("limits") or {}
    same = (sock, core) == (s["sockets"], s["cores"])
    rows = [(t("CPU (total vCPUs)"), want, n, n == want, "", "domain.cpu"), (t("CPU topology (sockets x cores)"), f"{s['sockets']}×{s['cores']}", f"{sock}×{core}", n == want, "" if same else t("The total is the same. Consolidated into one socket"), "domain.cpu.sockets"),
            (t("CPU limit"), want, lim.get("cpu"), str(lim.get("cpu")) == str(want), "", "domain.resources.limits.cpu"),
            (t("Memory"), f"{s['mem']} MiB", (d.get("memory") or {}).get("guest"), f["memory"] == s["mem"] * 2 ** 20, "", "domain.memory.guest"), (t("Memory limit"), f"{s['mem']} MiB", lim.get("memory"), qty(lim.get("memory", 0)) == s["mem"] * 2 ** 20, "", "domain.resources.limits.memory"),
            (t("Firmware"), "UEFI" if s["efi"] else "BIOS", f["firmware"], f["firmware"] == ("UEFI" if s["efi"] else "BIOS"), "", "domain.firmware.bootloader"),
            (t("Secure Boot"), t("Enabled") if s["sb"] else t("Disabled"), t("Enabled") if f["secureBoot"] else t("Disabled"), f["secureBoot"] == s["sb"], "", "domain.firmware.bootloader.efi.secureBoot")]
    vols = [(v.get("persistentVolumeClaim") or {}).get("claimName") for v in spec.get("volumes") or []]; names = pvc_names(s)
    rows.append((t("Number of disks"), len(names), len(dv.get("disks") or []), len(dv.get("disks") or []) == len(names) == len(vols), "", "devices.disks"))
    for i, (x, p) in enumerate(zip(s["disks"], names)):
        bus = ((dv.get("disks") or [{}] * (i + 1))[i].get("disk") or {}).get("bus") if i < len(dv.get("disks") or []) else None
        rows += [(t("Disk {i} location", i=i), x["file"] or x["label"], f"PVC {vols[i] if i < len(vols) else t("None")}", i < len(vols) and vols[i] == p, t("The data was converted and written by virt-v2v"), f"volumes[{i}]"), (t("Disk {i} bus", i=i), x["ctl"], bus, bus == DISK_BUS, t("Matches the driver installed by virt-v2v"), f"devices.disks[{i}].disk.bus")]
    rows.append((t("Number of NICs"), len(s["nics"]), len(ifs), len(ifs) == len(s["nics"]), "", "devices.interfaces"))
    for i, x in enumerate(s["nics"]):
        y = ifs[i] if i < len(ifs) else {}; got = net.get(y.get("name"))
        want = nic_names(s, cfg)[i]; rows.append((t("NIC{i} name", i=i), "", y.get("name"), y.get("name") == want and want in net, t("As entered"), f"devices.interfaces[{i}].name"))
        rows += [(t("NIC{i} MAC address", i=i), x["mac"], (y.get("macAddress") or t("None")).lower(), (y.get("macAddress") or "").lower() == x["mac"], "", f"devices.interfaces[{i}].macAddress"), (t("NIC{i} network", i=i), x["net"], got, got == cfg["networks"].get(x["net"]), t("As entered in the network mapping"), f"networks[{i}].multus.networkName"),
                 (t("NIC{i} model", i=i), "", y.get("model"), y.get("model") == NIC_MODEL and "bridge" in y, t("Matches the driver installed by virt-v2v"), f"devices.interfaces[{i}].model")]
    if s["win"]: rows.append((t("UTC offset of the clock (seconds)"), t("Local time"), f["clock"], f["clock"] == cfg["utcOffset"], t("Applied only to Windows. UTC offset {label}", label=config.offset_label(cfg)), "domain.clock.utc.offsetSeconds"))
    return [(a, str(b), str(c_), bool(ok), why, p) for a, b, c_, ok, why, p in rows]


def facts(vm):
    """VM の定義から、照合に使用する値を取り出す"""
    spec = vm["spec"]["template"]["spec"]; d = spec["domain"]; bl = (d.get("firmware") or {}).get("bootloader") or {}
    return {"memory": qty((d.get("memory") or {}).get("guest", "")), "firmware": "UEFI" if "efi" in bl else "BIOS", "secureBoot": "efi" in bl and bool((bl["efi"] or {}).get("secureBoot", True)), "clock": ((d.get("clock") or {}).get("utc") or {}).get("offsetSeconds"),
            "evictionStrategy": spec.get("evictionStrategy"), "runStrategy": vm["spec"].get("runStrategy"), "vmName": (vm["spec"]["template"]["metadata"].get("labels") or {}).get("harvesterhci.io/vmName")}


def auto_values(vm, labels):
    """マニフェストで指定せず、クラスターが自動設定した値。labels：VM のネットワークを使用できるノードのラベル。（項目, 入った値, 問題がある場合はその内容, 定義の場所）を返す"""
    spec = vm["spec"]["template"]["spec"]; d = spec["domain"]; fw = d.get("firmware") or {}; m = (d.get("machine") or {}).get("type")
    terms = (((spec.get("affinity") or {}).get("nodeAffinity") or {}).get("requiredDuringSchedulingIgnoredDuringExecution") or {}).get("nodeSelectorTerms") or []
    keys = [[e.get("key") for e in x.get("matchExpressions") or []] for x in terms]
    rows = [(t("SMBIOS UUID"), fw.get("uuid") or t("Set at startup"), None, "domain.firmware.uuid"), (t("Serial number"), fw.get("serial") or t("Set at startup"), None, "domain.firmware.serial"), (t("Machine type"), m or t("None"), None if "q35" in (m or "") else t("It is not q35"), "domain.machine.type")]
    lack = [x for x in labels if not keys or any(x not in k for k in keys)]
    if d["devices"].get("interfaces"): rows.append((t("Node selection (nodeAffinity)"), join(sorted({str(k) for x in keys for k in x})) or t("None"), t("The condition {label} is not set. The VM may start on a node that cannot use the network", label=join(lack)) if lack else None, "affinity.nodeAffinity"))
    return rows


def image_dependency(pvc):
    """PVC が VirtualMachineImage に依存していれば、その理由を返す"""
    m = pvc["metadata"]; sp = pvc["spec"]; why = []
    if (m.get("annotations") or {}).get("harvesterhci.io/imageId"): why.append(t("The annotation harvesterhci.io/imageId exists"))
    why += [t("ownerReferences contains {kind}", kind=o.get('kind')) for o in m.get("ownerReferences") or []]
    if sp.get("dataSource") or sp.get("dataSourceRef"): why.append(t("dataSource exists"))
    return why
