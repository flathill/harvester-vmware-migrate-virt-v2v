"""環境の状態の確認。参照だけを行い、変更はしない。（対象, 状態, 内容, 次の作業）を返す"""
import os, shutil, socket
import config, versions
from common import Stop, gib
from job import kget, vcenter as vcenter_name
from messages import join, N, t

OK, NG, UNKNOWN = "ok", "ng", "unknown"
VC, CL, VR, TG, SV = "vCenter", N("Destination cluster"), N("Supported version"), N("Destination settings"), N("Migration server")


def short(e): return " ".join(str(e).split())[-160:]


def vcenter(r):
    if not config.connected(): return VC, UNKNOWN, t("Not connected"), t("Enter V, and then enter the vCenter address and password")
    try:
        ver = r.read("govc", "object.collect", "-s", "ServiceInstance:ServiceInstance", "content.about.version").strip(); bad = []
        hosts = [h.strip() for h in r.read("govc", "find", "/", "-type", "h").splitlines() if h.strip()]
        for h in hosts:
            v = r.read("govc", "object.collect", "-s", h, "runtime.connectionState", "runtime.inMaintenanceMode").split()
            if v != ["connected", "false"]: bad.append(h.rsplit("/", 1)[-1] + (t(" (maintenance mode)") if v[-1:] == ["true"] else t(" (disconnected)")))
    except Stop as e:
        why = config.login_problem(e)
        if why: os.environ.pop("GOVC_PASSWORD", None)          # 誤ったパスワードで、ログインを繰り返さない
        return VC, NG, t("Cannot connect ({reason})", reason=why or short(e)), t("Check that the migration server can reach vCenter on port 443. To enter the address and password again, enter V")
    text = t("Connected to {vcenter}, {ver}. ESXi hosts connected: {connected}/{count}", vcenter=vcenter_name(), ver=ver, connected=len(hosts) - len(bad), count=len(hosts))
    if bad or not hosts: return VC, NG, text + (t(" ({bad})", bad=join(bad)) if bad else ""), t("An administrator checks the ESXi hosts in vCenter")
    return VC, OK, text, ""


def cluster(r):
    try:
        ver = (kget(r, "settings.harvesterhci.io", "server-version") or {}).get("value") or t("unknown version"); nodes = config.items_of(r, "nodes"); kv = [(x.get("status") or {}).get("phase") for x in config.items_of(r, "kubevirts.kubevirt.io", "-A")]
    except Stop as e: return t(CL), NG, t("Cannot connect ({reason})", reason=short(e)), t("Check that the migration server can reach the cluster on port 6443, and check the kubeconfig")
    bad = [n["metadata"]["name"] for n in nodes if not any(c["type"] == "Ready" and c["status"] == "True" for c in (n.get("status") or {}).get("conditions") or [])]
    text = t("Harvester {ver}, nodes Ready: {ready}/{count}", ver=ver, ready=len(nodes) - len(bad), count=len(nodes))
    if bad or not nodes: return t(CL), NG, text + (t(" (NotReady: {bad})", bad=join(bad)) if bad else ""), t("An administrator checks the nodes in the Harvester UI")
    if kv != ["Deployed"]: return t(CL), NG, text + t(", KubeVirt {state}", state=join(map(str, kv)) or t("none")), t("An administrator checks KubeVirt in Harvester")
    return t(CL), OK, text, ""


def version(r):
    """Harvester のバージョンが対応範囲内かと、同梱したコンポーネントが確認済みのファイルか"""
    try: ok, text = versions.supported((kget(r, "settings.harvesterhci.io", "server-version") or {}).get("value"))
    except Stop: return t(VR), UNKNOWN, t("Cannot get information about the cluster"), t("Check the connection to the destination cluster")
    if not ok: return t(VR), NG, text, t("Use a cluster with a supported version. To support another version, the code of vm-import-controller must be checked and a component must be added")
    try: versions.body()
    except Stop as e: return t(VR), NG, str(e), t("Extract the distributed files again")
    return t(VR), OK, text, ""


def target(cfg, r):
    try: ns = kget(r, "namespace", cfg["namespace"]); sc = config.storage_classes(r); nw = config.networks(r, cfg["namespace"])
    except Stop as e: return t(TG), UNKNOWN, t("Cannot get information about the cluster ({reason})", reason=short(e)), t("Check the connection to the destination cluster")
    bad = [x for x, ok in ((t("Namespace {namespace} does not exist", namespace=cfg['namespace']), ns), (t("No StorageClass is available"), sc), (t("No network is available"), nw)) if not ok]
    if bad: return t(TG), NG, join(bad, ". "), t("Correct the name in the settings, or have an administrator create it in the cluster")
    return t(TG), OK, t("Namespace {namespace}, StorageClasses: {count}, networks: {count2}", namespace=cfg['namespace'], count=len(sc), count2=len(nw)), ""


def server(cfg):
    bad = [cfg[k] for k in ("ovaDir", "workDir") if not (os.path.isdir(cfg[k]) and os.access(cfg[k], os.W_OK))]
    if bad: return t(SV), NG, t("Cannot write to the folder ({bad})", bad=join(dict.fromkeys(bad))), t("Check that setup has been run and that the tool is running as administrator")
    text = t("{folder} has {size} free", folder=cfg['ovaDir'], size=gib(shutil.disk_usage(cfg['ovaDir']).free))
    try: socket.create_connection((cfg["nfsServer"], 2049), timeout=5).close()
    except OSError: return t(SV), NG, text + t(". The NFS server does not respond"), t("Start the NFS server service on the migration server")
    return t(SV), OK, text + t(". The NFS server is running"), ""


def check(cfg, r): return [vcenter(r), cluster(r), version(r), target(cfg, r), server(cfg)]
