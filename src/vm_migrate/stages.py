"""移行の9工程。先頭から順に1回ずつ実行する。途中からの再開には対応しない"""
import hashlib, json, os, re, socket, time, uuid
import yaml
import checks, common as C, config, resources, source, stop_option, versions
from common import DONE, F_IN, F_V2V, F_VIC, REVIEW, Refuse, S_BOOT, S_CHECK, S_COMPARE, S_CONVERT, S_EXPORT, S_MANIFEST, S_OVA, S_POWER, S_PVC, Stop, VMSPEC, Y_BEGIN, Y_END, dump, dur, gib, now, qty
from job import active, kget, runs
from runner import READ
from manifest import auto_values, build_pod, build_pvcs, check_values, facts, image_dependency, merge, nic_names, official_input, pvc_names, spec_pod
from messages import join, N, t

IMAGE_WAIT = N("A destination node is pulling the virt-v2v container image (about 2.2 GB). This happens once per node and takes several minutes or more")
NFS_WAIT = N("Waiting for NFS on the migration server. Right after the NFS server starts (after setup or a restart), this takes up to 4 minutes")


def show(job, s):
    say, c = job.say, job.cfg
    say(t("  Source        {path} ({guest}, {power})", path=s['path'], guest=s['guest'], power=t("powered off") if s['power'] == 'poweredOff' else t("running") if s['power'] == 'poweredOn' else s['power']))
    say(t("                vCPUs: {vcpus} (sockets: {sockets}, cores per socket: {cores}), {memory} MiB, {firmware}{secure_boot}, disks {disks}", vcpus=s['sockets'] * s['cores'], sockets=s['sockets'], cores=s['cores'], memory=s['mem'], firmware='UEFI' if s['efi'] else 'BIOS', secure_boot=t(" (Secure Boot)") if s['sb'] else '', disks=join(gib(d['size']) for d in s['disks'])))
    say(t("  Destination   {namespace}/{name}, StorageClass {storageclass}", namespace=c['namespace'], name=s['name'], storageclass=c['storageClass']))
    for i, n in enumerate(s["nics"]): say(t("  NIC{i}          {mac}  {net} -> {target} ({i2})", i=i, mac=n['mac'], net=n['net'], target=c['networks'].get(n['net'], t("not specified")), i2=nic_names(s, c)[i]))
    if s["win"]: say(t("  UTC offset    {label}", label=config.offset_label(c)))
    for w in s["warn"]: say(t("  Note          {w}", w=w), "next")


def judge(job):
    """移行可否を判定し、可能な場合は記録を開始する。不可の場合は Refuse（この時点でリソースは未作成）"""
    s = source.read(job.r, job.path, job.cfg, job.name); versions.body(); bad = checks.source_problems(s) + checks.target_problems(s, job.cfg, job.r)
    if s["id"] != job.src: raise Refuse((t("The source VM has changed since it was selected"), t("Source: {path}. It is a different VM with the same name.", path=job.path), [t("Select \"Migrate\" again. The list is read from vCenter again")]))
    with C.guard(job.cfg):          # 空き容量の判定と、記録の開始の間に、ほかの移行の割り込みを防止する
        busy = active(job.cfg); text, more = checks.space(s, job.cfg, [st for _, st in runs(job.cfg) if st["id"] in busy])
        if bad + more: raise Refuse(*bad, *more)
        job.open(s)
    job.say(t("Migration started. ID {id}", id=job.st['id']), "head"); job.say(t("To migrate other VMs at the same time, start vm-migrate.cmd again\n"), "next"); job.head(S_CHECK); show(job, s)
    for x in text: job.say(t("  Free space    {value}", value=x))
    if s["ip"]: job.reach = (s["ip"], 3389 if s["win"] else 22)
    job.say(t("  Result: this VM can be migrated")); return s


def write(path, docs):
    with open(path, "w", encoding="utf-8", newline="\n") as f: f.write(dump(docs))


def load(path):
    try:
        with open(path, encoding="utf-8") as f: return next(d for d in yaml.safe_load_all(f) if d)
    except (OSError, yaml.YAMLError, StopIteration) as e: raise Stop(t("Cannot read {path} in the record: {name}", path=os.path.basename(path), name=type(e).__name__))


def create(job, kind, doc):
    """リソースを作成する（kubectl create。同名のリソースがある場合は失敗し、上書きしない）"""
    n = doc["metadata"]["name"]
    try: o = json.loads(job.r.write("kubectl", "create", "-f", "-", "-o", "json", stdin=dump([doc]), note=f"{doc['kind']} {n}")); job.made(o); return o
    except (Stop, ValueError, KeyError) as e:
        # 作成の成否を確認できない場合も、UID が不明なリソースは、この移行のリソースとみなさない
        try: left = job.kget(kind, n)
        except Stop: left = None
        raise Stop(t("Cannot create {kind} {n}: {error}", kind=doc['kind'], n=n, error=e) + (t("\nThe cluster has a {kind} named {n}. It cannot be determined whether this migration created it, so cleanup does not delete it. An administrator checks it in Harvester", kind=doc['kind'], n=n) if left else ""))


def official(job, s):
    """vm-import-controller の関数で、VM の定義を生成する（vCenter は参照だけ）。Harvester 上の一時的な Pod で実行し、完了後に削除する"""
    dc, sub = source.place(job.path); doc = official_input(s, job.cfg, sub); write(job.manifests(F_IN), [doc])
    body = versions.body()
    try:
        digest = hashlib.sha256(body).hexdigest(); name = f"{VMSPEC}-{digest[:12]}"; dst = os.path.join(job.cfg["ovaDir"], name)
        if not os.path.isfile(dst) or os.path.getsize(dst) != len(body):          # どの移行でも同じファイルを使うため、クリーンアップの対象にしない
            tmp = f"{dst}.{uuid.uuid4().hex[:8]}.tmp"
            with open(tmp, "wb") as f: f.write(body)
            os.chmod(tmp, 0o644); C.replace(tmp, dst)
        ca = os.environ.get("GOVC_TLS_CA_CERTS"); ca = open(ca, encoding="utf-8").read() if ca else ""
    except OSError as e: raise Stop(t("Cannot prepare {vmspec}: {error}", vmspec=VMSPEC, error=e))
    pod = spec_pod(s, job.cfg, name, digest); n = pod["metadata"]["name"]; ns = job.cfg["namespace"]
    try:
        create(job, "pod", pod); began = time.time(); told = []
        while True:
            p = job.kget("pod", n) or {}; st = p.get("status") or {}
            if any(c.get("ready") for c in st.get("containerStatuses") or []): break
            if st.get("phase") in ("Failed", "Succeeded"): raise Stop(t("The pod that generates the definition does not start: {detail}", detail=job.r.read('kubectl', 'logs', n, '-n', ns).strip()[-300:]))
            if time.time() - began > 1800: raise Stop(t("The pod that generates the definition did not start within 30 minutes ({n})", n=pod_message(job, p, n)))
            why = NFS_WAIT if any((c.get("state") or {}).get("running") is not None for c in st.get("containerStatuses") or []) else IMAGE_WAIT
            if why not in told and time.time() - began > 15: told.append(why); job.say("  " + t(why))
            C.SLEEP(2)
        q = {"url": os.environ.get("GOVC_URL", ""), "username": os.environ.get("GOVC_USERNAME", ""), "password": os.environ.get("GOVC_PASSWORD", ""), "insecure": os.environ.get("GOVC_INSECURE", "").lower() in ("1", "t", "true"), "caCert": ca, "datacenter": dc, "import": doc}
        text = job.r.write("kubectl", "exec", "-i", n, "-n", ns, "--", f"/tmp/{VMSPEC}", stdin=json.dumps(q), vcenter=(READ, N("Read: VM configuration (a function of vm-import-controller connects from a temporary pod at the destination)")))
    finally:
        try: resources.delete_pod(job.r, ns, n, "--grace-period=1")
        except Stop as e: job.say(t("  Note  The temporary pod {n} could not be deleted ({error}). Cleanup will delete it", n=n, error=e), "next")
    with open(job.manifests(F_VIC), "w", encoding="utf-8", newline="\n") as f: f.write(text)
    try: got = [(x.get("macAddress") or "").lower() for x in (yaml.safe_load(text)["spec"]["template"]["spec"]["domain"]["devices"].get("interfaces") or [])]
    except (yaml.YAMLError, KeyError, TypeError) as e: raise Stop(t("Cannot read the definition created by the function of vm-import-controller ({name})", name=type(e).__name__))
    if got != [x["mac"] for x in s["nics"]]: raise Stop(t("The NICs in the definition created by the function of vm-import-controller differ from the source (source {count}, definition {count2})", count=len(s['nics']), count2=len(got)))
    job.say(t("  Created the VM definition with a function of vm-import-controller (the temporary pod was deleted)")); return s


def wait_off(job, s):
    """移行元の停止を待機する。このツールは停止しない（停止許可のファイルがある場合だけ、別ファイルのスクリプトを呼び出す）"""
    lim = job.cfg["stopWaitTimeoutMinutes"]; p = s["power"]
    if p != "poweredOff":
        if stop_option.allowed(): stop_option.request(job, s["uuid"])
        job.say(t("  Waiting for the shutdown.") + ("" if stop_option.allowed() else t("When an administrator shuts down {raw} in vCenter, the migration continues automatically", raw=s['raw'])) + t(" (limit {time}, Ctrl+C to cancel)", time=dur(lim * 60))); began = last = time.time(); miss = 0
        while p != "poweredOff":
            if time.time() - began > lim * 60: raise Stop(t("The wait for the shutdown of the source VM exceeded the limit ({limit} minutes)", limit=lim))
            C.SLEEP(15)
            try: p = source.power(job.r, job.path); miss = 0
            except Stop as e:
                miss += 1
                if miss >= 5: raise Stop(t("The power state of the source VM could not be read {count} times in a row: {error}", count=miss, error=e))
            if p != "poweredOff" and time.time() - last >= 300: last = time.time(); job.say(t("  {time2}  Running ({time} elapsed)", time2=time.strftime('%H:%M:%S'), time=dur(last - began)), "dim")
        job.say(t("  {time2}  Shutdown detected", time2=time.strftime('%H:%M:%S')))
    ip = job.reach; s = source.read(job.r, job.path, job.cfg, job.name)          # 待機中に設定が変わっていないかを、再取得して確認する
    if s["err"]: raise Stop(t("While waiting for the shutdown, the VM became impossible to migrate: ") + join(s["err"]))
    if s["id"] != job.st["srcId"]: raise Stop(t("While waiting for the shutdown, the VM at this path was replaced by another VM"))
    require_off(s); job.reach = ip; job.say(t("  The VM is powered off")); return s


def require_off(s):
    if s["power"] != "poweredOff": raise Stop(t("The source VM is not powered off ({power})", power=s['power']))


def recheck(job, s):
    """エクスポート後に、移行元が起動・変更されていないかを確認する"""
    x = source.read(job.r, job.path, job.cfg, job.name); require_off(x)
    if x["change"] != s["change"]: raise Stop(t("The settings of the source VM changed after the export started. The exported data may be out of date"))


def export(job, s):
    d = job.work_path(); job.file(t("Exported data"), d); os.makedirs(d); t0 = time.time()
    job.r.write_long("govc", "export.ovf", "-sha", "256", "-name", job.name, "-vm", job.path, d, logfile=job.detail("export.log"),
                     progress=lambda: job.say(t("  {time} elapsed, {size} (up to {needed})", time=dur(time.time() - t0), size=gib(resources.tree_size(d)), needed=gib(s['export_max'])), "dim"))
    check_export(job, s); recheck(job, s); job.say(t("  Exported data  {d} ({size})", d=d, size=gib(resources.tree_size(d)))); return s


def check_export(job, s):
    folder = os.path.join(job.work_path(), job.name); ovf = source.parse_ovf(os.path.join(folder, f"{job.name}.ovf")); source.check_ovf_order(ovf, s["disks"])
    files = [f"{job.name}.ovf", f"{job.name}.mf"] + [x["file"] for x in ovf]
    bad = [str(f) for f in files if not f or os.path.basename(f) != f or f.startswith("-") or not os.path.isfile(os.path.join(folder, f))]
    if bad: raise Stop(t("Exported files are missing: {bad}", bad=join(bad)))
    return folder, files


def make_ova(job, s):
    folder, files = check_export(job, s); final = job.ova_path(); tmp = final + ".partial"; job.file(t("Incomplete OVA"), tmp); t0 = time.time()
    if os.path.lexists(tmp): raise Stop(t("A file with the same name exists: {path}", path=tmp))
    job.r.write_long("tar", "-C", folder, "-cf", tmp, *files, logfile=job.detail("tar.log"), progress=lambda: job.say(t("  {time} elapsed, {gib}", time=dur(time.time() - t0), gib=gib(resources.tree_size(tmp)) if os.path.exists(tmp) else '0 GiB'), "dim"))
    os.chmod(tmp, 0o644)
    if os.path.lexists(final): raise Stop(t("An OVA with the same name exists: {path}", path=final))
    job.file("OVA", final); os.rename(tmp, final); job.st["ovaBytes"] = os.path.getsize(final); job.say(t("  OVA  {path} ({size})", path=final, size=gib(job.st['ovaBytes']))); return s


def make_pvcs(job, s):
    docs = build_pvcs(s, job.cfg); write(job.manifests("1_pvc.yaml"), docs)
    for d, x in zip(docs, s["disks"]): create(job, "persistentvolumeclaim", d); job.say(t("  Created  {name} ({size}, {storageclass})", name=d['metadata']['name'], size=gib(x['size']), storageclass=job.cfg['storageClass']))
    return s


def convert(job, s):
    pod = build_pod(s, job.cfg); n, ns = pod["metadata"]["name"], job.cfg["namespace"]; write(job.manifests("2_conversion-pod.yaml"), [pod])
    uid = create(job, "pod", pod)["metadata"]["uid"]; t0 = shown = time.time(); last = None; miss = 0; lim = job.cfg["convertTimeoutMinutes"]
    while True:
        try: p = job.kget("pod", n); miss = 0
        except Stop as e:
            miss += 1
            if miss >= 5: raise Stop(t("The state of the conversion could not be read {count} times in a row: {error}", count=miss, error=e))
            C.SLEEP(15); continue
        if not p or p["metadata"]["uid"] != uid: raise Stop(t("The pod {n} disappeared during the conversion", n=n))
        ph = (p.get("status") or {}).get("phase")
        if ph in ("Succeeded", "Failed"): break
        msg = pod_message(job, p, n)
        if msg != last or time.time() - shown >= 60: job.say(t("  {time} elapsed, {msg}", time=dur(time.time() - t0), msg=msg), "dim"); last = msg; shown = time.time()
        if time.time() - t0 > lim * 60: raise Stop(t("The conversion did not finish within {limit} minutes ({msg})", limit=lim, msg=msg))
        C.SLEEP(10)
    log = job.detail("conversion.log"); text = job.r.redact(job.r.read("kubectl", "logs", n, "-n", ns).replace("\r", "\n"))
    with open(log, "w", encoding="utf-8") as f: f.write(text)
    for l in text.splitlines():
        if l.startswith("virt-v2v: warning"): job.say(f"  {l[:200]}")
    if ph == "Failed": raise Stop(t("An error occurred while converting the disks\n") + "\n".join([l[:200] for l in text.splitlines() if re.match(r"virt-v2v: error|NG:|V2V_RC", l)][-5:]))
    y = re.search(re.escape(Y_BEGIN) + r"\n(.*?)\n" + re.escape(Y_END), text, re.S)
    if not y: raise Stop(t("The conversion finished, but the virt-v2v definition cannot be extracted"))
    with open(job.manifests(F_V2V), "w", encoding="utf-8", newline="\n") as f: f.write(y[1] + "\n")
    # 残存すると PVC が使用中とみなされ、特権コンテナの定義も残るため、完了した変換用の Pod を削除する
    try: resources.delete_pod(job.r, ns, n)
    except Stop as e: job.say(t("  Note  The conversion pod {n} could not be deleted ({error}). Cleanup will delete it", n=n, error=e), "next")
    return s


def pod_message(job, p, n):
    st = p.get("status") or {}
    for c in st.get("containerStatuses") or []:
        w = (c.get("state") or {}).get("waiting")
        if w: return t("Waiting: {reason} {message}", reason=w.get('reason'), message=(w.get('message') or '')[:150])
    if st.get("phase") != "Running": return t("Waiting: ") + join(f"{c.get('reason')} {(c.get('message') or '')[:150]}" for c in st.get("conditions") or [] if c.get("status") == "False" and c.get("reason")) or t("Waiting")
    try: log = job.r.read("kubectl", "logs", n, "--tail=300", "-n", job.cfg["namespace"]).replace("\r", "\n")
    except Stop: return t("Converting")
    m = re.findall(r"^\[ *\d+\.\d\] (.+)$", log, re.M); return t("Converting: {percent}", percent=m[-1]) if m else t("Converting")


def manifest(job, s):
    vm = merge(load(job.manifests(F_VIC)), load(job.manifests(F_V2V)), s, job.cfg); write(job.vm_yaml(), [vm]); rows = check_values(vm, s, job.cfg)
    bad = [t("{k} (source {value} / definition {y})", k=k, value=x, y=y) for k, x, y, ok, _, _ in rows if not ok]
    if bad: raise Stop(t("The created VM definition does not match the settings of the source: {bad}", bad=join(bad)))
    job.say(t("  All {count} items match the settings of the source", count=len(rows))); return s


def reachable(a):
    try: socket.create_connection(a, timeout=3).close(); return True
    except OSError: return False


def boot(job, s):
    recheck(job, s)          # 同じ MAC・IP アドレスの VM の同時稼働を防止する
    if job.reach and reachable(job.reach): raise Stop(t("{address}:{port} responded before the destination VM started. Another device is using the IP address", address=job.reach[0], port=job.reach[1]))
    kind = "virtualmachines.kubevirt.io"; job.st["vmCreated"] = True; job.save()          # 作成の直前に記録する。以後、この移行のディスクは、どの機能でも削除しない
    try: create(job, kind, load(job.vm_yaml()))
    except Stop:
        if job.kget(kind, s["name"]) is None: job.st["vmCreated"] = False; job.save()          # 未作成と確認できた場合だけ元に戻す
        raise
    t0 = shown = time.time(); last = phase = None
    while time.time() - t0 < job.cfg["bootTimeoutMinutes"] * 60:
        try: vmi = job.kget("virtualmachineinstances.kubevirt.io", s["name"]) or {}; vm = job.kget(kind, s["name"]) or {}
        except Stop as e: vmi, vm = {}, {"status": {"printableStatus": t("Cannot read ({value})", value=str(e)[:80])}}
        phase = (vmi.get("status") or {}).get("phase"); msg = t("Running, waiting for the OS") if phase == "Running" else f"{(vm.get('status') or {}).get('printableStatus')}"
        if msg != last or time.time() - shown >= 60: job.say(t("  {time} elapsed, {msg}", time=dur(time.time() - t0), msg=msg), "dim"); last = msg; shown = time.time()
        if phase == "Running":
            agent = any(c["type"] == "AgentConnected" and c["status"] == "True" for c in vmi["status"].get("conditions") or [])
            why = t("the guest agent responded") if agent else t("connected to {address}:{port}", address=job.reach[0], port=job.reach[1]) if job.reach and reachable(job.reach) else None
            if why: job.st["evidence"] = why; job.say(t("  The OS has started ({why})", why=why)); return s
        C.SLEEP(10)
    if phase != "Running": raise Stop(t("The destination VM does not start ({last})", last=last))
    job.review.append(t("The VM is running, but the OS startup could not be confirmed. Check it in the Harvester UI")); return s


def compare(job, s):
    vm = job.kget("virtualmachines.kubevirt.io", s["name"]); rows = []          # （区分, 定義の場所, 項目, 移行元, 移行先, 一致, 説明）
    if not vm: raise Stop(t("The VM {name} does not exist at the destination", name=s['name']))
    for k, x, y, ok, why, where in check_values(vm, s, job.cfg):
        rows.append(["vm", where, k, x, y, ok, why])
        if not ok: job.say(t("  Mismatch  {k}: {value} -> {y}", k=k, value=x or t("-"), y=y)); job.review.append(t("Different from the source: {k} (source {value} / destination {y})", k=k, value=x, y=y))
    for i, k in (("evictionStrategy", t("Eviction behavior")), ("runStrategy", t("Run strategy")), ("vmName", t("Label with the VM name for Harvester"))):
        x, y = facts(load(job.vm_yaml()))[i], facts(vm)[i]
        if x != y: job.review.append(t("The generated definition and the definition in the cluster differ: {k} ({value} -> {y})", k=k, value=x, y=y))
    nets = [n["multus"]["networkName"].split("/") for n in vm["spec"]["template"]["spec"].get("networks") or [] if n.get("multus")]
    labels = sorted({x for a, b in nets for x in [config.node_label(kget(job.r, config.NAD, b, a))] if x})
    for k, v, bad, where in auto_values(vm, labels):
        rows.append(["auto", where, k, "", v, not bad, bad or t("Value added by the cluster")])
        if bad: job.review.append(t("Value added by the cluster: {k} ({bad})", k=k, bad=bad))
    for n, d in zip(pvc_names(s), s["disks"]):
        p = job.kget("persistentvolumeclaim", n)
        if not p: raise Stop(t("The PVC {n} does not exist", n=n))
        why = image_dependency(p); cap = qty(((p.get("status") or {}).get("capacity") or {}).get("storage", 0))
        if p["spec"].get("storageClassName") != job.cfg["storageClass"]: why.append(t("the StorageClass is {storageclass}", storageclass=p['spec'].get('storageClassName')))
        if not isinstance(cap, int) or cap < d["size"]: why.append(t("the capacity is smaller than the source ({capacity})", capacity=cap))
        job.review += [t("PVC {n}: {value}", n=n, value=x) for x in why]; rows.append(["pvc", n, f"PVC {n}", gib(d["size"]), t("{capacity} bytes", capacity=cap), not why, join(why) or t("The capacity is not smaller than the source. No dependency on an image")])
    job.st["rows"] = rows; own = [r for r in rows if r[0] != "auto"]; job.say(t("  {matched} of {count} items match the source. The cluster added {added} other items", count=len(own), matched=sum(r[5] for r in own), added=len(rows) - len(own)))
    for x in job.review: job.say(t("  Needs review  {value}", value=x), "next")
    return s


FLOW = ((S_CHECK, official), (S_POWER, wait_off), (S_EXPORT, export), (S_OVA, make_ova), (S_PVC, make_pvcs), (S_CONVERT, convert), (S_MANIFEST, manifest), (S_BOOT, boot), (S_COMPARE, compare))
CAUSES = {S_CHECK: [N("The destination cluster cannot reach vCenter on port 443"), N("The container image cannot be pulled, or NFS on the migration server cannot be reached")],
          S_POWER: [N("Run it again after you arrange when to shut down the source VM")],
          S_EXPORT: [N("The connection to vCenter or ESXi was lost, or the export permission is missing"), N("The migration server is short of free space"), N("Check the tasks in vCenter")],
          S_OVA: [N("The migration server is short of free space")], S_PVC: [N("Check the StorageClass and the storage in the Harvester UI")],
          S_CONVERT: [N("The OS is not supported by the conversion"), N("BitLocker or fast startup is enabled in Windows"), N("The nodes cannot reach NFS on the migration server, or a node is short of memory")],
          S_MANIFEST: [N("An unexpected difference was found while merging or checking the definition. Settings cannot resolve it. Mask IP addresses and VM names, and report it as a GitHub issue")], S_BOOT: [N("The nodes are short of CPU or memory, or the source VM is running")], S_COMPARE: [N("Check the VM and its disks in the Harvester UI")]}
