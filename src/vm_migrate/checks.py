"""移行の開始可否の判定。参照だけを行い、変更はしない。理由は（理由, 発生事象, 次の作業）で返す"""
import os, shutil
from common import gib
import config, resources, versions
from config import NAD
from job import kget, runs, still_needs
from manifest import nic_names, pod_name, pvc_names
from messages import join, N, t

AGAIN = N("Then run \"Migrate\"")


def source_problems(s):
    """移行元の設定で、移行できない理由"""
    snap, state = s["snap"], s["state"]; rest = s["err"][len(snap) + len(state):]; out = []
    if snap: out.append((t("The source VM has snapshots or needs disk consolidation"), join(snap) + t(". The disks cannot be exported correctly in this state."), [t("An administrator deletes the snapshots of {raw} or consolidates its disks in vCenter. This tool does not change the source", raw=s['raw']), t(AGAIN)]))
    if state: out.append((t("The connection between vCenter and the source VM is not normal"), join(state), [t("An administrator checks the VM and the ESXi host in vCenter"), t(AGAIN)]))
    if rest: out.append((t("This tool cannot migrate this configuration"), join(rest), [t("Change the configuration, or migrate the VM in another way")]))
    return out


def leftovers(src, name, cfg, r):
    """前の移行の残りがあれば、理由を返す。同じ移行元の VM か、同じ移行先の名前の記録を、新しい順に検査する"""
    for _, st in reversed(runs(cfg)):
        if src == st["srcId"] or name == st["name"]:
            out = left_of(st, cfg, r)
            if out: return out
    return []


def left_of(st, cfg, r):
    name = st["name"]; resources.same_target(st, cfg); obj = resources.cluster(st, r); left = [x for x in obj if x["kind"] != resources.VM] + resources.files(st); text = t("The migration started at {started} ({id})", started=st['started'].replace('T', ' '), id=st['id'])
    if any(x["kind"] == resources.VM for x in obj):
        return [(t("This VM has already been migrated"), t("{text} created the destination VM {namespace}/{name}.", text=text, namespace=st['target']['namespace'], name=name), [t("If the migration is complete, no action is needed"), t("To start over, an administrator deletes the destination VM and its disks in Harvester. Then run \"Clean up (completed)\" and \"Migrate\", in this order")])]
    if not left: return []
    what = join(dict.fromkeys(x["what"] for x in left))
    if not st["vmCreated"]: return [(t("Data from the previous failed migration remains"), t("{text} stopped before it finished, and incomplete data ({what}) remains. A new migration is not started, to prevent overwriting.", text=text, what=what), [t("Run \"Clean up (failed)\". It deletes the remaining data"), t(AGAIN)])]
    disk = [x["where"] for x in left if x["kind"] == resources.PVC]
    return [(t("Data from the previous migration remains"), t("{text} left data ({what}). The destination VM does not exist.", text=text, what=what), ([t("An administrator checks in Harvester that the disks {disk} are not needed, and then deletes them", disk=join(disk))] if disk else []) + [t("Run \"Clean up (completed)\""), t(AGAIN)])]


def target_problems(s, cfg, r):
    """移行先のクラスターで、移行できない理由"""
    out = []; ns, name = cfg["namespace"], s["name"]; admin = t("Correct the name in the settings, or have an administrator create it in the cluster")
    ok, text = versions.supported((kget(r, "settings.harvesterhci.io", "server-version") or {}).get("value"))
    if not ok: return [(t("The version of the destination cluster is not supported"), text, [t("Use a cluster with a supported version. To support another version, the code of vm-import-controller must be checked and a component must be added")])]
    names = nic_names(s, cfg); wrong = [t("NIC{i} \"{n}\": {w}", i=i, n=n, w=w) for i, n in enumerate(names) for w in [config.nic_problem(n, names[:i])] if w] + ([t("More names were specified than the number of NICs")] if len(cfg.get("nicNames") or []) > len(s["nics"]) else [])
    if wrong: out.append((t("A NIC name at the destination is invalid"), join(wrong), [t("Correct the NIC name, and then run \"Migrate\"")]))
    if not kget(r, "namespace", ns): return [(t("The destination namespace does not exist"), t("Namespace: {namespace}", namespace=ns), [admin, t(AGAIN)])]
    if cfg["storageClass"] not in [x[0] for x in config.storage_classes(r)]: out.append((t("The destination StorageClass cannot be used"), t("The StorageClass \"{storageclass}\" does not exist, or is only for VM images.", storageclass=cfg['storageClass']), [t("Select another StorageClass from the list, and then run \"Migrate\"")]))
    un = sorted({n["net"] for n in s["nics"] if n["net"] and n["net"] not in cfg["networks"]})
    if un: out.append((t("The destination network is not specified"), t("Port groups: {networks}", networks=join(un)), [t("Specify the destination network. On the command line, use --network or networks in the settings file")]))
    for n in sorted({cfg["networks"][x["net"]] for x in s["nics"] if x["net"] in cfg["networks"]}):
        a, b = n.split("/")
        nad = kget(r, NAD, b, a); lab = config.node_label(nad)
        if not nad: out.append((t("The destination network does not exist"), t("Network: {n}", n=n), [admin, t(AGAIN)]))
        if lab and not config.items_of(r, "nodes", "-l", f"{lab}=true"): out.append((t("No node can run the VM"), t("No node can use the network {n} (label {label}=true).", n=n, label=lab), [t("An administrator checks the nodes and the cluster network in Harvester"), t(AGAIN)]))
    same = [f"PVC {ns}/{n}" for n in pvc_names(s) if kget(r, "persistentvolumeclaim", n, ns)] + [f"Pod {ns}/{n}" for n in (pod_name(s), f"{name}-vmspec") if kget(r, "pod", n, ns)]
    macs = {n["mac"] for n in s["nics"]}
    for vm in config.items_of(r, "virtualmachines.kubevirt.io", "-A"):
        m = vm["metadata"]
        if (m["namespace"], m["name"]) == (ns, name): same.append(f"VM {ns}/{name}")
        used = macs & {(i.get("macAddress") or "").lower() for i in vm["spec"]["template"]["spec"]["domain"]["devices"].get("interfaces") or []}
        if used: out.append((t("Duplicate MAC address"), t("The destination VM {namespace}/{name} uses the same MAC address ({used}).", namespace=m['namespace'], name=m['name'], used=join(sorted(used))), [t("An administrator checks that VM and removes the duplication"), t(AGAIN)]))
    same += [t("File {p}", p=p) for p in (os.path.join(cfg["ovaDir"], f"{name}.ova"), os.path.join(cfg["workDir"], name)) if os.path.lexists(p)]
    if same: out.append((t("A resource or file with the same name already exists"), t("{same}. It is not changed because it is not in the records of this tool.", same=join(same)), [t("An administrator checks it, and deletes it if it is not needed"), t(AGAIN)]))
    return out


def space(s, cfg, others):
    """（画面に表示する文, 移行できない理由）を返す。others：実行中のほかの移行の記録（今後の使用見込みを差し引く）"""
    bad = [cfg[k] for k in ("ovaDir", "workDir") if not (os.path.isdir(cfg[k]) and os.access(cfg[k], os.W_OK))]
    if bad: return [], [(t("Cannot write to a folder on the migration server"), t("Folders: {bad}", bad=join(bad)), [t("Check that setup has been run and that the tool is running as administrator"), t(AGAIN)])]
    need = {}; text, out = [], []
    for k in ("workDir", "ovaDir"): need.setdefault(os.stat(cfg[k]).st_dev, [cfg[k], 0, 0])[1] += s["export_max"]
    for st in others:
        for p, n in still_needs(st).items():
            if os.path.isdir(p) and os.stat(p).st_dev in need: need[os.stat(p).st_dev][2] += n
    for p, n, used in need.values():
        free = shutil.disk_usage(p).free; more = t("Other running migrations are expected to use {size} more", size=gib(used)) if used else ""; text.append(t("{folder} {size} (up to {needed} needed, {used_from}{more})", folder=p, size=gib(free), needed=gib(n), used_from=s['used_from'], more=t(". ") + more if more else ''))
        if free - used < n: out.append((t("The migration server does not have enough free space"), t("{p} has {size} free, but up to {needed} is needed. {more}", p=p, size=gib(free), needed=gib(n), more=more), ([t("Wait until the running migrations finish")] if used else []) + [t("Run \"Clean up (completed)\" for other VMs, or extend the drive"), t(AGAIN)]))
    return text, out
