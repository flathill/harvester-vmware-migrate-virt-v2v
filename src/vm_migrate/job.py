"""移行1回分の記録（ジョブ）。保管場所、管理番号、ロック、状態の判定"""
import contextlib, datetime, json, os, re, time, urllib.parse
import common as C, console
from common import DONE, FAILED, MOVE, REVIEW, RUNNING, STAGES, S_EXPORT, S_OVA, S_POWER, TOOL, dur, now
from messages import dumps, loads, N, name as label, one_line, t
from runner import AUDIT, COMMANDS
from source import place, target_name

HISTORY, RUNLOG = "history.jsonl", "3_run.log"
DETAIL, STATE = "details", os.path.join("details", "state.json")          # 移行1回分のフォルダのうち、障害調査用のファイルの格納先
CUT = N("The process was interrupted (for example, the terminal was closed or the migration server restarted)")


def vcenter():
    """接続先の vCenter のアドレス（ユーザー名とパスワードは含めない）"""
    u = os.environ.get("GOVC_URL") or ""
    try: return urllib.parse.urlsplit(u if "://" in u else "https://" + u).hostname or ""
    except ValueError: return ""


class Job:
    """移行1回分。記録のフォルダは open() で作る。それ以前の表示とコマンドはメモリに保持し、open() で書き込む"""
    def __init__(self, cfg, path, runner, target=None):
        self.cfg, self.path, self.r = cfg, path, runner; self.name = target_name(path.rsplit("/", 1)[-1], target)
        self.dir = self.st = self.logf = self.reach = self.lock = None; self.review = []; self.t0 = time.time()

    def say(self, msg="", kind=None): console.say(self.r.redact(msg), kind)

    def head(self, stage): self.r.flush(); self.say(t("[{stage}/{count}] {name} ({time} from start)", stage=STAGES.index(stage) + 1, count=len(STAGES), name=label(stage), time=dur(time.time() - self.t0)), "head")

    def open(self, s):
        """記録を開始する。共有ロックの取得後に呼び出す（管理番号とフォルダ名の重複を防止）"""
        c = self.cfg; n = next_number(c); self.lock.note(id=n); self.dir = os.path.join(base_of(c, self.path, s["id"]), f"{n}_{datetime.datetime.now():%Y%m%d-%H%M%S}"); os.makedirs(self.manifests())
        self.st = {"id": n, "tool": TOOL, "vcenter": vcenter(), "srcId": s["id"], "vm": s["raw"], "path": self.path, "name": self.name, "started": now(), "stages": {}, "files": [], "objects": [], "vmCreated": False, "reserve": s["export_max"],
                   "target": {k: c[k] for k in ("kubeContext", "namespace", "storageClass", "ovaDir", "workDir")}, "networks": {x["net"]: c["networks"][x["net"]] for x in s["nics"]}}; self.save()
        self.logf = os.path.join(self.dir, RUNLOG); console.attach(self.logf); self.r.record_to(self.detail())

    def save(self): save(self.dir, self.st)

    def mark(self, stage, status, **detail): self.st["stages"].setdefault(stage, {}).update(detail, status=status, time=now()); self.save()

    def file(self, what, path):
        """作成予定のファイルを、作成前に記録する（異常終了時も、クリーンアップの対象を特定するため）"""
        self.st["files"].append({"what": what, "path": path}); self.save()

    def made(self, obj):
        """作成したリソースを、クラスターが付与した UID で記録する（クリーンアップで、この移行のリソースだけを識別する）"""
        self.st["objects"].append({"kind": obj["kind"], "name": obj["metadata"]["name"], "uid": obj["metadata"]["uid"]}); self.save()

    def kget(self, kind, name): return kget(self.r, kind, name, self.cfg["namespace"])
    def ova_path(self): return os.path.join(self.cfg["ovaDir"], f"{self.name}.ova")
    def work_path(self): return os.path.join(self.cfg["workDir"], self.name)
    def detail(self, *names): return os.path.join(self.dir, DETAIL, *names)
    def manifests(self, *names): return self.detail("manifests", *names)
    def vm_yaml(self): return os.path.join(self.dir, f"2_vm-manifest_{self.name}.yaml")


def kget(r, kind, name, ns=None):
    out = r.read("kubectl", "get", kind, name, "--ignore-not-found", *(["-n", ns] if ns else []), "-o", "json"); return json.loads(out) if out.strip() else None


def save(folder, st): C.write_json(os.path.join(folder, STATE), st)


def runs(cfg):
    """すべての移行の記録を、管理番号の順に（フォルダ, 内容）で返す"""
    out = []; top = cfg["stateDir"]
    for a in os.scandir(top) if os.path.isdir(top) else []:
        for b in os.scandir(a.path) if a.is_dir() else []:
            st = C.read_json(os.path.join(b.path, STATE)) if re.match(r"M\d+_", b.name) else None
            if st: out.append((b.path, st))
    return sorted(out, key=lambda x: int(x[1]["id"][1:]))


def next_number(cfg):
    """次の管理番号。カウンターのファイルが失われた場合も、既存の記録より大きい番号を発行する"""
    p = C.shared(cfg, "last-id.json"); n = max([int((C.read_json(p) or {}).get("last", 0))] + [int(st["id"][1:]) for _, st in runs(cfg)]) + 1; C.write_json(p, {"last": n}); return f"M{n:04d}"


def base_of(cfg, path, src):
    """VM のフォルダ（データセンター名_フォルダ名_VM名）。別の VM と名前が重複する場合は、末尾に番号を付ける"""
    dc, sub = place(path); name = "_".join(x for x in (*dc.strip("/").split("/"), *sub.split("/"), path.rsplit("/", 1)[-1]) if x)
    name = re.sub(r'[<>:"/\\|?*#%\x00-\x1f]', "-", urllib.parse.unquote(name))[:80].rstrip(". "); have = {}
    for d, st in runs(cfg): have.setdefault(os.path.basename(os.path.dirname(d)).lower(), set()).add(st["srcId"])
    for k in range(1, 1000):
        x = name if k == 1 else f"{name}_{k}"; p = os.path.join(cfg["stateDir"], x)
        if have.get(x.lower(), set()) == {src} or x.lower() not in have and not os.path.exists(p): return p
    raise C.Stop(t("Cannot create the folder for the record: {name}", name=name))


def latest(cfg):
    """移行元の VM ごとに、最新の移行の記録を返す"""
    out = {}
    for d, st in runs(cfg): out.pop(st["srcId"], None); out[st["srcId"]] = (d, st)
    return list(out.values())


class Busy(C.Refuse):
    """同じ VM を、別のターミナルで処理している"""
    def __init__(self, info): self.info = info; super().__init__((t("Another terminal is running \"{op}\" for this VM", op=label(info['op']) if info.get('op') else t("a process")), busy_text(info), [t("Wait until the running process finishes"), t("You can migrate other VMs at the same time")]))


def busy_text(i): return t("Source: {path}\nID: {id} (started at {started})", path=i.get('path') or t("unknown"), id=i.get('id') or t("not issued yet"), started=(i.get('started') or t("unknown")).replace('T', ' '))


class Both:
    def __init__(self, locks): self.locks = locks
    def note(self, **k): [l.note(**k) for l in self.locks]


@contextlib.contextmanager
def locked(cfg, op, path, src, name, **info):
    """移行元の VM と、移行先の名前の両方を、処理の完了まで1つのプロセスで排他的に保持する"""
    info = {"op": op, "path": path, "name": name, "src": src, "vcenter": vcenter(), "started": now(), "pid": os.getpid(), **info}; got = []
    try:
        for f in ("src-" + src, "dst-" + name):
            p = C.shared(cfg, "locks", re.sub(r"[^A-Za-z0-9.-]", "_", f) + ".lock"); l = C.Lock(p, info)
            try: l.__enter__()
            except BlockingIOError: raise Busy(C.holder(p) or {})
            got.append(l)
        yield Both(got)
    finally:
        for l in reversed(got): l.__exit__()


def active(cfg):
    """実行中の移行とクリーンアップを、{管理番号（発行前は移行元の ID）: 情報} で返す"""
    out = {}; d = C.shared(cfg, "locks", "x")[:-2]
    for f in sorted(os.listdir(d)):
        i = C.holder(os.path.join(d, f)) if f.startswith("src-") else None
        if i: out[i.get("id") or i.get("src")] = i
    return out


def history(cfg, r, name, op, result, detail="", number=""):
    """実行した操作を1行追加する（開始できなかった場合も、理由とともに記録する）"""
    C.append(C.shared(cfg, HISTORY), r.redact(dumps({"time": now(), "id": number, "vm": name, "op": op, "result": result, "detail": one_line(detail)})) + "\n")


def lines(path):
    """1行ずつの記録を読む。書き込み途中の行は無視する"""
    out = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            for l in f:
                with contextlib.suppress(ValueError): out.append(loads(l))
    return out


def audit_rows(path):
    """vCenter への操作を、開始と終了を対にして返す。連続する同じ操作（停止待ちなど）は、1行に集約して回数を示す"""
    rows, by, out = [], {}, []
    for x in lines(path):
        if "start" in x: by[x["id"]] = r = {"start": x["start"], "end": "", "n": 1, "class": x["class"], "kind": x["kind"], "command": x["command"], "result": "no-record"}; rows.append(r)
        elif x["id"] in by: by[x["id"]].update(end=x["end"], result=x["result"])
    for r in rows:
        if out and all(out[-1][k] == r[k] for k in ("command", "result")): out[-1]["n"] += 1; out[-1]["end"] = r["end"]
        else: out.append(r)
    return out


def tree_size(p):
    if os.path.isfile(p): return os.path.getsize(p)
    n = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            with contextlib.suppress(OSError): n += os.path.getsize(os.path.join(r, f))
    return n


def still_needs(st):
    """実行中の移行が今後使用する容量を（{フォルダ: バイト}）で返す"""
    out = {}
    for stage, top, own in ((S_EXPORT, st["target"]["workDir"], os.path.join(st["target"]["workDir"], st["name"])), (S_OVA, st["target"]["ovaDir"], os.path.join(st["target"]["ovaDir"], st["name"] + ".ova"))):
        if st["stages"].get(stage, {}).get("status") != DONE: out[top] = out.get(top, 0) + max(0, st["reserve"] - max(tree_size(own), tree_size(own + ".partial")))
    return out


def describe(st, busy=None):
    """記録から、状態（共通の値）・工程・理由・残りの容量・次の作業を判定する。busy：該当する移行を処理中のプロセスの情報"""
    s = st["stages"]; get = lambda k: s.get(k, {}).get("status"); size = sum(tree_size(x["path"]) for x in st["files"]); done = [k for k in STAGES if get(k) == DONE]
    at_ = lambda k: f"{STAGES.index(k) + 1}/{len(STAGES)} {label(k)}" if k else ""; op = (busy or {}).get("op"); at = next((k for k in STAGES if get(k) in (RUNNING, FAILED, REVIEW)), next((k for k in STAGES if get(k) != DONE), None)); why = s.get(at, {}).get("reason", "") if at else ""
    if busy: return dict(state=RUNNING, op=op, stage=at_(at) if op == MOVE else label(op), reason="", size=size, next=t("An administrator shuts down the source VM") if at == S_POWER and op == MOVE else t("Wait for completion"))
    if len(done) == len(STAGES): return dict(state=DONE, stage=f"{len(STAGES)}/{len(STAGES)}", reason="", size=size, next=t("None") if st.get("cleaned") else t("Check the VM, then run \"Clean up (completed)\""))
    if at and get(at) == RUNNING: why = t(CUT)
    if st["vmCreated"]: return dict(state=REVIEW, stage=at_(at), reason=why, size=size, next=t("Check that the VM has started in the Harvester UI"))
    return dict(state=FAILED, stage=at_(at), reason=why or t(CUT), size=size, next=t("Run \"Migrate\"") if st.get("cleaned") else t("Fix the cause, then run \"Clean up (failed)\""))
