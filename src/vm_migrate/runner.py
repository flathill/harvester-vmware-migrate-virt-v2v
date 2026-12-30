"""govc・kubectl・tar の呼び出し。許可した操作だけを実行し、実行したコマンドをすべて記録する。vCenter への操作は、別のファイルにも記録する"""
import json, os, re, subprocess, time, urllib.parse, uuid
import common as C
from common import FAILED, Stop, now
from messages import N, name, Text, t

AUDIT, COMMANDS = "vcenter-operations.jsonl", "commands.log"


def secrets_of(env):
    u = env.get("GOVC_URL") or ""; out = {env.get("GOVC_PASSWORD"), env.get("GOVC_USERNAME"), u if "@" in u else None}
    try:
        p = urllib.parse.urlsplit(u if "://" in u else "https://" + u); out |= {p.username, p.password}
    except ValueError: pass
    out |= {urllib.parse.unquote(x) for x in out if x} | {urllib.parse.quote(x, safe="") for x in out if x}
    return sorted((x for x in out if x and len(x) >= 3), key=len, reverse=True)


READ, EXPORT, STOP, DENIED = "read", "export", "stop", "denied"          # vCenter への操作の区分
VC_OPS = {"vm.info": (READ, N("Read: VM configuration and power state")), "datastore.ls": (READ, N("Read: size of disk files")), "find": (READ, N("Read: search for objects")), "object.collect": (READ, N("Read: properties of vCenter, ESXi hosts, and port groups")), "export.ovf": (EXPORT, N("Export: read the disks of a powered-off VM"))}
SUCCEEDED = "succeeded"


class Runner:
    """govc・kubectl・tar を実行する。移行元（vCenter）に対しては VC_OPS の5つ（参照4つとエクスポート）だけを許可する。停止・起動・設定変更・削除は拒否する"""
    READ = {("govc", "vm.info"), ("govc", "datastore.ls"), ("govc", "find"), ("govc", "object.collect"), ("kubectl", "get"), ("kubectl", "logs")}
    WRITE = {("govc", "export.ovf"), ("kubectl", "create"), ("kubectl", "exec"), ("kubectl", "delete pod"), ("kubectl", "delete persistentvolumeclaim"), ("tar", "-C")}

    def __init__(self, cfg, allow_write, folder=None, timeout=300):
        """folder：コマンドの記録を書き込むフォルダ。未確定の間は、record_to() の呼び出しまでメモリに保持する"""
        self.cfg, self.allow_write, self.folder, self.timeout = cfg, allow_write, folder, timeout; self.waiting = []; self.seen = {}

    def record_to(self, folder):
        self.folder = folder; w, self.waiting = self.waiting, []
        for f, x in w: self._put(f, x)

    def _put(self, file, x):
        if self.folder: C.append(os.path.join(self.folder, file), self.redact(x) + "\n")
        else: self.waiting.append((file, x))

    def flush(self):
        """繰り返したコマンドの回数を記録する。工程の切り替わりと終了時に呼び出す"""
        for (cmd, ok), (n, last) in self.seen.items():
            if n > 1: self._put(COMMANDS, t("{last}  {name}  Ran the same command {n} more times (last time shown)  {cmd}", last=last, name=name(ok), n=n - 1, cmd=cmd))
        self.seen = {}

    def logged(self, tool, args, fn, kind=None, note="", long=False):
        """開始と終了を記録し、結果を返す。kind：vCenter への操作の（区分, 内容）。連続する参照コマンドは、最初の1行と回数だけを記録する"""
        cmd = " ".join([tool, *args]) + (t(" ({note})", note=note) if note else ""); vc = kind or tool == "govc" and VC_OPS.get(args[0], (DENIED, N("Not allowed"))); i = uuid.uuid4().hex[:8]; ok = FAILED; at = now(); began = time.monotonic()
        if vc: self._put(AUDIT, json.dumps({"id": i, "start": at, "command": " ".join([tool, *args]), "class": vc[0], "kind": vc[1]}, ensure_ascii=False))
        if long: self._put(COMMANDS, t("{at}  Started           {cmd}", at=at, cmd=cmd))
        try: out = fn(); ok = SUCCEEDED; return out
        finally:
            if vc: self._put(AUDIT, json.dumps({"id": i, "end": now(), "result": ok}, ensure_ascii=False))
            n, _ = self.seen.get((cmd, ok), (0, "")); self.seen[(cmd, ok)] = (n + 1, at)
            if not n: self._put(COMMANDS, t("{at}  {name}  {seconds} s  {cmd}", at=at, name=name(ok), seconds=f'{round(time.monotonic() - began):4d}', cmd=cmd))

    def redact(self, text):
        if isinstance(text, Text): return text.map(self.redact)
        for s in secrets_of(os.environ): text = text.replace(s, "***")
        return text

    def _argv(self, tool, args, allowed):
        op = " ".join(args[:2]) if tool == "kubectl" and args[0] == "delete" else args[0]
        if (tool, op) not in allowed: raise RuntimeError(t("This operation is not allowed: {tool} {op}", tool=tool, op=op))
        env = {k: v for k, v in os.environ.items() if tool == "govc" or not k.startswith("GOVC_")}
        if tool == "govc":
            env["GOVC_PERSIST_SESSION"] = "false"        # vCenter のセッションをディスクに保存しない
            for k in ("GOVC_DEBUG", "GOVC_VERBOSE", "GOVC_TRACE"): env.pop(k, None)   # 通信の内容を出力しない
        pre = ["--kubeconfig", self.cfg["kubeconfig"], "--context", self.cfg["kubeContext"]] if tool == "kubectl" else []
        if tool == "tar" and os.name == "nt": return [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe"), "--format", "gnutar"] + list(args), env      # Windows に付属する tar。Linux の tar と同じ形式で作成する
        return [tool] + pre + list(args), env

    def _run(self, argv, env, stdin):
        try:
            r = subprocess.run(argv, env=env, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               encoding="utf-8", errors="replace", timeout=self.timeout)
        except FileNotFoundError: raise Stop(t("{tool} was not found", tool=argv[0]))
        except subprocess.TimeoutExpired: raise Stop(t("{tool} did not respond within {timeout} seconds", tool=argv[0], timeout=self.timeout))
        if r.returncode: raise Stop(t("{tool} failed (exit code {code}): {detail}", tool=argv[0], code=r.returncode, detail=self.redact(r.stderr or r.stdout).strip()[-800:]))
        return r.stdout

    def read(self, tool, *args):
        argv, env = self._argv(tool, args, self.READ); return self.logged(tool, args, lambda: self._run(argv, env, None))

    def write(self, tool, *args, stdin=None, vcenter=None, note=""):
        """vcenter：移行先の Pod から vCenter を参照する操作の（区分, 内容）。note：作成したリソースの説明"""
        if not self.allow_write: raise RuntimeError(t("A read-only process cannot run operations that make changes"))
        argv, env = self._argv(tool, args, self.WRITE); return self.logged(tool, args, lambda: self._run(argv, env, stdin), vcenter, note)

    def write_long(self, tool, *args, logfile, progress):
        """長時間の操作を実行する。出力はマスキングしてファイルへ書き、30秒ごとに progress() を呼び出す"""
        if not self.allow_write: raise RuntimeError(t("A read-only process cannot run operations that make changes"))
        argv, env = self._argv(tool, args, self.WRITE); self.logged(tool, args, lambda: self._run_long(tool, argv, env, logfile, progress), long=True)

    def _run_long(self, tool, argv, env, logfile, progress):
        raw = b""
        try: p = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except FileNotFoundError: raise Stop(t("{tool} was not found", tool=tool))
        try:
            while True:
                try: out, _ = p.communicate(timeout=30); raw = out or b""; break
                except subprocess.TimeoutExpired: progress()
        except BaseException:
            p.terminate(); p.wait(); raise
        text = self.redact(re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw.decode("utf-8", "replace")).replace("\r", "\n"))
        C.append(logfile, text)
        if p.returncode: raise Stop(t("{tool} failed (exit code {code}). Log: {log}\n  {detail}", tool=tool, code=p.returncode, log=logfile, detail=text.strip()[-500:]))
