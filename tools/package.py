#!/usr/bin/env python3
"""Create the folder and the zip file to place on the Windows server. Runs on Windows and Linux.
Usage: python tools/package.py <path of harvester-vmspec> <new output folder> [--cache <folder for downloaded components>]
Prerequisites: Python 3.12 or later, the packages in requirements.txt, harvester-vmspec built with src/vmspec/build.sh, and an Internet connection.
govc, kubectl, and Python (embeddable package) are downloaded from their publishers, and are used only if they match the hash values below."""
import argparse, hashlib, importlib.metadata as meta, os, shutil, sys, urllib.request, zipfile
import et_xmlfile, openpyxl, yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SRC = os.path.join(ROOT, "src", "vm_migrate")
sys.dont_write_bytecode = True; sys.path.insert(0, SRC)
import versions
PARTS = {  # 名前: (取得元, SHA-256)
    "govc_Windows_x86_64.zip": ("https://github.com/vmware/govmomi/releases/download/v0.56.2/govc_Windows_x86_64.zip", "c9a050960da949317da230b0def5aa480a4138db96968d6919afd0c9a19f6b40"),
    "kubectl.exe": ("https://dl.k8s.io/release/v1.37.2/bin/windows/amd64/kubectl.exe", "1691938f7de0e931969f9968c3601cf32d6b0d573573afb4ce471f3d28f51984"),
    "python-3.13.17-embed-amd64.zip": ("https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip", "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38")}
NOTES = {"README.txt": """stop_source.py is a script that requests a shutdown of the guest OS of the source VM.
It is not used in the initial state. vm-migrate waits until an administrator shuts down the source VM.

Moving this file to the "allow-stop" folder means that you allow the shutdown.
After that, vm-migrate requests a shutdown once, without asking each time, when it migrates a running VM. It never turns off the power forcibly.
To withdraw the permission, move the file back to this folder.
""", "README.ja.txt": """stop_source.py は、移行元の VM に、ゲスト OS のシャットダウンを要求するスクリプトです。
初期状態では使用しません。vm-migrate は、管理者が移行元を停止するまで待機します。

このファイルを「allow-stop」フォルダへ移動すると、停止を許可したものとみなします。
以後、稼働中の VM を移行するときは、個別の確認なしに、シャットダウンを1回要求します。強制的な電源断は行いません。
許可を取り消す場合は、このフォルダへ戻してください。
"""}


def sha(path):
    with open(path, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()


def fetch(name, cache):
    """公開元から取得する。取得済みのファイルがあれば再利用する。ハッシュ値が一致しなければ停止する"""
    url, want = PARTS[name]; path = os.path.join(cache, name)
    if not os.path.exists(path):
        print(f"Downloading {url}", flush=True)
        with urllib.request.urlopen(url, timeout=120) as r, open(path + ".part", "wb") as f: shutil.copyfileobj(r, f)
        os.replace(path + ".part", path)
    if sha(path) != want: sys.exit(f"NG: The hash value of {name} does not match. Check {path}")
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("vmspec"); p.add_argument("out"); p.add_argument("--cache", default=os.path.join(ROOT, ".cache")); a = p.parse_args()
    if os.path.exists(a.out): sys.exit(f"NG: The output folder already exists: {a.out}")
    if sha(a.vmspec) != versions.SHA256: sys.exit("NG: harvester-vmspec does not match the value in versions.py. Build it again with src/vmspec/build.sh")
    os.makedirs(a.cache, exist_ok=True); part = {n: fetch(n, a.cache) for n in PARTS}
    top = os.path.join(a.out, "vm-migrate"); b = os.path.join(top, "bin"); py = os.path.join(b, "python"); app = os.path.join(b, "app"); lic = os.path.join(b, "licenses")
    for d in (py, app, lic): os.makedirs(d)
    with zipfile.ZipFile(part["govc_Windows_x86_64.zip"]) as z:
        z.extract("govc.exe", b)
        with open(os.path.join(lic, "govc.txt"), "wb") as f: f.write(z.read("LICENSE.txt"))
    with zipfile.ZipFile(part["python-3.13.17-embed-amd64.zip"]) as z: z.extractall(py)
    shutil.copy(part["kubectl.exe"], b); shutil.copy(a.vmspec, os.path.join(b, "harvester-vmspec"))
    shutil.copytree(os.path.dirname(yaml.__file__), os.path.join(py, "yaml"), ignore=shutil.ignore_patterns("__pycache__", "*.pyd", "*.so"))
    for m in (openpyxl, et_xmlfile): shutil.copytree(os.path.dirname(m.__file__), os.path.join(py, m.__name__), ignore=shutil.ignore_patterns("__pycache__"))
    for n in ("pyyaml", "openpyxl", "et_xmlfile"):          # コンポーネントのライセンスのコピー
        for i, f in enumerate(x for x in meta.distribution(n).files if "licen" in str(x).lower()): shutil.copy(f.locate(), os.path.join(lic, f"{n}{i or ''}.txt"))
    for n in ("LICENSE", "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.ja.md"): shutil.copy(os.path.join(ROOT, n), top)
    for n in sorted(os.listdir(SRC)):
        if n.endswith((".py", ".json")): shutil.copy(os.path.join(SRC, n), app)
    for n in ("setup.ps1", "launch.cmd"): shutil.copy(os.path.join(ROOT, "windows", n), b)
    for n, x in (("setup", "setup"), ("vm-migrate", "menu")):
        with open(os.path.join(top, n + ".cmd"), "w", encoding="ascii", newline="\r\n") as f: f.write(f'@call "%~dp0bin\\launch.cmd" {x}\n')
    # 停止スクリプトは、呼び出されないフォルダに格納する。使用の可否は利用者が判断する
    opt = os.path.join(top, "optional"); os.mkdir(opt); os.mkdir(os.path.join(top, "allow-stop")); shutil.copy(os.path.join(ROOT, "src", "optional", "stop_source.py"), opt)
    for n, x in NOTES.items():
        with open(os.path.join(opt, n), "w", encoding="utf-8-sig", newline="\r\n") as f: f.write(x)
    rows = sorted((os.path.relpath(os.path.join(d, f), top).replace(os.sep, "/"), sha(os.path.join(d, f))) for d, _, fs in os.walk(top) for f in fs)
    with open(os.path.join(b, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f: f.writelines(f"{h}  {n}\n" for n, h in rows)
    print("Created " + shutil.make_archive(os.path.join(a.out, "vm-migrate"), "zip", a.out, "vm-migrate"))


if __name__ == "__main__": main()
