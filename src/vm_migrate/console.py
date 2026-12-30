"""画面の表示と入力。表示と入力を、制御コードを除いて、すべてログに記録する。色は、呼び出し側が種類（CODE のキー）で指定し、ターミナルへの出力時だけ付ける"""
import getpass, os, re, sys, urllib.parse
import common as C
from common import now
from messages import name, t

RESET = "\x1b[0m"; CODE = {"head": "\x1b[96m", "next": "\x1b[38;5;215m", "bad": "\x1b[91m", "good": "\x1b[92m", "ask": "\x1b[93m", "dim": "\x1b[90m"}          # 見出し・工程、次の作業・注意、失敗・異常、完了・正常、入力、途中経過
COLOR = False; SHARED = RECORD = None; WAITING = None


def start(cfg):
    """ログの出力先を設定し、ターミナルの場合は色付き表示を有効にする"""
    global SHARED, COLOR
    SHARED = C.shared(cfg, "screen.log"); COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and _vt()


def _vt():
    if os.name != "nt": return os.environ.get("TERM") != "dumb"
    import ctypes
    k = ctypes.windll.kernel32; h = k.GetStdHandle(-11); m = ctypes.c_uint32(); return bool(k.GetConsoleMode(h, ctypes.byref(m)) and k.SetConsoleMode(h, m.value | 4))


def begin():
    """VM 1台分のログの記録を開始する。記録用フォルダの作成前は、メモリにバッファリングする"""
    global RECORD, WAITING
    RECORD, WAITING = None, []


def attach(path):
    global RECORD, WAITING
    RECORD, w, WAITING = path, WAITING or [], None
    if w: C.append(path, "".join(w))


def end():
    global RECORD, WAITING
    RECORD = WAITING = None


def mask(text):
    """パスワードをマスキングする"""
    p = {os.environ.get("GOVC_PASSWORD") or ""}
    try: p.add(urllib.parse.urlsplit(os.environ.get("GOVC_URL") or "").password or "")
    except ValueError: pass
    for x in sorted((y for x in p for y in (x, urllib.parse.unquote(x), urllib.parse.quote(x, safe="")) if len(y) >= 3), key=len, reverse=True): text = text.replace(x, "***")
    return text


def log(text):
    t = now(); out = "".join(f"{t} {l}\n" for l in text.split("\n"))
    if RECORD: C.append(RECORD, out)
    elif WAITING is not None: WAITING.append(out)
    if SHARED: C.append(SHARED, "".join(f"{l[:19]} [{os.getpid()}]{l[19:]}" for l in out.splitlines(True)))


def tint(kind, text): return f"\x02{kind}\x03{text}\x04"          # 行の一部だけに色を付ける
KIND = {"ok": "good", "completed": "good", "ng": "bad", "failed": "bad", "unknown": "next", "review": "next", "running": "head"}
def state(value): return tint(KIND[value], name(value))          # 状態の表示名
def plain(text): return C.MARK.sub("", text)


def paint(line, kind=None):
    if not COLOR: return plain(line)
    if kind and line: return CODE[kind] + plain(line) + RESET
    return C.MARK.sub(lambda m: RESET if m[0] == "\x04" else CODE[m[0][1:-1]], line)


def say(msg="", kind=None):
    msg = mask(str(msg)); log(plain(msg)); print("\n".join(paint(l, kind) for l in msg.split("\n")), flush=True)


def ask(prompt, secret=False):
    """1行の入力を受け取る。パスワードの入力値は、記録しない"""
    q = f"{prompt}: "; q = CODE["ask"] + q + RESET if COLOR else q
    try: a = (getpass.getpass if secret else input)(q).strip()
    except (KeyboardInterrupt, EOFError): log(t("{prompt}: (canceled)", prompt=prompt)); raise
    log(mask(f"{prompt}: {t("(entered, not recorded)") if secret and a else a or t("(Enter)")}")); return a


def screen(*path):
    """画面を消去し、現在の階層を1行目に表示する"""
    if COLOR: print("\x1b[2J\x1b[3J\x1b[H", end="")
    else: print()
    say(t(" > ").join(("vm-migrate", *path)), "head")


def pause(): ask(t("Press Enter to return to the main menu"))
