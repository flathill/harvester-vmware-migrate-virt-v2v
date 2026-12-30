"""移行で作成した一時的なリソースの確認と削除。削除の実行は、本モジュールに集約する"""
import json, os, shutil
from common import Refuse, Stop, qty
from job import tree_size
from messages import join, t

FILE, POD, PVC, VM = "file", "Pod", "PVC", "VM"
KINDS = {"Pod": POD, "PersistentVolumeClaim": PVC, "VirtualMachine": VM}


def delete_pod(r, ns, name, *extra): r.write("kubectl", "delete", "pod", name, "-n", ns, "--ignore-not-found", *extra)


def inside(p, top):
    p, top = os.path.realpath(p), os.path.realpath(top)
    try: return os.path.commonpath([p, top]) == top and p != top
    except ValueError: return False          # Windows で、ドライブが異なる


def delete_path(p, tops):
    """指定したフォルダ配下の、シンボリックリンクではないファイルだけを削除する"""
    if os.path.islink(p) or not any(inside(p, x) for x in tops): raise Stop(t("Not deleted because it is outside the allowed folders: {path}", path=p))
    shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)


def files(st): return [dict(kind=FILE, what=x["what"], where=x["path"], size=tree_size(x["path"])) for x in st["files"] if os.path.exists(x["path"])]


def cluster(st, r):
    """この移行で作成し、現在もクラスターに存在するリソースを返す。作成時の UID と一致するものに限り、同名の別リソースは含めない"""
    ns = st["target"]["namespace"]; own = {x["uid"] for x in st["objects"]}; out = []
    if not own: return out
    for o in json.loads(r.read("kubectl", "get", "pods,persistentvolumeclaims,virtualmachines.kubevirt.io", "-n", ns, "-o", "json") or "{}").get("items", []):
        if o["metadata"]["uid"] not in own: continue
        k, n = KINDS[o["kind"]], o["metadata"]["name"]; out.append(dict(kind=k, name=n, what={POD: t("Conversion pod"), PVC: t("Incomplete disk"), VM: t("Destination VM")}[k], where=f"{ns}/{n}", size=qty(o["spec"]["resources"]["requests"]["storage"]) if k == PVC else None))
    return out


def same_target(st, cfg):
    """記録と現在の設定で、クラスターや格納先が一致しなければ停止する"""
    bad = [k for k in ("kubeContext", "namespace", "ovaDir", "workDir") if st["target"][k] != cfg[k]]
    if bad: raise Refuse((t("The settings do not match those used for the migration"), t("Items that do not match: {items}. Nothing was deleted because resources in another environment might be deleted.", items=join(bad)), [t("Restore the settings file used for the migration, and then try again")]))


def users_of(names, ns, own, r):
    """PVC を使用中の、ほかの VM と Pod を返す"""
    out = []
    for o in json.loads(r.read("kubectl", "get", "pods,virtualmachines.kubevirt.io", "-n", ns, "-o", "json") or "{}").get("items", []):
        sp = o["spec"]["template"]["spec"] if o["kind"] == "VirtualMachine" else o["spec"]
        used = {(v.get("persistentVolumeClaim") or v.get("dataVolume") or {}).get("claimName") or (v.get("dataVolume") or {}).get("name") for v in sp.get("volumes") or []}
        if used & names and not (o["kind"] == "Pod" and o["metadata"]["name"] in own): out.append(f"{o['kind']} {ns}/{o['metadata']['name']}")
    return out


def remove(items, st, cfg, r, say):
    """一覧のリソースを、Pod、PVC、ファイルの順に削除する。削除できなかったリソースを（リソース, 理由）で返す"""
    bad = []; ns = st["target"]["namespace"]
    for x in sorted(items, key=lambda x: (POD, PVC, FILE).index(x["kind"])):
        try:
            if x["kind"] == POD: delete_pod(r, ns, x["name"])
            elif x["kind"] == PVC: r.write("kubectl", "delete", "persistentvolumeclaim", x["name"], "-n", ns, "--ignore-not-found")
            else: delete_path(x["where"], [cfg["ovaDir"], cfg["workDir"]])
            say(t("  Deleted  {what}  {where}", what=x['what'], where=x['where']))
        except (Stop, OSError) as e: bad.append((x, str(e))); say(t("  Failed  {what}  {where}: {error}", what=x['what'], where=x['where'], error=e), "bad")
    return bad
