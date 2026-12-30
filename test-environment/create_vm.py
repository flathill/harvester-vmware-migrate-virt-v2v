#!/usr/bin/env python3
"""Create one VM of the test environment in vCenter. Installs and sets up the OS automatically, and leaves the VM running.
Usage: python create_vm.py <settings file> <VM name>
Prerequisites: Python 3.12 or later, the packages in requirements.txt, and govc in PATH.
Specify vCenter in the environment variables GOVC_URL, GOVC_USERNAME, and GOVC_PASSWORD. Values that are not set are asked on the screen.
If a VM with the same name exists, the script stops without changing anything. It never changes or deletes existing VMs."""
import base64, getpass, io, ipaddress, json, os, re, subprocess, sys, time
from xml.sax.saxutils import escape
import yaml

HERE = os.path.dirname(os.path.abspath(__file__)); DONE = "guestinfo.testenv"
LANGUAGES = "en", "ja"; LANGUAGE = "en"          # 設定ファイルの language で指定する
with open(os.path.join(HERE, "ja.json"), encoding="utf-8") as f: JA = json.load(f)["text"]          # 英語の文と、日本語訳
def t(text, /, **args): return (JA.get(text, text) if LANGUAGE == "ja" else text).format(**args)


class Stop(Exception): pass
class SetupFailed(Stop): pass


def log(m): print(f"{time.strftime('%H:%M:%S')}  {m}", flush=True)


def govc(*a, stdin=None, ok=False):
    r = subprocess.run(["govc", *a], input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL, capture_output=True)
    if r.returncode and not ok: raise Stop(t("govc {a} failed: {strip}", a=a[0], strip=r.stderr.decode('utf-8', 'replace').strip()))
    return r.stdout.decode("utf-8", "replace") if not r.returncode else None


def load(path, name):
    global LANGUAGE
    with open(path, encoding="utf-8") as f: c = yaml.safe_load(f)
    LANGUAGE = c.get("language", "en")
    if LANGUAGE not in LANGUAGES: LANGUAGE = "en"; raise Stop(t("Set language to en or ja"))
    v = next((x for x in c["vms"] if x["name"] == name), None)
    if not v: raise Stop(t("{path} does not contain {name} ({namevms})", path=path, name=name, namevms=t(", ").join(x['name'] for x in c['vms'])))
    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", name): raise Stop(t("Use lowercase letters, digits, and hyphens for the VM name"))
    if v["os"] not in ("linux", "windows"): raise Stop(t("Set os to linux or windows"))
    if v["os"] == "windows" and len(name) > 15: raise Stop(t("Use up to 15 characters for the name of a Windows VM. It is also used as the computer name"))
    v = {"cpu": 2, "memoryMiB": 4096 if v["os"] == "windows" else 1024, "firmware": "efi", "diskGiB": 40 if v["os"] == "windows" else 10, "dataDiskGiB": 0, "ip": "dhcp", "gateway": "", "dns": [], "remoteDesktop": False, **v}
    if v["ip"] != "dhcp": ipaddress.ip_interface(v["ip"]); "/" in v["ip"] or fail(t("Specify ip in the form IP address/prefix length"))
    for x in [v["gateway"], *v["dns"]]: x and ipaddress.ip_address(x)
    return c, v


def fail(m): raise Stop(m)


def info(name):
    d = json.loads(govc("vm.info", "-json", name) or "{}").get("virtualMachines") or []
    return d[0] if d else None


def wait(name, what, cond, minutes):
    log(t("Waiting: {what} (up to {minutes} minutes)", what=what, minutes=minutes)); end = time.time() + minutes * 60
    while time.time() < end:
        try:
            if cond(): return
        except SetupFailed: raise
        except Stop: pass          # vCenter との通信の一時的な失敗。上限の時間までは継続する
        time.sleep(10)
    raise Stop(t("Not completed within {minutes} minutes: {what}. Check the screen of {name} in the vCenter console", minutes=minutes, what=what, name=name))


def off(name): return info(name)["runtime"]["powerState"] == "poweredOff"
def signaled(name):
    r = next((x["value"] for x in info(name)["config"]["extraConfig"] if x["key"] == DONE), "")
    if r.startswith("error"): raise SetupFailed(t("The initial setup of the OS failed ({r})", r=r))
    return r == "done"


def linux(c, v):
    ova = c["ubuntuOva"]; os.path.isfile(ova) or fail(t("The Ubuntu OVA file does not exist: {ova}", ova=ova))
    with open(os.path.join(HERE, "linux-setup.sh"), encoding="utf-8") as f: script = f.read()
    ud = {"hostname": v["name"], "write_files": [{"path": "/usr/local/sbin/testenv-setup", "permissions": "0755", "content": script}],
          "runcmd": [["/usr/local/sbin/testenv-setup", v["ip"], v["gateway"] or "-", ",".join(v["dns"]) or "-", "1" if v["dataDiskGiB"] else "0"]]}
    if v.get("sshPublicKey"): ud["ssh_authorized_keys"] = [v["sshPublicKey"]]
    p = {"instance-id": v["name"], "hostname": v["name"], "user-data": base64.b64encode(("#cloud-config\n" + yaml.safe_dump(ud, sort_keys=False)).encode()).decode()}
    s = json.loads(govc("import.spec", ova)); s.update(Name=v["name"], DiskProvisioning="thin")
    for n in s["NetworkMapping"]: n["Network"] = v["network"]
    for m in s["PropertyMapping"]: m["Value"] = p.get(m["Key"], m["Value"])
    log(t("Importing the OVA file")); govc("import.ova", "-ds", c["datastore"], "-pool", c["resourcePool"], "-folder", c["folder"], "-options", "-", ova, stdin=json.dumps(s).encode())
    govc("vm.change", "-vm", v["name"], "-c", str(v["cpu"]), "-m", str(v["memoryMiB"])); govc("device.boot", "-vm", v["name"], "-firmware", v["firmware"])
    govc("vm.disk.change", "-vm", v["name"], "-size", f"{v['diskGiB']}G"); data_disk(c, v)
    govc("vm.power", "-on", v["name"]); wait(v["name"], t("Initial setup of the OS"), lambda: signaled(v["name"]), 30)


def data_disk(c, v):
    if v["dataDiskGiB"]: govc("vm.disk.create", "-vm", v["name"], "-ds", c["datastore"], "-name", f"{v['name']}/{v['name']}-data", "-size", f"{v['dataDiskGiB']}G", "-thick=false")


def password():
    p = os.environ.get("TESTENV_ADMIN_PASSWORD") or getpass.getpass(t("Password to set for the Windows Administrator (not displayed): "))
    if len(p) < 8 or sum(bool(re.search(x, p)) for x in ("[a-z]", "[A-Z]", "[0-9]", "[^a-zA-Z0-9]")) < 3: raise Stop(t("Use at least 8 characters for the password, with at least three of the following: uppercase letters, lowercase letters, digits, and symbols"))
    if not os.environ.get("TESTENV_ADMIN_PASSWORD") and getpass.getpass(t("Enter it again: ")) != p: raise Stop(t("The passwords do not match"))
    return p


def seed(v, pw):
    """無人インストールの応答ファイルと初期設定スクリプトを格納した ISO を、メモリ上で作成する"""
    import pycdlib
    part = {"efi": [("EFI", "<Size>260</Size>"), ("MSR", "<Size>16</Size>"), ("Primary", "<Extend>true</Extend>")], "bios": [("Primary", "<Size>500</Size>"), ("Primary", "<Extend>true</Extend>")]}[v["firmware"]]
    create = "".join(f'<CreatePartition wcm:action="add"><Order>{i}</Order><Type>{kind}</Type>{s}</CreatePartition>' for i, (kind, s) in enumerate(part, 1))
    boot = "<Format>FAT32</Format>" if v["firmware"] == "efi" else "<Format>NTFS</Format><Active>true</Active>"
    with open(os.path.join(HERE, "autounattend.xml"), encoding="utf-8") as f: x = f.read()
    for k, s in {"@CREATE@": create, "@BOOT@": boot, "@OSPART@": str(len(part)), "@NAME@": v["name"], "@TIMEZONE@": escape(v.get("timeZone", "UTC")), "@PASSWORD@": escape(pw)}.items(): x = x.replace(k, s)
    with open(os.path.join(HERE, "windows-setup.ps1"), encoding="utf-8-sig") as f: ps = f.read()
    conf = json.dumps({k: v[k] for k in ("ip", "gateway", "dns", "remoteDesktop")})
    iso = pycdlib.PyCdlib(); iso.new(interchange_level=3, joliet=3, vol_ident="TESTENV")
    for short, name, body in (("AUTOUNAT.XML", "autounattend.xml", x.encode()), ("SETUP.PS1", "setup.ps1", ps.encode("utf-8-sig")), ("CONFIG.JSO", "config.json", conf.encode())):
        iso.add_fp(io.BytesIO(body), len(body), f"/{short};1", joliet_path=f"/{name}")
    o = io.BytesIO(); iso.write_fp(o); iso.close(); return o.getvalue()


def eject(name):
    for d in json.loads(govc("device.ls", "-vm", name, "-json"))["devices"]:
        if d["name"].startswith("cdrom-"): govc("device.cdrom.eject", "-vm", name, "-device", d["name"])


def windows(c, v):
    n, ds = v["name"], c["datastore"]; govc("datastore.ls", "-ds", ds, c["windowsIso"]); iso = seed(v, password()); path = f"testenv-{n}.iso"
    if govc("datastore.ls", "-ds", ds, path, ok=True): raise Stop(t("{path} already exists in the datastore {ds}. Check its contents before you delete it", ds=ds, path=path))
    try:
        govc("datastore.upload", "-ds", ds, "-", path, stdin=iso); log(t("Creating the VM"))
        govc("vm.create", "-ds", ds, "-pool", c["resourcePool"], "-folder", c["folder"], "-g", "windows2019srvNext_64Guest", "-c", str(v["cpu"]), "-m", str(v["memoryMiB"]), "-firmware", v["firmware"],
             "-disk", f"{v['diskGiB']}GB", "-disk.controller", "lsilogic-sas", "-net", v["network"], "-net.adapter", "e1000e", "-iso", c["windowsIso"], "-iso-datastore", ds, "-on=false", n)
        data_disk(c, v); cd = govc("device.cdrom.add", "-vm", n).strip(); govc("device.cdrom.insert", "-vm", n, "-device", cd, "-ds", ds, path); govc("device.connect", "-vm", n, cd, ok=True)
        govc("device.boot", "-vm", n, "-order", "cdrom,disk"); govc("vm.power", "-on", n)
        for _ in range(25): govc("vm.keystrokes", "-vm", n, "-c", "KEY_ENTER", ok=True); time.sleep(1)          # 「Press any key to boot from CD」への応答。起動メニューが開いた場合も、Enter で先へ進む
        wait(n, t("Installation of Windows"), lambda: off(n), 60); eject(n)
    finally:          # パスワードを含むため、成否にかかわらず削除する
        if govc("datastore.ls", "-ds", ds, path, ok=True) and govc("datastore.rm", "-ds", ds, path, ok=True) is None: log(t("Note: {path} in the datastore {ds} could not be deleted. It contains the password, so delete it manually after the VM is stopped", ds=ds, path=path))
    govc("device.boot", "-vm", n, "-order", "disk"); govc("vm.power", "-on", n)
    wait(n, t("Mounting the VMware Tools installer"), lambda: govc("vm.guest.tools", "-mount", n) is not None, 10)
    wait(n, t("Installation of VMware Tools and initial setup"), lambda: signaled(n), 40); wait(n, t("Shutdown"), lambda: off(n), 10); eject(n); govc("vm.power", "-on", n)


def main():
    if len(sys.argv) != 3: sys.exit(__doc__)
    try:
        c, v = load(*sys.argv[1:])
        for k, q in (("GOVC_URL", t("vCenter IP address or FQDN: ")), ("GOVC_USERNAME", t("vCenter user name: "))):
            if not os.environ.get(k): os.environ[k] = input(q).strip()
        if not os.environ.get("GOVC_PASSWORD"): os.environ["GOVC_PASSWORD"] = getpass.getpass(t("vCenter password (not displayed): "))
        if c.get("insecure"): os.environ["GOVC_INSECURE"] = "true"
        govc("about")
        if info(v["name"]): raise Stop(t("A VM with the same name already exists: {name}. Nothing was changed", name=v['name']))
        start = time.time(); {"linux": linux, "windows": windows}[v["os"]](c, v); log(t("Completed: {name} is running (time: {time} minutes)", name=v['name'], time=round((time.time() - start) / 60)))
    except (Stop, OSError, KeyError, ValueError, yaml.YAMLError) as e: sys.exit(f"NG: {type(e).__name__ + ' ' if isinstance(e, KeyError) else ''}{e}")
    except KeyboardInterrupt: sys.exit(t("\nInterrupted. If a partly created VM remains, delete it in vCenter"))


if __name__ == "__main__": main()
