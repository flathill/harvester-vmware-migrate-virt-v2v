"""表示する文言。コードには英語の文を書き、日本語訳は ja.json から取得する。訳がない文は、英語のまま表示する"""
import json, os, re

LANGUAGES = {"en": "English", "ja": "Japanese"}
LANGUAGE = "en"
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ja.json"), encoding="utf-8") as f: JA = json.load(f)          # text：画面とログの訳、report：Excel だけで異なる訳


def use(language):
    global LANGUAGE
    LANGUAGE = language


def N(text): return text          # 言語の決定前に評価される定数の目印。使用する箇所で t() に渡す


def _render(part, report=False):
    if isinstance(part, str): return part
    text, args = part; new = text
    if LANGUAGE == "ja": new = report and JA["report"].get(text) or JA["text"].get(text, text)
    return new.format(**{k: v.render(report) if isinstance(v, Text) else v for k, v in args.items()}) if args else new


class Text(str):
    """現在の言語で表示する文。英語の原文と埋め込む値を保持し、記録には言語に依存しない形で保存する"""
    def __new__(cls, parts): x = super().__new__(cls, "".join(map(_render, parts))); x.parts = parts; return x
    def __str__(self): return self
    def __add__(self, other): return Text([*self.parts, *(other.parts if isinstance(other, Text) else [other])])
    def __radd__(self, other): return Text([other, *self.parts])
    def __reduce__(self): return Text, (self.parts,)
    def render(self, report=False): return "".join(_render(p, report) for p in self.parts)

    def map(self, fn):
        """文字列の部分と、埋め込む値に fn を適用する"""
        g = lambda v: v.map(fn) if isinstance(v, Text) else fn(v) if isinstance(v, str) else v
        return Text([fn(p) if isinstance(p, str) else (p[0], {k: g(v) for k, v in p[1].items()}) for p in self.parts])


def t(text, /, **args): return text if isinstance(text, Text) else Text([(text, {k: v if isinstance(v, (str, int, float)) else str(v) for k, v in args.items()})])
def one_line(text): return text.map(one_line) if isinstance(text, Text) else re.sub(r"\s+", " ", text)
def report(text): return text.render(True) if isinstance(text, Text) else text          # Excel に記載する文


def join(items, sep=", "):
    out = []
    for x in items: out += t(sep).parts * bool(out) + (x.parts if isinstance(x, Text) else [str(x)])
    return Text(out)


def pack(x):
    """記録に保存する形にする"""
    if isinstance(x, Text): return {"text": [p if isinstance(p, str) else [p[0], pack(p[1])] for p in x.parts]}
    if isinstance(x, dict): return {k: pack(v) for k, v in x.items()}
    return [pack(v) for v in x] if isinstance(x, (list, tuple)) else x


def _unpack(d): return Text([p if isinstance(p, str) else (p[0], p[1]) for p in d["text"]]) if set(d) == {"text"} and isinstance(d["text"], list) else d
def dumps(x, **options): return json.dumps(pack(x), ensure_ascii=False, **options)
def loads(text): return json.loads(text, object_hook=_unpack)


# 記録に保存する値の表示名
NAMES = {
    "read": N("Read settings"), "shutdown": N("Shutdown"), "export": N("OVF export"), "ova": N("Create OVA"), "pvc": N("Create PVCs"), "convert": N("virt-v2v conversion"), "manifest": N("Generate the manifest"), "start": N("Start the VM"), "verify": N("Verify"),
    "running": N("Running"), "completed": N("Completed"), "failed": N("Failed"), "review": N("Needs review"),
    "migrate": N("Migrate"), "cleanup-completed": N("Clean up (completed)"), "cleanup-failed": N("Clean up (failed)"),
    "succeeded": N("Succeeded"), "no-record": N("No result recorded"), "not-started": N("Not started"), "cancelled": N("Canceled"), "partly-failed": N("Partly failed"), "nothing": N("Nothing to delete"), "aborted": N("Stopped"),
    "ok": N("OK"), "ng": N("Error"), "unknown": N("Not checked"),
    "class-read": N("Read"), "class-export": N("Export"), "class-stop": N("Shutdown request"), "class-denied": N("Not allowed"),
    "match": N("Match"), "mismatch": N("Mismatch"), "missing": N("Missing"), "untraced": N("Unknown"), "normalized": N("Normalized"), "excluded": N("Not checked by this tool")}


def name(value): return t(NAMES[value]) if value in NAMES else value
