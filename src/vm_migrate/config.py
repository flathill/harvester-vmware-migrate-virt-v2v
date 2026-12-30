"""設定ファイルの読み込みと、対話形式での作成"""
import copy, ipaddress, json, os, re, socket, time
import yaml
import common as C, console, messages, versions
from common import ConfigError, MAC_RE, Stop, pad
from messages import join, N, t


REQUIRED = {"kubeconfig": str, "kubeContext": str, "namespace": str, "storageClass": str, "accessMode": str,
            "ovaDir": str, "workDir": str, "nfsServer": str, "nfsPath": str, "v2vImage": str, "convertTimeoutMinutes": int,
            "bootTimeoutMinutes": int, "windowsStaticIPs": dict, "stateDir": str}
OPTIONAL = {"language": "en", "networks": {}, "stopWaitTimeoutMinutes": 720, "vcenterUrl": "", "vcenterUser": "", "vcenterInsecure": False}
REMOVED = ("stopSource", "stopTimeoutMinutes", "requiredNodeLabel")          # 旧バージョンの設定項目。指定しても無視する
LAST = "last-choices.json"
NAD = "network-attachment-definitions.k8s.cni.cncf.io"
SYSTEM_NS = re.compile(r"(kube|cattle|harvester|longhorn|fleet|local|p|u|user|cluster)-.*|default|local|longhorn-system|harvester-public|forklift.*")


def language(path):
    """設定ファイルの language。設定ファイルがない場合は初期設定で選択した言語、どちらもなければ英語"""
    try:
        with open(path, encoding="utf-8") as f: v = yaml.safe_load(f)["language"]
    except (OSError, yaml.YAMLError, KeyError, TypeError): v = os.environ.get("VMOVA_LANGUAGE")
    return v if v in messages.LANGUAGES else "en"


def load_config(path):
    try:
        with open(path, encoding="utf-8") as f: cfg = yaml.safe_load(f)
    except (OSError, yaml.YAMLError) as e: raise ConfigError(t("Cannot read the settings file: {error}", error=e))
    if not isinstance(cfg, dict): raise ConfigError(t("The format of the settings file is invalid"))
    if cfg.get("stopSource"): raise ConfigError(t("The setting stopSource is not supported. Remove stopSource from the settings file. An administrator shuts down the source VM"))
    for k in REMOVED: cfg.pop(k, None)
    bad = [t("Missing required item: {k}", k=k) for k in REQUIRED if k not in cfg] + [t("Undefined item: {k}", k=k) for k in cfg if k not in REQUIRED and k not in OPTIONAL]
    bad += [t("Invalid type of value: {k}", k=k) for k, kind in REQUIRED.items() if k in cfg and (not isinstance(cfg[k], kind) or isinstance(cfg[k], bool))]
    for k, v in OPTIONAL.items():
        if type(cfg.setdefault(k, copy.copy(v))) is not type(v): bad.append(t("Invalid type of value: {k}", k=k))
    if cfg["language"] not in messages.LANGUAGES: bad.append(t("Set language to one of the following: {languages}", languages=join(messages.LANGUAGES)))
    if bad: raise ConfigError(join(bad))
    left = [k for k, v in cfg.items() if re.search(r"<[^>]+>", str(v))]
    if left: raise ConfigError(t("Placeholders <...> were not replaced: {left}", left=join(left)))
    empty = [k for k, kind in REQUIRED.items() if kind is str and not cfg[k].strip()]
    if empty: raise ConfigError(t("Empty values: {empty}", empty=join(empty)))
    for k, v in cfg["networks"].items():
        if not re.fullmatch(r"[a-z0-9.-]+/[a-z0-9.-]+", str(v)): raise ConfigError(t("For \"{k}\" in networks, use the format namespace/name", k=k))
    if not re.search(r"@sha256:[0-9a-f]{64}$", cfg["v2vImage"]): raise ConfigError(t("Specify v2vImage by digest ({image})", image=versions.IMAGE))
    ips = {}
    for mac, v in cfg["windowsStaticIPs"].items():
        m = str(mac).lower()
        if not MAC_RE.fullmatch(m): raise ConfigError(t("Invalid MAC address in windowsStaticIPs: {mac} (enclose it in quotation marks)", mac=mac))
        try:
            if set(v) - {"ip", "prefix", "gateway", "dns"}: raise ValueError(t("An undefined item was found"))
            ip = str(ipaddress.ip_address(v["ip"])); prefix = int(v["prefix"]); ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
            gw = str(ipaddress.ip_address(v["gateway"])) if v.get("gateway") else ""
            dns = [str(ipaddress.ip_address(x)) for x in v.get("dns") or []]
        except (KeyError, TypeError, ValueError) as e: raise ConfigError(t("{mac} in windowsStaticIPs: {error}", mac=mac, error=e))
        ips[m] = ",".join([ip, gw, str(prefix)] + dns)
    cfg["windowsStaticIPs"] = ips
    for k in ("kubeconfig", "ovaDir", "workDir", "stateDir"): cfg[k] = os.path.expanduser(cfg[k])
    return cfg


BACK = object()          # 0 が入力された（1つ前の画面に戻る）


def ask(label, default=None, check=None, back=False):
    """文字列の入力を1件求める。check は、入力値の検証関数（不正な場合に理由を返す）。back が真なら、0 で BACK を返す"""
    while True:
        v = console.ask(label + (t(" (Enter for {default})", default=default) if default else "")) or default or ""
        if back and v == "0": return BACK
        why = t("Enter a value") if not v else check(v) if check else None
        if not why: return v
        console.say(f"  {why}")


def pick(label, n, default=None, back=False):
    """1〜n の番号の入力を求め、0 始まりのインデックスを返す"""
    v = ask(label, default + 1 if default is not None else None, lambda v: None if str(v).isascii() and str(v).isdigit() and 1 <= int(v) <= n else t("Enter a number from 1 to {n}, or 0", n=n) if back else t("Enter a number from 1 to {n}", n=n), back)
    return v if v is BACK else int(v) - 1


def capital(text): return text[:1].upper() + text[1:]          # 行の先頭に表示するとき


def choose(title, items, default=None, mark=N("default"), label=N("Number"), back=None, index=False):
    """一覧を表示し、番号による選択を求める。items は（値, 説明）のリスト。back：0 の説明（あれば、0 で BACK を返す）。index：値の代わりに位置を返す"""
    if not items: raise ConfigError(t("{title}: there are no items to select", title=title))
    console.say(f"\n{title}", "head"); mark, label = t(mark), t(label); w = max(C.width(v) for v, _ in items) + 3; dw = max(C.width(d) for _, d in items) + 3
    for i, (v, d) in enumerate(items): console.say((f"  {pad(i + 1, 3)}{pad(v, w)}" + (f"{pad(d, dw)}← {mark}" if i == default else d)).rstrip())
    if back: console.say(f"  0  {capital(back)}")
    k = pick(label, len(items), default, bool(back)); return k if k is BACK or index else items[k][0]


# ---- vCenter の接続先 ----
def address(v):
    """入力された vCenter のアドレスを、ホスト名か IP アドレス（:ポート）の形式に正規化する。不正な値の場合は None"""
    v = re.sub(r"^https?://", "", v.strip(), flags=re.I); v = re.sub(r"/(sdk/?)?$", "", v)
    return v if re.fullmatch(r"([A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?|\[[0-9A-Fa-f:]+\])(:\d{1,5})?", v) else None


def address_problem(v): return None if address(v) else t("Enter an IP address or FQDN (example: vcenter.example.com)")
def connected(): return bool(os.environ.get("GOVC_PASSWORD") or "@" in os.environ.get("GOVC_URL", ""))
def login_problem(e): return t("The user name or password is incorrect") if re.search(r"incorrect user name or password|invalid login|InvalidLogin", str(e), re.I) else None


def try_vcenter(cfg, r, url, user, password):
    """接続を1回だけ試行する。成功した場合は接続先を更新する。失敗した場合は接続先を変更せず、（理由, パスワードの再入力が必要か）を返す"""
    keys = ("GOVC_URL", "GOVC_USERNAME", "GOVC_PASSWORD", "GOVC_INSECURE"); old = {k: os.environ.get(k) for k in keys}
    os.environ.update(GOVC_URL=url, GOVC_USERNAME=user, GOVC_PASSWORD=password)
    if cfg["vcenterInsecure"]: os.environ["GOVC_INSECURE"] = "true"
    try: r.read("govc", "object.collect", "-s", "ServiceInstance:ServiceInstance", "content.about.version")
    except BaseException as e:
        bad = login_problem(e); why = bad or r.redact(" ".join(str(e).split())[-160:])
        for k, v in old.items(): os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        if not isinstance(e, Stop): raise
        return why, bool(bad)
    with C.guard(cfg): C.write_json(C.shared(cfg, LAST), {**last_choice(cfg), "vcenterUrl": url, "vcenterUser": user})
    return None


def fill_vcenter(cfg, old):
    """環境変数にない接続先を、設定ファイルまたは前回の値で補う"""
    for k, v in (("GOVC_URL", old["vcenterUrl"]), ("GOVC_USERNAME", old["vcenterUser"]), ("GOVC_INSECURE", "true" if cfg["vcenterInsecure"] else "")):
        if v and not os.environ.get(k): os.environ[k] = v


def use_vcenter(cfg):
    """非対話モードで使用する接続先。環境変数または設定ファイルの値を使用し、パスワードがなければ1回だけ入力を求める"""
    fill_vcenter(cfg, cfg)
    for k in ("GOVC_URL",) if "@" in os.environ.get("GOVC_URL", "") else ("GOVC_URL", "GOVC_USERNAME"):
        if not os.environ.get(k): raise ConfigError(t("The vCenter address or user name is missing. Set vcenterUrl and vcenterUser in the settings file"))
    if connected(): return
    if not C.interactive(): raise ConfigError(t("The environment variable GOVC_PASSWORD is not set"))
    v = console.ask(t("vCenter password (not shown as you type)"), True)
    if not v: raise ConfigError(t("The vCenter password is empty"))
    os.environ["GOVC_PASSWORD"] = v


def items_of(r, *a): return json.loads(r.read("kubectl", "get", *a, "-o", "json") or "{}").get("items", [])


def storage_classes(r):
    """選択可能な移行先の StorageClass を（名前, プロビジョナー, 既定か）で返す。イメージ専用の StorageClass は除外する"""
    out = []
    for x in items_of(r, "storageclass"):
        m = x["metadata"]; a = m.get("annotations") or {}
        if (x.get("parameters") or {}).get("backingImage") or a.get("harvesterhci.io/imageId") or m["name"] in ("longhorn-static", "vmstate-persistence"): continue
        out.append((m["name"], x.get("provisioner", ""), a.get("storageclass.kubernetes.io/is-default-class") == "true"))
    return sorted(out)


def networks(r, ns):
    """選択可能な移行先のネットワークを（名前空間/名前, VLAN ID か None）で返す。移行先の名前空間のネットワークを先頭に並べる"""
    out = []
    for x in items_of(r, NAD, "-A"):
        m = x["metadata"]; v = (m.get("labels") or {}).get("network.harvesterhci.io/vlan-id"); out.append((f"{m['namespace']}/{m['name']}", int(v) if str(v or "").isdigit() else None))
    return sorted(out, key=lambda x: (not x[0].startswith(ns + "/"), x[0]))


def node_label(nad):
    """そのネットワークを使用できるノードに付くラベル。ネットワークの定義に書かれたクラスターネットワークから決まる。書かれていなければ None"""
    cn = ((nad or {}).get("metadata", {}).get("labels") or {}).get("network.harvesterhci.io/clusternetwork")
    return f"network.harvesterhci.io/{cn}" if cn else None


def vlan(v): return t("VLAN unknown") if v is None else t("untagged") if v == 0 else t("all VLANs (4095)") if v == 4095 else f"VLAN {v}"
def nad_vlan(v): return t("no VLAN ID set") if v is None else vlan(v)


def last_choice(cfg):
    """前回の選択を読む。初期値としてだけ使用し、入力は省略しない。StorageClass の選択履歴がなければ None"""
    d = C.read_json(C.shared(cfg, LAST)); d = d if isinstance(d, dict) else {}; g = lambda k, t, v: d[k] if isinstance(d.get(k), t) else v
    return {"storageClass": g("storageClass", str, None), "networks": g("networks", dict, {}), "nicNames": g("nicNames", list, []), "vcenterUrl": g("vcenterUrl", str, cfg["vcenterUrl"]), "vcenterUser": g("vcenterUser", str, cfg["vcenterUser"])}


def net_key(name, v): return f"{name} | {vlan(v)}"          # 名前と VLAN ID の両方が同じときだけ、同じポートグループとみなす


def remember(cfg, src_vlan):
    """yes と入力された内容を、次回の初期値として保存する。ほかのポートグループと NIC の値は変更しない"""
    with C.guard(cfg):
        d = last_choice(cfg); d["storageClass"] = cfg["storageClass"]; d["networks"].update({net_key(n, src_vlan[n]): v for n, v in cfg["networks"].items()})
        d["nicNames"] = cfg["nicNames"] + d["nicNames"][len(cfg["nicNames"]):]; C.write_json(C.shared(cfg, LAST), d)


def server_offset():
    """この移行サーバーの、UTC との差（秒）。夏時間の期間は、その分を含む"""
    return time.localtime().tm_gmtoff


def offset_text(seconds): return f"{'-' if seconds < 0 else '+'}{abs(seconds) // 3600:02d}:{abs(seconds) % 3600 // 60:02d}"
def offset_label(cfg): return offset_text(cfg["utcOffset"]) + (t(" (entered on the confirmation screen)") if cfg["utcOffsetEntered"] else t(" (same as this migration server)"))


def parse_offset(text):
    """「+09:00」の形式の時差を秒に変換する。不正な場合は None"""
    m = re.fullmatch(r"([+-])(\d\d):([0-5]\d)", text); v = (int(m[2]) * 3600 + int(m[3]) * 60) * (-1 if m[1] == "-" else 1) if m else None
    return v if m and -12 * 3600 <= v <= 14 * 3600 else None


def nic_problem(name, used):
    """移行先の NIC の名前が不正な理由"""
    if name == "0" or not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", name): return t("Use up to 63 lowercase letters, digits, and hyphens. Start and end with a letter or digit. The name 0 cannot be used")
    return t("This name is already used by another NIC of the same VM") if name in used else None


def save_config(path, cfg):
    old = os.umask(0o077)
    try: C.write_text(path, t("# Settings file created by setup. It does not contain a password\n# For the meaning of each item, see the sample settings file\n") + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    finally: os.umask(old)


def setup(path, runner_class):
    """環境を調査し、判断が必要な項目だけの入力を求めて、設定ファイルを作成する。環境は変更しない"""
    console.begin(); chosen = os.environ.get("VMOVA_LANGUAGE") or list(messages.LANGUAGES)[choose("Language", [(v, "") for v in messages.LANGUAGES.values()], 0, index=True)]
    messages.use(chosen if chosen in messages.LANGUAGES else "en"); console.say(t("Creating the settings file (first time only)"))
    kc = next((p for p in (os.environ.get("KUBECONFIG", ""), os.path.expanduser("~/.kube/config")) if p and os.path.isfile(p)), None) or os.path.expanduser(ask(t("Path of the kubeconfig file")))
    try:
        with open(kc, encoding="utf-8") as f: k = yaml.safe_load(f)
        ctx = [(c["name"], "") for c in k["contexts"]]; cur = k.get("current-context")
    except (OSError, yaml.YAMLError, KeyError, TypeError): raise ConfigError(t("Cannot read the kubeconfig: {path}", path=kc))
    context = ctx[0][0] if len(ctx) == 1 else choose(t("Destination cluster"), ctx, next((i for i, c in enumerate(ctx) if c[0] == cur), None))
    r = runner_class({"kubeconfig": kc, "kubeContext": context}, False)
    nodes = items_of(r, "nodes"); ip = next((a["address"] for n in nodes for a in (n.get("status") or {}).get("addresses", []) if a["type"] == "InternalIP"), None)
    if not ip: raise ConfigError(t("Cannot find the IP address of a cluster node"))
    ova = os.environ.get("VMOVA_DIR") or ("/srv/migration" if os.path.isdir("/srv/migration") else os.path.expanduser(ask(t("Folder for OVA files (shared over NFS)"))).rstrip("/"))
    with socket.socket(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_DGRAM) as so: so.connect((ip, 2049)); me = so.getsockname()[0]      # パケットは送信しない。ノードへの経路で使用するローカルアドレスの取得だけに使用する
    ns = choose(t("Destination namespace"), [(n["metadata"]["name"], "") for n in items_of(r, "namespaces") if not SYSTEM_NS.fullmatch(n["metadata"]["name"])])
    scs = storage_classes(r); sc = choose(t("Destination StorageClass (initial value; you can change it for each migration)"), [x[:2] for x in scs], next((i for i, x in enumerate(scs) if x[2]), None), t("cluster default"))
    url = os.environ.get("GOVC_URL") or address(ask(t("vCenter IP address or FQDN"), check=address_problem)); user = os.environ.get("GOVC_USERNAME") or ask(t("vCenter user name"))
    if "@" in url: raise ConfigError(t("Do not include the user name or password in the vCenter address"))
    ins = choose(t("vCenter certificate"), [(t("Verify the certificate"), t("vCenter uses a valid certificate issued by a certificate authority")), (t("Do not verify the certificate"), t("vCenter uses a self-signed certificate"))], index=True) == 1
    os.makedirs(os.path.join(ova, "work"), exist_ok=True)
    cfg = {"language": messages.LANGUAGE, "kubeconfig": kc, "kubeContext": context, "namespace": ns, "storageClass": sc, "accessMode": "ReadWriteMany", "vcenterUrl": url, "vcenterUser": user, "vcenterInsecure": ins,
           "stopWaitTimeoutMinutes": 720, "ovaDir": ova, "workDir": os.path.join(ova, "work"), "nfsServer": me, "nfsPath": os.environ.get("VMOVA_NFS") or ova,
           "v2vImage": versions.IMAGE, "convertTimeoutMinutes": 240, "bootTimeoutMinutes": 15,
           "windowsStaticIPs": {}, "stateDir": os.path.join(os.environ.get("VMOVA_REPORT") or os.path.dirname(os.path.abspath(path)), "results")}
    os.makedirs(cfg["stateDir"], exist_ok=True); save_config(path, cfg); console.say(t("\nCreated the settings file: {path}", path=path)); console.attach(C.shared(cfg, "setup.log")); console.end()
