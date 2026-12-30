"""画面。状態の表示、選択、確認だけを行い、処理は flows に委譲する。どの画面でも 0 で1つ前に戻る"""
import copy, datetime, os
import checks, common as C, config, console, envcheck, flows, report, source, stop_option
from common import AFTER, ConfigError, DONE, FAILED, MOVE, REVIEW, RUNNING, Refuse, Stop, UNDO, gib, pad, width
from config import BACK
from console import pause, say
from job import active, describe, latest, runs, vcenter
from messages import join, N, name, t

TOP = N("return to the main menu")
PREV = N("return to the previous item")


def table(head, rows, gap=3):
    """見出しと行を、列を整列して表示する"""
    w = [max(width(r[i]) for r in [head, *rows]) + gap for i in range(len(head))]
    for r in [head, *rows]: say("  " + "".join(pad(v, n) for v, n in zip(r, w)).rstrip())


def choice(prompt, allowed, error):
    """有効な選択肢が入力されるまで、入力を繰り返し求める"""
    while True:
        a = console.ask(prompt).lower()
        if a in allowed: return a
        say(f"  {error}")


# ---- vCenter の接続先 ----
def connect(cfg, runner_class):
    """起動時の処理。接続先とパスワードの入力を求め、1回だけ接続する。接続できなければ、再入力する画面を表示する"""
    if config.connected(): return config.fill_vcenter(cfg, config.last_choice(cfg))
    old = config.last_choice(cfg); url = config.address(config.ask(t("vCenter IP address or FQDN"), config.address(old["vcenterUrl"]), config.address_problem)); user = config.ask(t("vCenter user name"), old["vcenterUser"])
    pw = console.ask(t("vCenter password (not shown as you type)"), True)
    if not pw: say(t("No password was entered, so vCenter is not connected")); return
    why = attempt(cfg, runner_class, url, user, pw)
    if why: edit_vcenter(cfg, runner_class, url, user, None if why[1] else pw, why[0])


def attempt(cfg, runner_class, url, user, pw): say(t("Connecting to vCenter...")); return config.try_vcenter(cfg, runner_class(cfg, False, C.shared(cfg), 60), url, user, pw)


def edit_vcenter(cfg, runner_class, url=None, user=None, pw=None, why=None):
    """接続先を再入力する。接続できるまで、変更前の接続先を維持する"""
    old = config.last_choice(cfg); url = url or vcenter() or config.address(old["vcenterUrl"]); user = user or os.environ.get("GOVC_USERNAME") or old["vcenterUser"]; pw = pw or os.environ.get("GOVC_PASSWORD"); secret = lambda: console.ask(t("vCenter password (not shown as you type)"), True) or None
    while True:
        console.screen(t("vCenter connection"))
        if why: say(t("\nCould not connect: {why}", why=why), "bad")
        say(t("\n  Address      {url}\n  User name    {user}\n  Password     {password}\n", url=url or t("not entered"), user=user or t("not entered"), password=t("entered (not shown)") if pw else t("not entered"))); say(t("Actions"), "head"); say(t("  yes  Connect with these settings\n  1    Enter the address again\n  2    Enter the user name again\n  3    Enter the password again\n  0    Return to the main menu without connecting"))
        a = choice(t("yes or a number"), ("yes", "1", "2", "3", "0"), t("Enter yes, 1, 2, 3, or 0")); why = None
        if a == "0": return
        if a == "1" or not url: url = config.address(config.ask(t("vCenter IP address or FQDN"), url, config.address_problem)); pw = None
        if a == "2" or not user: user = config.ask(t("vCenter user name"), user); pw = None
        if a != "yes" or not pw: pw = secret()          # アドレスかユーザー名を変更した場合は、パスワードも再入力する
        if a == "yes" and pw:
            why = attempt(cfg, runner_class, url, user, pw)
            if not why: return
            why, again = why; pw = None if again else pw


# ---- メイン画面 ----
def top(cfg, runner_class):
    """環境の状態と、移行の状況を表示する。環境の状態を返す"""
    console.screen(); say(t("{now} (checking the environment...)", now=f'{datetime.datetime.now():%Y-%m-%d %H:%M}')); r = runner_class(cfg, False, C.shared(cfg), 60); env = envcheck.check(cfg, r); r.flush()
    say(t("\nEnvironment"), "head")
    wide = max(16, *(width(x[0]) for x in env)) + 2
    for a, b, c, _ in env: say(f"  {pad(a, wide)}{pad(console.state(b), 9)}{c}")
    recs = latest(cfg); busy = active(cfg); ids = {st["id"] for _, st in recs}; say(t("\nMigrations ({count})", count=len(recs)), "head")
    rows = [(i, st["vm"], st["id"], console.state(x["state"]), x["stage"], gib(x["size"]), x["next"]) for i, (_, st) in enumerate(recs, 1) for x in [describe(st, busy.get(st["id"]))]]
    if rows: table(("No", t("VM name"), t("ID"), t("State"), t("Stage"), t("Data left"), t("Next step")), rows, 2)
    else: say(t("  There are no migration records"))
    for k, i in busy.items():
        if k not in ids: say(t("  (preparing to start) {path}", path=i.get('path')))
    book = os.path.join(cfg["stateDir"], report.BOOK)
    if os.path.isfile(book): say(t("Excel: {file}", file=book))
    say(t("\nTo migrate several VMs at the same time, start vm-migrate.cmd again. The same VM cannot be migrated twice at once"), "next"); return env


def main(cfg, runner_class):
    console.screen(); connect(cfg, runner_class)
    while True:
        env = top(cfg, runner_class)
        say(t("\nActions"), "head"); say(t("  1  Migrate                    Migrate one VM to the destination\n  2  Clean up (completed)       Delete the temporary files of a completed migration\n  3  Clean up (failed)          Delete the incomplete data of a failed migration\n  L  List VMs                   Show the VMs in vCenter by folder\n  R  Refresh\n  V  Change the vCenter connection\n  0  Exit"))
        a = choice(t("Number"), ("1", "2", "3", "l", "r", "v", "0"), t("Enter 1, 2, 3, L, R, V, or 0"))
        if a == "0": return 0
        try:
            if a == "1" and blocked(t("\"Migrate\" cannot start in this state"), env) or a == "l" and blocked(t("The VM list cannot be shown in this state"), env[:1]): pause()
            elif a == "1": move(cfg, runner_class)
            elif a == "l": vm_list(cfg, runner_class)
            elif a == "v": edit_vcenter(cfg, runner_class)
            elif a in ("2", "3"): clean(cfg, AFTER if a == "2" else UNDO, runner_class)
        except ConfigError as e: say(t("\nCould not start: {error}", error=e)); pause()
        except Stop as e: say(t("\nStopped: {error}", error=e)); pause()
        except OSError as e: say(t("\nFailed to read or write a file: {error}", error=e), "bad"); pause()
        finally: console.end()


def blocked(title, env):
    """正常でない項目があれば、理由と次の作業を表示する"""
    bad = [x for x in env if x[1] != envcheck.OK]
    wide = max(16, *(width(x[0]) for x in env)) + 2
    if bad: say(f"\n{title}", "bad"); say("\n".join(f"  {pad(x[0], wide)}{pad(console.state(x[1]), 9)}{x[2]}" for x in bad)); say(t("What to do next\n") + "\n".join(t("  - {value}: {value2}", value=x[0], value2=x[3]) for x in bad) + t("\n  - After fixing the problem, enter R to check again"), "next")
    return bool(bad)


# ---- 仮想マシンの一覧 ----
def progress(cfg):
    """VM のパスごとの、移行の状況を返す関数"""
    busy = active(cfg); last = {(st["path"], st["vcenter"]): st for _, st in runs(cfg)}; running = {(i.get("path"), i.get("vcenter")): i for i in busy.values()}
    def text(path):
        out = []
        for (p, vc), st in {**last, **{k: None for k in running if k not in last}}.items():
            if p != path: continue
            i = running.get((p, vc)); n = (i.get("id") or t("ID not issued yet")) if i else st["id"]; out.append(t("{state} ({n}{vcenter})", state=console.state(RUNNING if i else describe(st)['state']), n=n, vcenter='' if vc == vcenter() else t(", vCenter {vcenter}", vcenter=vc)))
        return join(out) or t("-")
    return text


def show_vms(rows, status): table((t("VM name"), t("Power"), t("Migration")), [(n, t("On") if on else t("Off"), status(p)) for n, p, on in rows])
def loose(folder): return t("VMs in the root folder") if folder.endswith("/vm") else ""


def vm_list(cfg, runner_class):
    r = runner_class(cfg, False, C.shared(cfg)); inv, skip = source.inventory(r); r.flush(); status = progress(cfg)
    console.screen(t("List VMs")); say(t("{vcenter}, VMs: {count} (as of {now})", vcenter=vcenter(), count=sum(map(len, inv.values())), now=f'{datetime.datetime.now():%Y-%m-%d %H:%M}'))
    for f, rows in inv.items(): say(t("\n{f} ({f2}{f3}VMs: {count})", f=f, f2=loose(f), f3='、' if loose(f) else '', count=len(rows))); show_vms(rows, status)
    if skip: say(t("\nIn addition, {count} VMs are outside the folders (for example, in a vApp). This tool cannot migrate them", count=skip))
    say(""); pause()


# ---- 移行 ----
class Plan:
    """移行の入力。確認画面で yes と入力されるまで、処理の開始と入力値の保存は行わない"""
    def __init__(self, cfg, r): self.cfg, self.r, self.folder, self.path, self.s, self.asked = cfg, r, None, None, None, None; self.old = config.last_choice(cfg); self.sc = None; self.nets = {}; self.nics = []; self.set_offset()

    def ask_folder(self, back):
        self.inv, _ = source.inventory(self.r); say(t("\nvCenter folders"), "head")
        if not self.inv: raise Stop(t("No VM that can be migrated was found in vCenter. Check the permissions of the user"))
        w = max(width(f) for f in self.inv) + 3
        for f, rows in self.inv.items(): say(t("  {w}VMs: {count}", w=pad(f, w), count=len(rows)) + (t(" ({f})", f=loose(f)) if loose(f) else ""))
        f = config.ask(t("Folder name (0 to {back})", back=back), check=lambda v: None if v.rstrip("/") in self.inv else t("It is not in the list. Enter a folder name exactly as shown"), back=True)
        if f is BACK: return False
        self.folder = f.rstrip("/"); return True

    def ask_vm(self):
        """VM 名の入力を求め、設定を読む。移行できない理由がある場合は Refuse"""
        rows = {n: p for n, p, _ in self.inv[self.folder]}; say(t("\nVMs in {folder}", folder=self.folder)); show_vms(self.inv[self.folder], progress(self.cfg))
        while True:
            v = config.ask(t("VM name (0 to return to the folder selection)"), check=lambda v: None if v in rows else t("It is not in the list. Enter a VM name exactly as shown"), back=True)
            if v is BACK: return False
            self.asked = v; path = rows[v]; s = source.read(self.r, path, self.cfg, source.target_name(v)); i = next((x for x in active(self.cfg).values() if x.get("src") == s["id"]), None)
            if not i: break
            st = next((st for _, st in runs(self.cfg) if st["id"] == i.get("id")), None); say(t("\nAnother terminal is running \"{name}\" for this VM\n  Source         {path}\n  ID             {id} (started at {started})", name=name(i.get('op')), path=i.get('path'), id=i.get('id') or t("not issued yet"), started=str(i.get('started')).replace('T', ' ')) + (t("\n  Current stage  {stage}", stage=describe(st, i)['stage']) if st else "")); say(t("What to do next\n  - Wait until the running process finishes\n  - To migrate another VM, enter its name (0 to return to the folder selection)"), "next")
        bad = checks.leftovers(s["id"], s["name"], self.cfg, self.r) or checks.source_problems(s)          # 入力の前に判定できる理由は、事前に表示する
        if bad: raise Refuse(*bad)
        self.path, self.s, self.vlans, self.sc, self.nets, self.nics = path, s, source.vlans(self.r, s), None, {}, []; self.set_offset(); say(t("Source: {path}", path=path)); return True

    def ask_sc(self, back):
        scs = config.storage_classes(self.r); names = [x[0] for x in scs]; d = self.sc or self.old["storageClass"] or self.cfg["storageClass"]
        v = config.choose(t("Available StorageClasses"), [x[:2] for x in scs], names.index(d) if d in names else None, t("current choice") if self.sc else t("last choice") if self.old["storageClass"] else t("value from setup"), t("StorageClass number"), back)
        if v is BACK: return False
        self.sc = v; return True

    def ask_nets(self, back):
        nads = config.networks(self.r, self.cfg["namespace"]); self.nads = dict(nads); names = [x[0] for x in nads]; pgs = list(self.vlans); vl = self.vlans
        if not nads: raise ConfigError(t("No network is available at the destination. Create a VM network in Harvester, and then try again"))
        w = max(width(p) for p in pgs) + 3; nw = max(width(n) for n in names) + 3; say(t("\nPort groups used by this VM ({count})", count=len(pgs)), "head")
        for i, p in enumerate(pgs, 1): say(f"  {i}/{len(pgs)}  {pad(p, w)}{pad(config.vlan(vl[p]), 12)}" + join(t("NIC{k} ({mac})", k=k, mac=n['mac']) for k, n in enumerate(self.s["nics"]) if n["net"] == p))
        say(t("\nAvailable destination networks"), "head"); [say(f"  {pad(i, 3)}{pad(n, nw)}{config.nad_vlan(v)}") for i, (n, v) in enumerate(nads, 1)]; say(f"  0  {config.capital(back)}\n"); new = {}; i = 0
        while i < len(pgs):
            p = pgs[i]; o = new.get(p) or self.nets.get(p) or self.old["networks"].get(config.net_key(p, vl[p])); k = names.index(o) if o in names else None
            if k is not None and p not in new and p not in self.nets: say(t("  Last choice: {p} ({p2}) -> {o}", p=p, p2=config.vlan(vl[p]), o=o))
            v = config.pick(t("{i}/{count}  Destination number for {p} ({p2})", i=i + 1, count=len(pgs), p=p, p2=config.vlan(vl[p])), len(names), k, True)
            if v is BACK and i == 0: return False
            if v is BACK: i -= 1
            else: new[p] = names[v]; i += 1
        self.nets = new; return True

    def ask_nics(self, back):
        nics = self.s["nics"]; new = []; say(t("\nNIC names at the destination (0 to {back})", back=back))
        while len(new) < len(nics):
            i = len(new); n = nics[i]; old = self.nics or self.old["nicNames"]; d = old[i] if i < len(old) and not config.nic_problem(str(old[i]), new) else next(x for x in (f"nic-{k}" for k in range(i, i + len(nics) + 1)) if x not in new)
            v = config.ask(t("Name of NIC{i} ({mac}, {net})", i=i, mac=n['mac'], net=n['net']), d, lambda v: config.nic_problem(v, new), True)
            if v is BACK and not new: return False
            if v is BACK: new.pop()
            else: new.append(v)
        self.nics = new; return True

    def set_offset(self, entered=None): server = config.server_offset(); self.cfg = {**self.cfg, "utcOffset": server if entered is None else entered, "utcOffsetEntered": entered not in (None, server)}

    def ask_offset(self, back):
        say(t("\nUTC offset used by Windows in this VM (0 to {back})", back=back), "head")
        v = config.ask(t("UTC offset"), config.offset_text(self.cfg["utcOffset"]), lambda v: None if config.parse_offset(v) is not None else t("Enter the offset in the form +09:00 or -05:00, from -12:00 to +14:00. For UTC, enter +00:00"), True)
        if v is BACK: return False
        self.set_offset(config.parse_offset(v)); return True

    def show(self):
        s = self.s; say(t("\nThe migration will use these settings"), "head"); say(t("  Source        {path} ({power})\n  Destination   {namespace}/{name}, StorageClass {sc}", path=s['path'], power=t("powered off") if s['power'] == 'poweredOff' else t("running"), namespace=self.cfg['namespace'], name=s['name'], sc=self.sc))
        a = [t("{net} ({net2})", net=n['net'], net2=config.vlan(self.vlans[n['net']])) for n in s["nics"]]; w = max(map(width, a), default=0) + 1; nw = max(map(width, self.nics), default=0) + 2
        label = t("Networks"); label += " " * (12 - width(label))
        for i, n in enumerate(s["nics"]):
            x, d = self.vlans[n["net"]], self.nets[n["net"]]; y = self.nads[d]; note = "" if x is None or x == (y or 0) else t("  * No VLAN ID is set at the destination") if y is None else t("  * The VLAN IDs do not match")
            say(t("  {value}  {networks}{w}-> {d} ({y}){note}", value=label if not i else " " * 12, networks=pad(self.nics[i], nw), w=pad(a[i], w), d=d, y=config.nad_vlan(y), note=note), note and "next")
        if not s["nics"]: say(t("  Networks      None (the VM has no NICs)"))
        if s["win"]: say(t("  UTC offset    {label}", label=config.offset_label(self.cfg)))
        say(t("  Shutdown      ") + (t("Already powered off") if s["power"] == "poweredOff" else t("The tool requests a shutdown of the guest OS (a file is in the allow-stop folder)") if stop_option.allowed() else t("An administrator shuts down the VM (the tool waits)")))
        for x in s["warn"]: say(t("  Note          {value}", value=x), "next")


def move(cfg, runner_class):
    """移行の入力と確認。yes と入力された場合だけ、移行を開始する"""
    console.screen(t("Migrate"), t("Input")); console.begin(); r = runner_class(cfg, False, C.shared(cfg)); p = Plan(cfg, r); step = "folder"; before = None
    try:
        while True:
            nic = bool(p.s and p.s["nics"])
            if step == "folder":
                if p.ask_folder(t("return to the confirmation screen") if before else t(TOP)): step = "vm"
                elif before: p, before, step = before, None, "confirm"          # 再選択を中止して、変更前の内容に戻す
                else: return
            elif step == "vm": step = "sc" if p.ask_vm() else "folder"
            elif step == "sc": step = ("nets" if nic else "confirm") if p.ask_sc(t(PREV)) else "vm"
            elif step == "nets": step = "nics" if p.ask_nets(t(PREV)) else "sc"
            elif step == "nics": step = "confirm" if p.ask_nics(t(PREV)) else "nets"
            else:
                before = None; console.screen(t("Migrate"), t("Confirm")); p.show(); say(t("\nActions"), "head"); say(t("  yes  Start the migration with these settings\n  1    Select the source VM again\n  2    Select the StorageClass again") + (t("\n  3    Select the networks again\n  4    Enter the NIC names again") if nic else "") + (t("\n  5    Change the UTC offset") if p.s["win"] else "") + t("\n  0    Cancel and return to the main menu")); keys = ("yes", "1", "2") + (("3", "4") if nic else ()) + (("5",) if p.s["win"] else ()) + ("0",)
                a = choice(t("yes or a number"), keys, t("Enter one of the following: {keys}", keys=join(keys)))
                if a == "0": say(t("The migration was canceled. No resources were created or changed.")); flows.history(cfg, r, p.s["name"], MOVE, "cancelled", t("Entered 0 on the confirmation screen before the start")); report.overview(cfg, r); return
                if a == "yes": break
                if a == "1": console.screen(t("Migrate"), t("Input")); before = copy.copy(p); step = "folder"; continue
                {"2": p.ask_sc, "3": p.ask_nets, "4": p.ask_nics, "5": p.ask_offset}[a](t("return to the confirmation screen"))
        r.flush(); flows.migrate({**p.cfg, "storageClass": p.sc, "networks": p.nets, "nicNames": p.nics}, p.path, None, runner_class(cfg, True), (p.s["id"], p.vlans)); say(""); pause()
    except Refuse as e: flows.refused(cfg, r, p.asked or "", MOVE, e); report.overview(cfg, r); pause()
    except KeyboardInterrupt: say(t("\nThe migration was canceled. No resources were created or changed."))
    finally: r.flush()


# ---- クリーンアップ ----
def why_not(op, x):
    """クリーンアップの対象として（選択できるか, 表示する文）を返す"""
    if x["state"] == RUNNING: return False, t("Not available (\"{name}\" is running)", name=name(x['op']))
    if op == AFTER: return {DONE: (True, t("Available")), REVIEW: (True, t("Available (after you check the VM)"))}.get(x["state"], (False, t("Not available (the migration failed; use \"{name}\")", name=name(UNDO))))
    return {FAILED: (True, t("Available")), DONE: (False, t("Not available (the migration is complete; use \"{name}\")", name=name(AFTER)))}.get(x["state"], (False, t("Not available (the destination VM was created)")))


def clean(cfg, op, runner_class):
    while True:
        console.screen(name(op), t("Select")); recs = latest(cfg); busy = active(cfg)
        if not recs: say(t("\nThere are no migration records to clean up")); pause(); return
        x = [describe(st, busy.get(st["id"])) for _, st in recs]; say(""); table(("No", t("VM name"), t("ID"), t("State"), t("Data left"), t("This cleanup")), [(i, st["vm"], st["id"], console.state(y["state"]), gib(y["size"]), why_not(op, y)[1] + (t(" (cleaned up)") if st.get("cleaned") else "")) for i, ((_, st), y) in enumerate(zip(recs, x), 1)], 2); say(f"  0   {t(TOP)}")
        while True:
            k = config.pick(t("No"), len(recs), back=True)
            if k is BACK: return
            if not why_not(op, x[k])[0]: say(t("  No {k} cannot be selected: {k2}", k=k + 1, k2=why_not(op, x[k])[1]))
            else: break
        if not flows.cleanup(cfg, recs[k][0], op, runner_class, lambda st, items: confirm_clean(cfg, op, st, x[k]["state"], items)): say(""); pause(); return


def confirm_clean(cfg, op, st, state, items):
    after = op == AFTER; console.screen(name(op), t("Confirm")); say(t("\nVM: {vm} ({id}, {name})\n\n", vm=st['vm'], id=st['id'], name=name(state)) + (t("Deletes temporary files that are no longer needed and frees space on the migration server.") if after else t("Deletes the incomplete data of the failed migration and restores the state before the migration.")))
    w = max(width(x["where"]) for x in items) + 3; say(t("\nTo be deleted"), "head")
    for x in items: say(f"  {pad(x['what'], 23)}{pad(x['where'], w)}{'' if x['size'] is None else gib(x['size']) if isinstance(x['size'], int) else x['size']}".rstrip())
    say(t("Not deleted"), "head"); say("  " + (t("Source VM, destination VM, and destination disks (the running VM is not affected)") if after else t("Source VM (its data is not changed)")) + "\n")
    if after: say(t("Have you checked that the destination VM works?"), "next")
    say(t("Deleted data cannot be restored.\n"), "bad"); say(t("Actions"), "head"); say(t("  yes  Delete {value}\n  1    Select the VM again\n  0    Return to the main menu without deleting", value=t("the temporary files") if after else t("the incomplete data")))
    return choice(t("yes or a number"), ("yes", "1", "0"), t("Enter yes, 1, or 0"))
