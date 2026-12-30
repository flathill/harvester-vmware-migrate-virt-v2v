"""停止許可の確認。停止の処理は、このツールには含まれない。allow-stop フォルダに stop_source.py がある場合だけ呼び出す"""
import os, subprocess, sys
from common import Stop
from runner import STOP
from messages import N, t

FILE = "stop_source.py"


def folder(): return os.environ.get("VMOVA_STOP") or os.path.join(os.environ.get("VMOVA_REPORT") or os.path.dirname(os.path.abspath(__file__)), "allow-stop")
def script(): p = os.path.join(folder(), FILE); return p if os.path.isfile(p) else None


def allowed(): return bool(script())


def request(job, uuid):
    """停止を1回だけ要求する。要求できなければ、管理者による停止を待機する"""
    p = script()
    def call():
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", p, job.path, uuid], stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", timeout=700)
        if r.returncode: raise Stop(t(job.r.redact((r.stderr or r.stdout).strip())[-300:]))
    try: job.r.logged(FILE, [job.path], call, (STOP, N("Shutdown request: vm.power -s (guest OS shutdown) once, after checking the state with vm.info (allowed by the file in the allow-stop folder)")))
    except (Stop, OSError, subprocess.TimeoutExpired) as e: job.say(t("  The shutdown could not be requested ({error}). Waiting for an administrator to shut down the VM", error=e)); return
    job.say(t("  Requested a shutdown of the guest OS. The power is not turned off forcibly"))
