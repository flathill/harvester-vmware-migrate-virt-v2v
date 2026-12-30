"""移行結果の Excel と、一覧の Excel を作成する。vm-import-controller と virt-v2v の定義、合成後の定義、クラスターの定義を項目単位で比較し、値の設定元を記載する。いずれにも該当しない項目は「不明」とする"""
import os, re
from decimal import Decimal
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.worksheet.pagebreak import Break
from common import DONE, FAILED, REVIEW, RUNNING, S_POWER
import config, messages
from messages import N, join, name, one_line, report, t
from runner import READ, STOP, SUCCEEDED

HUMAN, FIX, CONST, RULE, SRC, V2V, VIC, UNK = N("Entered by the user"), N("vm-migrate (corrected)"), N("vm-migrate (fixed value)"), N("vm-migrate (naming or numbering rule)"), N("Taken from the source"), "virt-v2v", "vm-import-controller", N("Unknown origin")
AUTO = A_HV, A_KV, A_K8S, A_ANY = N("Added by the cluster (Harvester)"), N("Added by the cluster (KubeVirt)"), N("Added by the cluster (Kubernetes)"), N("Added by the cluster (component not identified)")
LINE = Side(style="thin", color="BFBFBF"); GRID = Border(left=LINE, right=LINE, top=LINE, bottom=LINE); RED = "C00000"
fill = lambda c: PatternFill("solid", fgColor=c)
HEAD = fill("D9D9D9"); INPUT = fill("FFF2CC")
# 行の書式：（背景, 文字の色）
STYLE = {"key": (INPUT, "000000"), "fix": (fill("FCE4D6"), "000000"), "ng": (None, RED), "chg": (fill("DDEBF7"), "000000"), "auto": (fill("F7F7F7"), "8C8C8C"), "": (None, "000000")}
LEVEL = {HUMAN: "key", FIX: "fix", CONST: "", RULE: "", SRC: "", V2V: "auto", VIC: "auto", **dict.fromkeys(AUTO, "auto"), UNK: "ng"}
FONTS = {"ja": "メイリオ"}
def font(): return FONTS.get(messages.LANGUAGE, "Calibri")


BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
T = "spec.template.spec."
SAME, DIFF, LACK, UNTRACED, NORMAL, CHECK, EXCLUDED = "match", "mismatch", "missing", "untraced", "normalized", "review", "excluded"          # 照合の結果

def leaves(x, p=""):
    """定義を、{場所: 値} のフラットな形式に変換する"""
    if isinstance(x, dict) and x: return {k: v for a, b in x.items() for k, v in leaves(b, f"{p}.{a}" if p else str(a)).items()}
    if isinstance(x, list) and x: return {k: v for i, b in enumerate(x) for k, v in leaves(b, f"{p}[{i}]").items()}
    return {p: x}


def size(v):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(Ki|Mi|Gi|Ti|k|M|G|T)?", str(v)); u = {None: 1, "Ki": 2 ** 10, "Mi": 2 ** 20, "Gi": 2 ** 30, "Ti": 2 ** 40, "k": 10 ** 3, "M": 10 ** 6, "G": 10 ** 9, "T": 10 ** 12}
    return Decimal(m[1]) * u[m[2]] if m else None


def same(a, b): return a == b or str(a) == str(b) or (size(a) is not None and size(a) == size(b))
def show(v): return {True: "true", False: "false", None: report(t("(empty)"))}.get(v, v) if isinstance(v, (bool, type(None))) else report(t("(empty setting)")) if v in ({}, []) else report(v)


CPU_BUG = N("Known defect of vm-import-controller (harvester/harvester #12321, open): sockets and cores are converted incorrectly")
MEM_BUG = N("Unit error in vm-import-controller: the decimal unit M is attached to a value in MiB, which reduces the capacity by about 5% (no public issue confirmed)")
CLOCK_GAP = N("Neither vm-import-controller nor virt-v2v outputs the RTC offset: the clock of a Windows guest is wrong")


def fixes(doc):
    """vm-import-controller の値のうち、ツールで修正した項目を（対応する照合項目の定義の場所, 表の1行）で返す。1行は（項目, vm-import-controller の値, 修正した値, 結果, 原因と処置）。値が同じ場合は対象外"""
    w, vic = leaves(doc["written"]), leaves(doc["vic"]); D = T + "domain."; rows = []
    def cpu(x): a, b = x.get(D + "cpu.sockets", 1), x.get(D + "cpu.cores", 1); return t("vCPUs: {threads} (sockets: {a}, cores per socket: {b})", a=a, b=b, threads=int(a) * int(b) * int(x.get(D + 'cpu.threads', 1)))
    if cpu(w) != cpu(vic): rows.append((("domain.cpu", "domain.cpu.sockets"), (t("CPU topology"), cpu(vic), cpu(w), t("Corrected"), t(CPU_BUG) + t(". Overwritten with the vCPU count of virt-v2v, consolidated into 1 socket"))))
    for k, n in (("memory.guest", t("Memory size")), ("resources.limits.memory", t("Memory limit (limits.memory)"))):
        a, b = vic.get(D + k), w.get(D + k)
        if not same(a, b): rows.append((("domain." + k,), (n, t("{a} (about {a2} MiB)", a=a, a2=round(size(a) / 2 ** 20)) if size(a) else show(a), t("{b} ({b2} MiB)", b=b, b2=int(size(b) / 2 ** 20)) if size(b) else show(b), t("Corrected"), t(MEM_BUG) + t(". Overwritten with the value of virt-v2v"))))
    k = D + "clock.utc.offsetSeconds"
    if k in w and k not in vic: rows.append((("domain.clock.utc.offsetSeconds",), (t("RTC offset"), t("Not set"), t("{offset} ({k} seconds)", offset=config.offset_text(w[k]), k=w[k]), t("Added"), t(CLOCK_GAP) + t(". Added clock.utc.offsetSeconds"))))
    return rows


# クラスターが付与した項目と、付与したコンポーネント：（場所と値, コンポーネント, 根拠）。Harvester v1.8.0・KubeVirt v1.7.0 のコードと、クラスターの更新記録（managedFields）で確認
ADDED = [(re.compile(a), b, c) for a, b, c in [
    (r"(annotations\.|finalizers.*=)(\S*\.)?(harvesterhci\.io|wrangler\.cattle\.io)/", A_HV, N("Management data of Harvester")), (r"(annotations\.|finalizers.*=)(\S*\.)?kubevirt\.io/", A_KV, N("Management data of KubeVirt")), (r"(annotations\.|finalizers.*=)(\S*\.)?kubernetes\.io/", A_K8S, N("Management data of Kubernetes")),
    (r"^(spec\.template\.)?metadata\.(creationTimestamp|uid|resourceVersion|generation)=", A_K8S, N("Management data common to all resources")), (r"^spec\.volumeName=", A_K8S, N("Name of the assigned volume")),
    (r"^spec\.template\.spec\.affinity\.", A_HV, N("Condition for nodes that can use the connected networks")), (r"^spec\.template\.spec\.domain\.resources\.requests\.", A_HV, N("CPU and memory requests (calculated from the limits and the overcommit ratio)")), (r"^spec\.template\.spec\.domain\.cpu\.maxSockets=", A_HV, N("Upper limit for CPU hot-plug")), (r"^spec\.template\.spec\.terminationGracePeriodSeconds=", A_HV, N("Default wait time at shutdown")),
    (r"^spec\.template\.spec\.domain\.firmware\.(uuid|serial)=", A_KV, N("SMBIOS identifier. Generated when not specified")), (r"^spec\.template\.spec\.(architecture|domain\.machine\.type)=", A_KV, N("Default when not specified"))]]


def added_by(k, v): return next(((b, t(c)) for a, b, c in ADDED if a.search(f"{k}={v}")), (A_ANY, t("Added by the cluster after creation")))


def vm_origin(doc):
    """VM の定義の全項目を（パス, 値, 設定元, 根拠, 照合結果）で返す"""
    w, live, vic, v2v = (leaves(doc[k]) for k in ("written", "live", "vic", "v2v")); nets = doc["input"]["networks"]; rows = []
    def v2v_or_fix(k, v, why): return (V2V, why) if same(vic.get(k), v) else (FIX, t("{why}, overwritten. Value of vm-import-controller: {k} (defect)", why=why, k=show(vic.get(k))))
    for k, v in w.items():
        who, why = UNK, t("Does not match the output of any component. Investigation required")
        if k in ("apiVersion", "kind"): who, why = CONST, t("Resource type of the VM (defined by KubeVirt)")
        elif k == "metadata.namespace": who, why = HUMAN, t("Destination namespace")
        elif k == "metadata.name": who, why = HUMAN, t("Name of the VM to migrate (normalized to RFC 1123)")
        elif k == "metadata.annotations.harvesterhci.io/volumeClaimTemplates": who, why = RULE, t("PVC template (same values as the PVC definitions). Same format as a VM created in the Harvester UI. Used for storage migration")
        elif re.fullmatch(re.escape(T) + r"networks\[\d+\]\.multus\.networkName", k): who, why = (HUMAN, t("Network mapping: ") + join(a for a, b in nets.items() if b == v)) if v in nets.values() and same(vic.get(k), v) else (who, why)
        elif re.fullmatch(re.escape(T) + r"(domain\.devices\.interfaces|networks)\[\d+\]\.name", k): who, why = (HUMAN, t("NIC name. Value of vm-import-controller: {k}", k=show(vic.get(k)))) if v == dict(enumerate(doc["input"]["nicNames"])).get(int(re.findall(r"\[(\d+)\]", k)[0])) else (who, why)
        elif re.fullmatch(re.escape(T) + r"domain\.devices\.interfaces\[\d+\]\.model", k): who, why = (CONST, t("virtio. Matches the driver that virt-v2v installs. Same as the default of vm-import-controller")) if same(vic.get(k), v) else (who, why)
        elif k == T + "domain.cpu.sockets": who, why = (CONST if same(vic.get(k), v) else FIX, t("Fixed at 1, because Harvester v1.8.2 cannot create a VM with 2 or more sockets") + ("" if same(vic.get(k), v) else t(". Value of vm-import-controller: {k}", k=show(vic.get(k))))) if v == 1 else (who, why)
        elif k == T + "domain.cpu.cores": who, why = v2v_or_fix(k, v, t("Sockets x cores of virt-v2v")) if v == v2v.get(T + "domain.cpu.sockets", 1) * v2v.get(k, 1) else (who, why)
        elif k in (T + "domain.memory.guest", T + "domain.resources.limits.memory"): who, why = v2v_or_fix(k, v, t("Value of resources.requests.memory of virt-v2v")) if same(v2v.get(T + "domain.resources.requests.memory"), v) else (who, why)
        elif re.fullmatch(re.escape(T) + r"domain\.devices\.disks\[\d+\]\.bootOrder", k): who, why = RULE, t("Numbered from 1 in the order of the disks (same rule as vm-import-controller)")
        elif re.fullmatch(re.escape(T) + r"volumes\[\d+\]\.persistentVolumeClaim\.claimName", k): who, why = RULE, t("<VM name>-disk<number> (same as the name of the destination PVC)")
        elif re.match(re.escape(T) + r"(domain\.devices\.(disks|useVirtio)|volumes)", k): who, why = (V2V, t("Value of the same item of virt-v2v")) if same(v2v.get(k), v) else (who, why)
        elif k == T + "domain.clock.utc.offsetSeconds": who, why = (HUMAN, t("RTC offset. UTC offset entered on the confirmation screen")) if doc["input"]["utcOffsetEntered"] else (FIX, t("RTC offset added. UTC offset of the migration server"))
        elif k in vic and same(vic[k], v): who, why = VIC, t("Value of the same item of vm-import-controller")
        if k in live: res = SAME if same(live[k], v) else DIFF
        else: res = SAME if v == {} and any(x.startswith(k + ".") for x in live) else LACK
        rows.append((k, live.get(k, v), who, why, res if who != UNK else UNTRACED))
    return rows + [(k, v, *added_by(k, v), t("-")) for k, v in live.items() if k not in w and not k.startswith(("status", "metadata.managedFields"))]


def pvc_origin(doc):
    rows = []
    for i, (w, live) in enumerate(zip(doc["writtenPvcs"], doc["livePvcs"])):
        a, b = leaves(w), leaves(live or {})
        for k, v in a.items():
            who, why = {"metadata.namespace": (HUMAN, t("Destination namespace")), "spec.storageClassName": (HUMAN, "StorageClass"), "metadata.name": (RULE, t("<VM name>-disk<number> (numbered from 0). Checked before creation that no PVC has the same name")), "spec.volumeMode": (CONST, t("Block, because virt-v2v writes directly in RAW format")),
                        "spec.accessModes[0]": (CONST, t("accessMode in the settings file (default ReadWriteMany, required for live migration)")), "spec.resources.requests.storage": (SRC, t("Same as the capacity of the source disk"))}.get(k, (CONST, t("Resource type of the PVC (defined by Kubernetes)")) if k in ("apiVersion", "kind") else (UNK, t("Investigation required")))
            rows.append((t("PVC{i}: {k}", i=i, k=k), b.get(k, v), who, why, UNTRACED if who == UNK else LACK if k not in b else SAME if same(b[k], v) else DIFF))
        rows += [(t("PVC{i}: {k}", i=i, k=k), v, *added_by(k, v), t("-")) for k, v in b.items() if k not in a and not k.startswith(("status", "metadata.managedFields"))]
    return rows


NET = r"networks\[(\d+)\]\.multus\.networkName"          # 照合項目のうち、NIC の接続先の定義の場所


def human_rows(doc):
    """手動入力値を（項目, 入力値, 適用値, 照合結果, 反映箇所）で返す"""
    s, dst, i = doc["source"], doc["target"], doc["input"]; live = doc["live"]; dv = live["spec"]["template"]["spec"]; vm = live["metadata"]["name"]
    eq = lambda a, b: SAME if a == b else DIFF; sc = join(sorted({str((p or {}).get("spec", {}).get("storageClassName")) for p in doc["livePvcs"]}))
    rows = [(t("Name of the VM to migrate"), s["raw"], vm, SAME if vm == s["raw"] else NORMAL if vm == dst["name"] else DIFF, "metadata.name"), (t("Destination namespace"), dst["namespace"], live["metadata"]["namespace"], eq(dst["namespace"], live["metadata"]["namespace"]), t("metadata.namespace (VM and PVCs)")), ("StorageClass", i["storageClass"], sc, eq(i["storageClass"], sc), t("spec.storageClassName of the PVCs"))]
    used = {}
    for _, where, _, b, *_ in doc["compare"]:
        m = re.fullmatch(NET, where)
        if m: used.setdefault(b, []).append(int(m[1]))
    for a, b in i["networks"].items():
        n = used.get(a, []); got = [((dv.get("networks") or [])[k].get("multus") or {}).get("networkName") if k < len(dv.get("networks") or []) else None for k in n]
        rows.append((t("Network mapping: {a}", a=a), b, join(sorted({str(x) for x in got})) if n else t("-"), EXCLUDED if not n else SAME if all(x == b for x in got) else DIFF, t("multus.networkName of {n}", n=join(f"NIC{k}" for k in n)) if n else t("This VM has no such NIC")))
    for k, v in enumerate(i["nicNames"]): got = (dv["domain"]["devices"].get("interfaces") or [])[k].get("name"); rows.append((t("Name of NIC{k}", k=k), v, got, eq(v, got), t("interfaces[{k}].name and the name in networks", k=k)))
    macs = {str(x.get("macAddress", "")).lower() for x in dv["domain"]["devices"].get("interfaces") or []}
    for m, v in i.get("staticIPs", {}).items():
        if m.lower() not in macs: continue
        got = re.search(re.escape(m) + r" (?:->|→) ([\d.]+)", " ".join(doc["made"]), re.I); hit = bool(got) and got[1] == str(v).split(",")[0]
        rows.append((t("Static IP address of Windows: {m}", m=m), v, got[1] if got else t("Not obtained"), SAME if hit else CHECK, t("In the guest OS (the --mac option of virt-v2v)") + ("" if hit else t(". The value shown was obtained from the cluster. Check it again in the guest OS"))))
    x = ((dv["domain"].get("clock") or {}).get("utc") or {}).get("offsetSeconds")
    if doc["input"]["utcOffsetEntered"]: v = doc["input"]["utcOffset"]; rows.append((t("RTC offset"), config.offset_text(v), config.offset_text(x) if x is not None else t("Not set"), eq(v, x), "clock.utc.offsetSeconds"))
    return rows


class Sheet:
    def __init__(self, wb, name, widths, title, note):
        self.ws = wb.create_sheet(report(name)); self.n = 1; self.cols = len(widths)
        for i, w in enumerate(widths, 1): self.ws.column_dimensions[get_column_letter(i)].width = w
        self.widths = widths; self.text(title, size=14, bold=True); [self.text(x) for x in note]; self.n += 1
        p = self.ws.page_setup; p.orientation, p.paperSize, p.fitToWidth, p.fitToHeight = "landscape", 9, 1, 0; self.ws.sheet_properties.pageSetUpPr.fitToPage = True
        self.ws.oddFooter.center.text = "&P / &N"; self.ws.sheet_view.showGridLines = False; self.ws.page_margins.left = self.ws.page_margins.right = 0.4

    def cell(self, r, c, v, size=10, bold=False, color="000000", fill=None, grid=False):
        v = show(v)
        if not isinstance(v, (int, float)): v = BAD.sub("", str(v))[:32000]
        x = self.ws.cell(r, c); x.value = v
        if isinstance(v, str): x.data_type = "s"          # 「=」で始まる値を式にしない
        x.font = Font(name=font(), size=size, bold=bold, color=color); x.alignment = Alignment(vertical="top", wrap_text=True, horizontal="left")
        if fill: x.fill = fill
        if grid: x.border = GRID
        return x

    def height(self, r, vals, widths, base=18):
        def one(ln, w): n = max(1, -(-sum(2 if ord(ch) > 255 else 1 for ch in ln) // max(1, int(w * 0.92)))); return n + (n > 1 and ln.startswith("…"))          # 「…」の後で改行されるため、1行追加する
        def lines(v, w): return sum(one(ln, w) for ln in str(show(v)).split("\n"))
        self.ws.row_dimensions[r].height = min(400, base * max(lines(v, w) for v, w in zip(vals, widths)))

    def text(self, v, size=10, bold=False, color="000000"):
        self.ws.merge_cells(start_row=self.n, start_column=1, end_row=self.n, end_column=self.cols); self.cell(self.n, 1, v, size, bold, color); self.height(self.n, [v], [sum(self.widths) * 10 / size], 18 * size / 10); self.n += 1

    def table(self, head, rows, title=None, level=None, freeze=False, group=False):
        """level：行ごとの書式（STYLE のキー）のリスト。1つの値なら、すべての行に適用する"""
        if title: self.n += 1; self.text(title, 11, True)
        for i, h in enumerate(head, 1): self.cell(self.n, i, h, bold=True, fill=HEAD, grid=True)
        self.height(self.n, head, self.widths); first = self.n
        if freeze: self.ws.freeze_panes = f"A{self.n + 1}"; self.ws.print_title_rows = f"{self.n}:{self.n}"
        self.n += 1
        for r, lv in zip(rows, level if isinstance(level, list) else [level or ""] * len(rows)):
            f, color = STYLE[lv]
            for i, v in enumerate(r, 1): self.cell(self.n, i, v, color=color, bold=lv == "ng" or lv in ("key", "fix", "chg") and i <= 3, fill=f, grid=True)
            if group and lv == "auto": self.ws.row_dimensions[self.n].outlineLevel = 1
            self.height(self.n, r, self.widths); self.n += 1
        if freeze and rows: self.ws.auto_filter.ref = f"A{first}:{get_column_letter(len(head))}{self.n - 1}"
        return first + 1


    def wide(self, first, end):
        """「内容」の列を、右端まで拡張する"""
        for r in range(first, end):
            v = self.ws.cell(r, 2).value
            for c in range(3, self.cols + 1): self.ws.cell(r, c).value = None
            self.ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=self.cols); self.height(r, [self.ws.cell(r, 1).value, v or ""], [self.widths[0], sum(self.widths[1:])])

    def legend(self, items):
        """色の凡例を1行で表示する"""
        for i, (lv, v) in enumerate(items, 1): f, c = STYLE[lv]; self.cell(self.n, i, v, 9, lv in ("key", "fix", "chg", "ng"), c, f, True)
        self.height(self.n, [v for _, v in items], self.widths); self.n += 1


AUDIT_H = [N("Start"), N("End"), N("Count"), N("Type"), N("Command"), N("Result")]; AUDIT_W = [21, 21, 8, 44, 96, 12]
def audit_row(a): return [a["start"], a["end"], a["n"], t(a["kind"]), a["command"], name(a["result"])]
def audit_level(a): return "ng" if a["result"] != SUCCEEDED else "" if a["class"] == READ else "chg"


def summary(rows):
    n = {}
    for a in rows: k = name("class-" + a["class"]); n[k] = n.get(k, 0) + a["n"]
    return t("Number of operations by type: ") + (join(t("{k} {v}", k=k, v=v) for k, v in n.items()) or t("none")) + t("  /  Blue: other than read (export, shutdown request)")


STATE = {FAILED: "ng", REVIEW: "key", "partly-failed": "ng", "not-started": "key"}


def overview(vms, runs, hist, audit, path):
    """全体の一覧。vms：VM ごとに最新の移行、runs：すべての移行、hist：操作の履歴、audit：（VM, 管理番号, vCenter への操作）"""
    wb = Workbook(); wb.remove(wb.active); count = lambda rows: t("Total: ") + (join(t("{name} {n}", name=name(k), n=n) for k in (DONE, REVIEW, FAILED, RUNNING) for n in [sum(r["state"] == k for r in rows)] if n) or t("0"))
    cols = [(t("ID"), 11, "id"), (t("VM name"), 22, "vm"), (t("State"), 10, "state"), (t("Stage"), 24, "stage"), (t("Folder"), 14, "folder"), (t("Report"), 14, "book"), (t("Run log"), 14, "log"), (t("Next step"), 34, "next"), (t("Reason"), 44, "reason"), (t("Source path"), 40, "path"), ("vCenter", 26, "vcenter"), (t("Destination"), 30, "target"),
            ("StorageClass", 22, "sc"), (t("Network mapping"), 44, "nets"), (t("Started"), 25, "started"), (t("Ended"), 25, "ended"), (t("Cleaned up"), 25, "cleaned"), (t("Remaining files (GiB)"), 14, "size")]
    for sheet, rows, note in ((t("List"), vms, t("The latest migration of each VM. Only VMs whose migration was started are included")), (t("All migrations"), runs, t("One row for each migration, including failed migrations"))):
        x = Sheet(wb, sheet, [w for _, w, _ in cols], t("Migration status") if rows is vms else t("All migrations"), [note + t("  /  \"Open\" shows the folder, the Excel report, or the run log"), count(rows)])
        vals = [[t("Open") if k in ("folder", "book", "log") and r[k] else t("-") if k in ("folder", "book", "log") else round(r[k] / 2 ** 30, 1) if k == "size" else name(r[k]) if k == "state" else r[k] for _, _, k in cols] for r in rows]; first = x.table([h for h, _, _ in cols], vals, level=[STATE.get(r["state"], "") for r in rows], freeze=True)
        for i, r in enumerate(rows):
            for c, (_, _, k) in enumerate(cols, 1):
                # Excel は、%E3 のように符号化した日本語の名前を参照できないため、日本語のまま記載する
                if k in ("folder", "book", "log") and r[k]: y = x.ws.cell(first + i, c); y.hyperlink = Hyperlink(ref=y.coordinate, target=r[k].replace(" ", "%20"), tooltip=r[k]); y.font = Font(name=font(), size=10, color="0563C1", underline="single")
    x = Sheet(wb, t("History"), [21, 11, 24, 20, 12, 120], t("History of operations (migration and cleanup)"), [t("Includes operations that could not start and operations that were canceled")]); x.table([t("Date and time"), t("ID"), t("VM name"), t("Operation"), t("Result"), t("Details")], [[a, b, c, name(d), name(e), one_line(report(f))] for a, b, c, d, e, f in hist], level=[STATE.get(r[4], "") for r in hist], freeze=True)
    x = Sheet(wb, t("vCenter operations"), [28, 11] + AUDIT_W, t("vCenter operations (all VMs)"), [summary([a for _, _, a in audit])]); x.table([t("VM name"), t("ID"), *(t(h) for h in AUDIT_H)], [[n, i, *audit_row(a)] for n, i, a in audit], level=[audit_level(a) for _, _, a in audit], freeze=True)
    wb.save(path)


# 処理の実行主体：（工程の番号, 処理, 実行主体, 移行ツールの役割）
ACTORS = [(1, N("Read the settings of the source"), "vCenter", N("Requests the read operation with govc")), (1, N("Generate the VM definition"), N("Code of vm-import-controller"), N("Asks Harvester to create a temporary pod, and calls the code in it")), (2, N("Shut down the source VM"), N("vCenter administrator"), N("Reads the power state (waits until the VM is powered off)")), (3, N("Export the disks"), N("vCenter and ESXi"), N("Requests the export with govc, and saves the files on the migration server")),
          (4, N("Create the OVA"), "tar", N("Combines the exported files into one archive")), (5, N("Create the virtual disks (PVCs)"), N("Harvester and the CSI driver of the storage"), N("Specifies the capacity, StorageClass, and names, and requests the creation through the Harvester API")), (6, N("Convert and write the disks"), "virt-v2v", N("Asks Harvester to create the conversion pod, and specifies the destination PVCs")),
          (7, N("Correct and check the VM definition"), N("vm-migrate"), N("Sets the corrected items, and compares them with the settings of the source")), (8, N("Create and start the virtual machine"), "Harvester", N("Passes the VM definition to the Harvester API, and requests the creation")), (9, N("Compare the settings"), N("vm-migrate"), N("Gets the settings after creation from Harvester, and compares them with the source"))]


def build(doc, path):
    if os.path.exists(path): raise FileExistsError(path)
    s, dst = doc["source"], doc["target"]; vm, pvc = vm_origin(doc), pvc_origin(doc); allrows = vm + pvc; hum = human_rows(doc); fx = fixes(doc); fixed = {p for ps, _ in fx for p in ps}; fx = [r for _, r in fx]; NG = (DIFF, LACK, UNTRACED)
    odd = [r for r in allrows if r[4] in NG] + [r for r in hum if r[3] == DIFF]; cmp_ = doc["compare"]; ng = [r for r in cmp_ if not r[5]]; auto = [r for r in cmp_ if r[0] == "auto"]; own = [r for r in cmp_ if r not in auto]; n = {k: sum(r[2] == k for r in allrows) for k in LEVEL}
    warn = doc["warn"]; ok = not (doc["review"] or ng or odd); changed = [r for r in cmp_ if r[1] == "domain.cpu.sockets" and r[5] and r[3] != r[4]]          # vCPU の合計は同じで、内訳だけが異なる場合
    wb = Workbook(); wb.remove(wb.active)
    LEG = [("key", t("Yellow: entered by the user (check)")), ("fix", t("Orange: corrected by the tool (check)")), ("chg", t("Blue: configuration changed (check)")), ("auto", t("Gray: set automatically (reference)")), ("ng", t("Red: action required  /  White: normal"))]

    x = Sheet(wb, t("Summary"), [34, 42, 42, 24, 52], t("Migration report  {raw}", raw=s['raw']), [t("ID: {id}  /  Created: {created}  /  Tool: {tool}  /  Handle with care (may contain IP addresses and host names)", id=doc['id'], created=doc['created'], tool=doc['tool'])])
    x.legend(LEG); x.n += 1
    x.text(t("Result: {title}", title=doc['title']) + ("" if not odd else t(" (mismatches in the manifest: {count})", count=len(odd))), 12, True, "000000" if ok else RED)
    x.text(t("Parameter comparison: {own} of {count} items match{changed}  /  Added by the cluster: {count2} items{auto}  /  Action required: {odd}  /  Corrected by the tool: {count3}  /  Warnings before the migration: {count4}", count=len(own), own=sum(bool(r[5]) for r in own), changed=t(" (configuration changed: {count})", count=len(changed)) if changed else "", count2=len(auto), auto=t(" (abnormal: {n_bad})", n_bad=n_bad) if (n_bad := sum(not r[5] for r in auto)) else "", odd=len(doc['review']) + len(odd), count3=len(fx), count4=len(warn)))
    x.text(t("Not compared: data on the disks, settings in the guest OS, and operation of applications (check them with the \"Acceptance check\" sheet)"))
    if doc["review"] or odd: x.table([t("Item that requires action"), t("Value"), t("Origin or applied value"), t("Result"), t("Remarks")], [[r, "", "", t("Action required"), ""] for r in doc["review"]] + [[r[0], r[1], t(r[2]) if r[4] in NG else r[2], name(r[4] if r[4] in NG else r[3]), r[3] if r[4] in NG else r[4]] for r in odd], t("Action required"), level="ng")
    x.table([t("Input item"), t("Entered value"), t("Applied value (cluster)"), t("Comparison"), t("Where it is applied")], [[*r[:3], name(r[3]), r[4]] for r in hum], t("1. Values entered by the user"), level=[{DIFF: "ng", EXCLUDED: "auto"}.get(r[3], "key") for r in hum])
    x.table([t("Corrected item"), t("Output of vm-import-controller"), t("Applied value after correction"), t("Action"), t("Cause and action")], fx or [[t("No items"), "", "", "", ""]], t("2. Values corrected by the tool (defects and unsupported items of vm-import-controller)"), level="fix" if fx else "")
    x.ws.row_breaks.append(Break(id=x.n))
    x.table([t("Item"), t("Source"), t("Destination"), t("Result"), t("Remarks")], [[t("VM name"), s["raw"], f"{dst['namespace']}/{dst['name']}", t("-"), ""], [t("Guest OS"), s["guest"], dst["os"], t("-"), t("The destination value was obtained from the guest agent")], ["vCenter", doc["vcenter"], t("-"), t("-"), ""], [t("Inventory path"), s["path"], t("-"), t("-"), t("The vCenter folder is not migrated")], [t("Power state"), t("Off"), t("On"), t("-"), t("For the operations on the source, see the \"vCenter operations\" sheet")]], t("3. Source and destination"))
    pair = lambda v: [x.strip() for x in (re.split("：|: ", report(v), maxsplit=1) + [""])[:2]]
    a = x.n + 2; x.table([t("Kind"), t("Content"), "", "", ""], [[*pair(r), "", "", ""] for r in doc["made"]], t("4. Deliverables")); x.wide(a, x.n)
    a = x.n + 2; x.table([t("Kind"), t("Content"), "", "", ""], [[*pair(r), "", "", ""] for r in doc["left"]] or [[t("No items"), "", "", "", ""]], t("5. Remaining resources (can be deleted after the acceptance check)")); x.wide(a, x.n)
    who = [
        [HUMAN, t("VM name, namespace, StorageClass, network mapping, NIC names"), t("-"), n[HUMAN], t("Check required")], [FIX, t("Corrected items among CPU topology, memory, and RTC offset"), doc["tool"], n[FIX], t("Check required")], [CONST, t("Resource types, NIC model (virtio), accessModes and volumeMode of the PVCs"), doc["tool"], n[CONST], t("-")], [RULE, t("PVC names, PVC template (volumeClaimTemplates), boot order"), doc["tool"], n[RULE], t("-")], [SRC, t("Capacity of the PVCs"), doc["tool"], n[SRC], t("-")],
        [V2V, t("Disk configuration, bus type, CPU and memory (except corrected items)"), f"{doc['parts'][1][1]}\n{doc['parts'][2][1]}", n[V2V], t("Reference")], [VIC, t("MAC addresses, NICs, firmware, Secure Boot, CPU limit, runStrategy, and others"), doc["parts"][0][1], n[VIC], t("Reference")], [A_HV, t("Node affinity, CPU and memory requests, management data"), t("-"), n[A_HV], t("Reference")], [A_KV, t("SMBIOS UUID and serial number, machine type, management data"), t("-"), n[A_KV], t("Reference")], [A_K8S, t("Creation time, UID, volume names, management data"), t("-"), n[A_K8S], t("Reference")]] + ([[A_ANY, t("Other items added by the cluster"), t("-"), n[A_ANY], t("Reference")]] if n[A_ANY] else []) + ([[UNK, "", t("-"), n[UNK], t("Action required")]] if n[UNK] else [])
    x.table([t("Origin"), t("Parameters"), t("Version"), t("Items"), t("Check")], [[t(r[0]), *r[1:]] for r in who], t("6. Origins of the parameters (all items in the VM and PVC manifests)"), level=[LEVEL[r[0]] for r in who])

    rows = []
    for r in cmp_:
        group, where, a, b, c, d, e = r; lv = "ng" if not d else "chg" if r in changed else "fix" if where in fixed else "key" if re.fullmatch(NET + r"|devices\.interfaces\[\d+\]\.name", where) else "auto"
        rows.append(([a, b or t("-"), c, {"ng": t("Mismatch"), "chg": t("Configuration changed"), "fix": t("Match (corrected by the tool)"), "key": t("Match (entered by the user)")}.get(lv, t("Added by the cluster") if group == "auto" else t("Match")), e], lv))
    x = Sheet(wb, t("Parameter comparison"), [36, 42, 46, 22, 52], t("Parameter comparison (source: VMware / destination: Harvester)"), [t("Destination values: obtained from the manifests applied in the cluster")]); x.legend(LEG); x.n += 1
    x.table([t("Item"), t("Source"), t("Destination"), t("Comparison"), t("Remarks")], [r for r, _ in rows], level=[lv for _, lv in rows], freeze=True)
    x.table([t("Setting or device that is not migrated"), t("Value at the source")], [[a, b] for a, b in s["drop"]] or [[t("No items"), ""]], t("Settings and devices that are not migrated (detected: disk.EnableUUID, Notes, CD/DVD, floppy, serial, and others)"))

    order = {k: i for i, k in enumerate((UNK, HUMAN, FIX, CONST, RULE, SRC, V2V, VIC, *AUTO))}
    allrows.sort(key=lambda r: (r[4] not in NG, order[r[2]]))
    x = Sheet(wb, t("All manifest items"), [74, 50, 26, 58, 12], t("All manifest items and their origins"), [t("Scope: all items in the manifests of the destination VM and PVCs (except status)  /  \"…\" stands for spec.template.spec."), t("Comparison: generated manifest and values applied in the cluster  /  Rows set automatically can be folded with [-] at the left edge")]); x.legend(LEG); x.n += 1
    x.ws.sheet_properties.outlinePr.summaryBelow = False
    x.table([t("Path"), t("Applied value"), t("Origin"), t("Basis"), t("Comparison")], [[r[0].replace(T, "…"), r[1], t(r[2]), r[3], name(r[4])] for r in allrows], level=["ng" if r[4] in NG else LEVEL[r[2]] for r in allrows], freeze=True, group=True)

    x = Sheet(wb, t("Components"), [36, 32, 38, 66, 12, 26], t("Components that performed each process"), [t("Components that performed each stage, and the role of vm-migrate  /  Details of the commands: \"commands.log\" in the \"details\" folder")]); st = doc["stages"]; stop = any(a["class"] == STOP for a in doc["audit"]); late = lambda s: "ng" if s in (FAILED, REVIEW) else ""
    x.table([t("Stage"), t("Process"), t("Performed by"), t("Role of vm-migrate"), t("Result"), t("Completed at")], [[f"{k}/{len(st)} {name(st[k - 1][0])}", t(a), t("Shutdown script (placed in the allow-stop folder)") if st[k - 1][0] == S_POWER and stop else t(b), t(c), name(st[k - 1][1]), st[k - 1][2]] for k, a, b, c in ACTORS], level=[late(st[k - 1][1]) for k, *_ in ACTORS])

    x = Sheet(wb, t("Processing time"), [36, 16, 26, 16], t("Processing time by stage"), [])
    sec = [r[3] for r in doc["stages"] if isinstance(r[3], (int, float))]
    x.table([t("Stage"), t("State"), t("Completed at"), t("Time (seconds)")], [[name(a), name(b), c, t("-") if d is None else round(d)] for a, b, c, d in st] + [[t("Total (measured stages)"), "", "", round(sum(sec))]], level=[late(r[1]) for r in st] + [""])

    x = Sheet(wb, t("vCenter operations"), AUDIT_W, t("vCenter operations (evidence)"), [t("Scope: all commands that this migration ran against vCenter (credentials are masked)  /  Consecutive runs of the same command are combined into one row with the count"), summary([a for a in doc["audit"]])])
    x.table([t(x) for x in AUDIT_H], [audit_row(a) for a in doc["audit"]], level=[audit_level(a) for a in doc["audit"]], freeze=True)

    x = Sheet(wb, t("Acceptance check"), [62, 50, 14, 16, 14, 40], t("Acceptance checklist"), [t("Fill in the yellow cells  /  Select the result from the list")])
    items = [(t("Action required: {v}", v=v), t("Resolved")) for v in doc["review"]] + [(t("Entered value: {r}", r=r[0]), str(r[1])) for r in hum if r[3] != EXCLUDED] + [(t("Value corrected by the tool: {r}", r=r[0]), str(r[2])) for r in fx]
    items += [(t("Configuration changed: {a}  {b} -> {c}", a=a, b=b, c=c), t("No impact (for example, on licenses counted by socket or core)")) for _, _, a, b, c, *_ in changed]
    items += [(t("Warning before the migration: {v}", v=v), t("No impact")) for v in warn]
    items += [(t("Login to the guest OS"), t("Normal")), (t("Settings in the guest OS (IP addresses, time, services)"), t("Same as the source")), (t("Integrity of the data on the disks"), t("Same as the source")), (t("Operation of the applications"), t("Normal")), (t("License reactivation after the change of the SMBIOS UUID and serial number"), t("Not required, or completed")), (t("The source VM stays powered off (to avoid duplicate IP and MAC addresses)"), t("Off"))]
    first = x.table([t("Item to check"), t("Expected"), t("Result of the check"), t("Checked by"), t("Date"), t("Remarks")], [[a, b, "", "", "", ""] for a, b in items])
    for r in range(first, x.n):
        for c in range(3, 7): x.ws.cell(r, c).fill = INPUT; x.ws.cell(r, c).value = None
        x.ws.cell(r, 5).number_format = "yyyy-mm-dd"
    dv = DataValidation(type="list", formula1=report(t("\"OK,NG,N/A\"")), allow_blank=True); x.ws.add_data_validation(dv); dv.add(f"C{first}:C{x.n - 1}")
    x.ws.conditional_formatting.add(f"C{first}:C{x.n - 1}", CellIsRule(operator="equal", formula=['"NG"'], font=Font(color=RED, bold=True)))
    wb.properties.title = report(t("Migration report {raw}", raw=s['raw'])); wb.properties.creator = doc["tool"]; wb.save(path); return dict(n=n, odd=odd)

