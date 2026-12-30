"""共通の定数・例外・関数"""
import contextlib, datetime, json, os, re, sys, time, unicodedata, uuid
import yaml
from messages import dumps, join, loads, t

TOOL = "vm-migrate v0.10.0"
# 記録に保存する値。表示する名前は messages.NAMES で決める
STAGES = S_CHECK, S_POWER, S_EXPORT, S_OVA, S_PVC, S_CONVERT, S_MANIFEST, S_BOOT, S_COMPARE = "read", "shutdown", "export", "ova", "pvc", "convert", "manifest", "start", "verify"
RUNNING, DONE, FAILED, REVIEW = "running", "completed", "failed", "review"          # 工程の状態
MOVE, AFTER, UNDO = "migrate", "cleanup-completed", "cleanup-failed"          # 操作
MARK = re.compile("\x02[a-z]+\x03|\x04")          # 表示色の目印（console.tint）。文字幅に含めない
DISK_BUS = NIC_MODEL = "virtio"          # virt-v2v が virtio のドライバーを導入する前提
VMSPEC = "harvester-vmspec"              # vm-import-controller の関数を呼び出すプログラム（src/vmspec）。このフォルダまたは親フォルダに配置する
Y_BEGIN, Y_END = "=====BEGIN-V2V-YAML=====", "=====END-V2V-YAML====="
F_IN, F_VIC, F_V2V = "input_VirtualMachineImport.yaml", "definition_vm-import-controller.yaml", "definition_virt-v2v.yaml"
MAC_RE = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")
MAX_DISKS = 26
SLEEP = time.sleep


class Stop(Exception):
    """理由を示して停止する"""


class Refuse(Stop):
    """移行・クリーンアップを開始できない。リソースの作成と変更は行っていない。items は（理由, 発生事象, 次の作業）のリスト"""
    def __init__(self, *items): self.items = items; super().__init__(join(x[0] for x in items))


class ConfigError(Exception):
    """引数・設定の誤り（終了コード 2）"""


def interactive(): return sys.stdin.isatty()
def dump(docs): return yaml.safe_dump_all(docs, allow_unicode=True, sort_keys=False)
def dur(n): return t("{minutes} min {seconds} s", minutes=int(n) // 60, seconds=f'{int(n) % 60:02d}') if n >= 60 else t("{n} s", n=int(n))
def when(t): return datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
def gib(n): return f"{n / 2 ** 30:.1f} GiB"
def width(s): return sum(2 if unicodedata.east_asian_width(c) in "FWA" else 1 for c in MARK.sub("", str(s)))
def pad(s, n): return str(s) + " " * max(1, n - width(s))
def now(): return datetime.datetime.now().isoformat(timespec="seconds")


def qty(q):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KMGT]i?)?", str(q))
    if not m: return str(q)
    u = m[2] or ""; return int(float(m[1]) * (1024 if u.endswith("i") else 1000) ** ("KMGT".index(u[0]) + 1 if u else 0))


def replace(tmp, path):
    """書き込み済みのファイルで置換する。Windows では、ほかのプロセスが読み取り中の場合に失敗するため、待機後にリトライする"""
    for i in range(25):
        try: return os.replace(tmp, path)
        except PermissionError:
            if i == 24: raise
            time.sleep(0.2)


def write_text(path, text):
    """一時ファイルに書き込んだ後、アトミックに置換する。異常終了時も、更新前または更新後の内容が完全な状態で残る"""
    tmp = f"{path}.{os.getpid()}-{uuid.uuid4().hex[:6]}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f: f.write(text); f.flush(); os.fsync(f.fileno())
        replace(tmp, path)
    finally:
        with contextlib.suppress(OSError): os.remove(tmp)


def write_json(path, x): write_text(path, dumps(x, indent=1))


def read_json(path, default=None):
    """読み取れない場合は default を返す。Windows では、置換中に読み取りが失敗する場合があるため、待機後にリトライする"""
    for i in range(10):
        try:
            with open(path, encoding="utf-8") as f: return loads(f.read())
        except PermissionError: time.sleep(0.1)
        except (OSError, ValueError): return default
    return default


FAR = 1 << 30          # ロックするバイト位置。データの範囲外を指定し、Windows でもほかのプロセスがデータを読み取れるようにする


def _grab(f, wait):
    """ロックを取得する。wait 秒まで待機し、取得できなければ BlockingIOError"""
    end = time.monotonic() + wait
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(FAR); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.monotonic() >= end: raise BlockingIOError(f.name)
            time.sleep(0.02)


def _free(f):
    if os.name == "nt":
        import msvcrt
        f.seek(FAR); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)          # Linux では、ファイルを閉じるとロックが解放される


class Lock:
    """多重起動を防止するファイルロック。処理の終了または異常終了時に、OS が自動で解放する。info：ロックの保持者の情報"""
    def __init__(self, path, info=None, wait=2.0): self.path, self.info, self.wait, self.f = path, dict(info or {}), wait, None

    def note(self, **more):
        self.info.update(more); self.f.seek(0); self.f.truncate(); self.f.write(json.dumps(self.info, ensure_ascii=False).encode()); self.f.flush()

    def __enter__(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600); self.f = os.fdopen(fd, "r+b", buffering=0)
        try: _grab(self.f, self.wait)
        except BaseException: self.f.close(); raise
        if self.info: self.note()
        return self

    def __exit__(self, *_):
        try:
            if self.info: self.f.seek(0); self.f.truncate()
            _free(self.f)
        finally: self.f.close()


def holder(path):
    """ロックを保持しているプロセスの情報。保持者がなければ None"""
    if not os.path.isfile(path) or not os.path.getsize(path): return None
    try:
        with Lock(path, wait=0.3): return None
    except BlockingIOError: return read_json(path) or None


def append(path, text):
    """記録に追記する。同時に書き込んでも、行の混在と欠落は生じない"""
    with open(path, "ab", buffering=0) as f:
        _grab(f, 30)
        try: f.seek(0, 2); f.write(text.encode("utf-8"))
        finally: _free(f)


def shared(cfg, *names):
    """internalの格納先。通常は参照不要"""
    p = os.path.join(cfg["stateDir"], "internal", *names); os.makedirs(os.path.dirname(p) if names else p, exist_ok=True); return p


def guard(cfg, name="shared"):
    """全体で共有するデータ（管理番号、空き容量の予約、前回の選択、一覧）の更新中だけ保持するロック。取得できるまで待機する"""
    return Lock(shared(cfg, "locks", name + ".lock"), wait=60)
