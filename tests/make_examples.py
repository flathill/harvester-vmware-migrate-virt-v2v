"""ドキュメントの画面（docs/images/<言語>/screen-*.svg）と、移行結果のサンプル（examples/<言語>/）を、日本語と英語の両方で再作成する。
使用方法: python tests/make_examples.py <出力先の新規フォルダ>
自動テストと同じ、vCenter と Harvester のモックを使用する。実在の環境には接続しない。値はすべて架空。"""
import contextlib, html, io, os, re, shutil, socket, sys, unittest.mock as mock, zipfile
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_vm_migrate as T
from test_vm_migrate import C, World, lang, config, console, envcheck, main, sample

COLOR = {"96": "#61d6d6", "38;5;215": "#ffaf5f", "91": "#e74856", "92": "#16c60c", "93": "#f9f1a5", "90": "#8a8a8a"}


def svg(text, title):
    """ターミナルの画面を、色付きの SVG に変換する。全角文字は2文字幅とする"""
    lines = text.strip("\n").split("\n"); cw, ch = 8, 20; wide = lambda s: sum(2 if ord(c) > 255 else 1 for c in s)
    plain = [re.sub(r"\x1b\[[0-9;]*m", "", x) for x in lines]; w = max(map(wide, plain)) * cw + 32; h = len(lines) * ch + 24; o = []
    for i, l in enumerate(lines):
        x, col = 0, "#dcdcdc"
        for part in re.split(r"(\x1b\[[0-9;]*m)", l):
            if part.startswith("\x1b"): col = COLOR.get(part[2:-1], "#dcdcdc"); continue
            for run in re.findall(r" +|[^ ]+", part):          # 空白で区切り、位置を個別に指定する（フォントの文字幅の差による列の不整合を防止）
                if run[0] != " ": o.append(f'<text x="{16 + x * cw}" y="{26 + i * ch}" fill="{col}" textLength="{wide(run) * cw}" lengthAdjust="spacingAndGlyphs">{html.escape(run)}</text>')
                x += wide(run)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" role="img" aria-label="{html.escape(title)}"><rect width="{w}" height="{h}" fill="#0c0c0c"/><g font-family="\'BIZ UDGothic\',\'MS Gothic\',\'Noto Sans Mono CJK JP\',monospace" font-size="15">{"".join(o)}</g></svg>\n'


class Demo(T.Base):
    def runTest(self): pass

    def play(self, w, *answers, secrets=()):
        """メイン画面から、入力値を順に与えて実行する。色情報を含む画面の文字列を返す"""
        it = iter([*answers, "0"]); sec = iter(secrets); o = io.StringIO()
        def inp(q=""):
            a = next(it, None); print(f"{q}{a}")
            if a is None: raise AssertionError("入力値が不足しています：\n" + o.getvalue()[-2500:])
            return a
        def pw(q=""): print(q); return next(sec)
        keep = lambda cfg: setattr(console, "COLOR", True)          # ターミナルではないため、色を明示的に付与する
        real = console.start
        def start(cfg): real(cfg); keep(cfg)
        with mock.patch.object(C, "interactive", lambda: True), mock.patch.object(console, "input", inp, create=True), mock.patch.object(console.getpass, "getpass", pw), mock.patch.object(console, "start", start), \
             mock.patch.object(envcheck, "server", lambda cfg: (envcheck.SV, envcheck.OK, lang(r"D:\migration の空き 412.0 GiB、NFS サーバー稼働中", r"D:\migration has 412.0 GiB free. The NFS server is running"), "")), contextlib.redirect_stdout(o): rc = main.main(["--config", self.cfg], T.runner_for(w))
        assert rc == 0 and not list(it), o.getvalue(); return o.getvalue()


RUN = re.compile(r"\b(M\d{4})_\d{8}-\d{6}")          # 再作成時も、サンプルのパスを固定する
NAD = "network-attachment-definitions.k8s.cni.cncf.io"
FOLDER = "/Datacenter/vm/Production"
ALL = [(f"{FOLDER}/app-server01", False, False), (f"{FOLDER}/db-server01", False, False), (f"{FOLDER}/web-server01", True, False), ("/Datacenter/vm/Test/test-vm01", False, False)]


def world(kind, name, uid):
    w = World(sample(kind)); v = w.doc["virtualMachines"][0]; v["config"].update(name=name, uuid=uid, instanceUuid=uid); v["name"] = name; w.path = f"{FOLDER}/{name}"; w.more = [x for x in ALL if x[0] != w.path]
    w.obj.pop(("storageclass", "example-sc")); w.put("storageclass", "", "harvester-longhorn", {"provisioner": "driver.longhorn.io", "volumeBindingMode": "Immediate"})
    for n, vid in (("example-lan", "10"), ("example-net2", "20")): w.put(NAD, "example-ns", n, {}, {"network.harvesterhci.io/clusternetwork": "mgmt", "network.harvesterhci.io/vlan-id": vid})
    return w


def clean(text, d):
    """一時フォルダのパスを、手順書のパスに置き換える"""
    for a, b in ((os.path.join(d.c["workDir"]), r"D:\migration\work"), (d.c["ovaDir"], r"D:\migration"), (d.c["stateDir"], r"D:\vm-migrate\results"), (d.d, r"D:\vm-migrate")):
        for f in (lambda s: s, lambda s: s.replace("\\", "\\\\"), lambda s: s.replace("\\", "/")): text = text.replace(f(a), f(b))
    return RUN.sub(r"\1_20260101-090000", text).replace(socket.gethostname(), "MIGRATION01")


def save(src, dst, d):
    """サンプルとして保存する。Excel は、セル内の文字列だけを置換する"""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not src.endswith(".xlsx"):
        with open(src, encoding="utf-8", newline="") as f: t = clean(f.read(), d)
        with open(dst, "w", encoding="utf-8", newline="") as f: f.write(t); return
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist(): b.writestr(n, clean(a.read(n).decode("utf-8"), d).encode("utf-8") if n.endswith((".xml", ".rels")) else a.read(n))


def cut(t, begin, end, nth=0):
    """画面の文字列から、begin を含む行の先頭から end を含む行の末尾までを抽出する"""
    plain = lambda s: re.sub(r"\x1b\[[0-9;]*[mJH]", "", s); lines = [re.sub(r"\x1b\[(?:[23]J|H)", "", x) for x in t.split("\n")]
    a = [i for i, x in enumerate(lines) if plain(x).startswith(begin)][nth]; b = next(i for i in range(a, len(lines)) if plain(lines[i]).startswith(end)); return "\n".join(lines[a:b + 1])


def make(out, language):
    T.LANGUAGE = language; T.KNOWN.clear(); d = Demo(); d.setUp(); img = os.path.join(out, "images", language); ex = os.path.join(out, "examples", language); os.makedirs(img)
    try:
        d.c["storageClass"] = "harvester-longhorn"; d.write_cfg(); [os.environ.pop(k, None) for k in ("GOVC_URL", "GOVC_USERNAME", "GOVC_PASSWORD")]
        first = ("vcenter.example.com", "migration@vsphere.local"); pick = (FOLDER,); real = shutil.disk_usage; usage = lambda p: real(p)._replace(free=412 * 2 ** 30)
        def forget(): [os.environ.pop(k, None) for k in ("GOVC_URL", "GOVC_USERNAME", "GOVC_PASSWORD")]
        with mock.patch.object(shutil, "disk_usage", usage):
            w = world("linux-bios", "db-server01", "42000000-0000-0000-0000-00000000db01"); w.pod_result = "Failed"
            ng = clean(d.play(w, *first, "1", *pick, "db-server01", "", "1", "", "yes", "", secrets=(T.SECRET,)), d); forget()
            w = world("linux-multi", "app-server01", "42000000-0000-0000-0000-00000000ab01")
            ok = clean(d.play(w, "", "", "1", *pick, "app-server01", "", "1", "2", "", "", "yes", "", "R", "2", "2", "yes", "", secrets=(T.SECRET,)), d); forget()
            w = world("windows", "web-server01", "42000000-0000-0000-0000-00000000eb01")
            win = clean(d.play(w, "", "", "1", *pick, "web-server01", "", "1", "", "5", "-05:00", "0", secrets=(T.SECRET,)), d)
        assert T.SECRET not in ng + ok + win; confirm = lang("vm-migrate ＞ 移行 ＞ 確認", "vm-migrate > Migrate > Confirm"); number = lang("yes か番号", "yes or a number")
        for n, t, *title in (("menu", cut(ok, "vm-migrate", lang("番号を入力", "Number"), 1), "メイン画面", "Main menu"), ("input", cut(ok, lang("vm-migrate ＞ 移行 ＞ 入力", "vm-migrate > Migrate > Input"), lang("NIC1（", "Name of NIC1 (")), "移行の入力", "Migration input"),
                             ("confirm", cut(ok, confirm, number), "移行の確認", "Migration confirmation"), ("confirm-windows", cut(win, confirm, number, 1), "移行の確認（Windows。UTC との時差を変更した後）", "Migration confirmation for Windows, after the UTC offset was changed"),
                             ("done", cut(ok, lang("移行を開始", "Migration started"), lang("  ・確認後", "  - After these checks")), "移行の完了", "Completed migration"), ("failed", cut(ng, "[6/9]", lang("Enter で", "Press Enter")), "移行の失敗", "Failed migration"),
                             ("cleanup", cut(ok, lang("vm-migrate ＞ 完了後のクリーンアップ ＞ 確認", "vm-migrate > Clean up (completed) > Confirm"), lang("Enter で", "Press Enter")), "完了後のクリーンアップ", "Cleanup after a completed migration")):
            with open(os.path.join(img, f"screen-{n}.svg"), "w", encoding="utf-8", newline="\n") as f: f.write(svg(t, lang(*title)))
        with open(os.path.join(out, f"screens.{language}.txt"), "w", encoding="utf-8") as f: f.write(re.sub(r"\x1b\[[0-9;]*[mJH]", "", "\n=====\n".join((ng, ok, win))))
        for p, _, fs in os.walk(d.c["stateDir"]):
            if "internal" in p: continue
            for n in fs: q = os.path.join(p, n); save(q, os.path.join(ex, clean(os.path.relpath(q, d.c["stateDir"]), d)), d)
    finally: d.doCleanups()


def main_(out):
    for x in ("en", "ja"): make(out, x)
    print("Created: " + out)


if __name__ == "__main__": main_(sys.argv[1])
