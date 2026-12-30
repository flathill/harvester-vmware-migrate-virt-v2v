#!/usr/bin/env python3
"""試験環境の VM を作成するスクリプト（test-environment/create_vm.py）の自動テスト。vCenter には接続しない（govc はモックに置き換える）。
使用方法: python tests/test_test_environment.py（test-environment/requirements.txt の依存パッケージが必要）"""
import contextlib, io, json, os, sys, unittest, unittest.mock as mock, xml.dom.minidom as dom
sys.dont_write_bytecode = True; ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "test-environment"); sys.path.insert(0, ENV)
import create_vm as M, pycdlib, yaml
LANGUAGE = os.environ.get("TEST_LANGUAGE", "ja"); CONF = os.path.join(ENV, {"en": "config.example.yaml", "ja": "config.example.ja.yaml"}[LANGUAGE]); PW = "Dummy<&>Secret-1"
def lang(ja, en): return ja if LANGUAGE == "ja" else en


class Vcenter:
    """govc のモック。VM の作成後は、電源断と完了の通知を直ちに返す"""
    def __init__(self, exists=False, bad=None, result="done"): self.vm = exists; self.calls = []; self.files = {}; self.bad = bad; self.result = result

    def __call__(self, *a, stdin=None, ok=False):
        self.calls.append(a); c = a[0]
        if c == self.bad: raise M.Stop("simulated error")
        if c == "vm.info": return json.dumps({"virtualMachines": [{"runtime": {"powerState": "poweredOff"}, "config": {"extraConfig": [{"key": M.DONE, "value": self.result}]}}] if self.vm else None})
        if c in ("vm.create", "import.ova"): self.vm = True; self.stdin = stdin
        if c == "datastore.upload": self.files[a[-1]] = stdin
        if c == "datastore.rm": del self.files[a[-1]]
        if c == "datastore.ls" and a[-1].startswith("testenv-"): return a[-1] if a[-1] in self.files else None
        if c == "device.ls": return json.dumps({"devices": [{"name": "cdrom-3000"}, {"name": "disk-1000-0"}]})
        if c == "import.spec": return json.dumps({"NetworkMapping": [{"Name": "x", "Network": ""}], "PropertyMapping": [{"Key": "user-data", "Value": ""}, {"Key": "seedfrom", "Value": ""}]})
        return "cdrom-3001" if c == "device.cdrom.add" else ""


class Test(unittest.TestCase):
    def run_(self, name, v):
        env = {"GOVC_URL": "vcenter.example.com", "GOVC_USERNAME": "u", "GOVC_PASSWORD": "Dummy", "TESTENV_ADMIN_PASSWORD": PW}; o = io.StringIO()
        with mock.patch.object(M, "govc", v), mock.patch.object(M.time, "sleep"), mock.patch.object(os.path, "isfile", lambda p: True), mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", ["x", CONF, name]), contextlib.redirect_stdout(o):
            try: M.main(); return o.getvalue()
            except SystemExit as e: return str(e)

    def test_existing_vm_is_not_changed(self):
        for n in ("sample-linux", "sample-windows"):
            v = Vcenter(exists=True); self.assertIn(lang("同名の VM が既にあります", "A VM with the same name already exists"), self.run_(n, v)); self.assertEqual({c[0] for c in v.calls}, {"about", "vm.info"})

    def test_linux(self):
        v = Vcenter(); self.assertIn(lang("完了：sample-linux", "Completed: sample-linux"), self.run_("sample-linux", v)); s = json.loads(v.stdin)
        self.assertEqual((s["Name"], s["NetworkMapping"][0]["Network"], s["PropertyMapping"][1]["Value"]), ("sample-linux", "VM Network", ""))
        ud = yaml.safe_load(M.base64.b64decode(s["PropertyMapping"][0]["Value"])); self.assertEqual(ud["runcmd"], [["/usr/local/sbin/testenv-setup", "192.0.2.31/24", "192.0.2.1", "192.0.2.53", "1"]])
        self.assertIn("5G", next(c for c in v.calls if c[0] == "vm.disk.create"))

    def test_linux_setup_failure_is_reported(self):
        r = self.run_("sample-linux", Vcenter(result="error: no unused data disk")); self.assertIn(lang("OS の初期設定に失敗しました（error: no unused data disk）", "The initial setup of the OS failed (error: no unused data disk)"), r); self.assertNotIn(lang("完了：", "Completed: "), r)

    def test_windows_removes_answer_file(self):
        for bad in (None, "vm.create", "device.cdrom.eject"):
            v = Vcenter(bad=bad); r = self.run_("sample-windows", v); self.assertIn("simulated error" if bad else lang("完了：sample-windows", "Completed: sample-windows"), r); self.assertEqual(v.files, {}); self.assertNotIn(PW, r + str(v.calls))

    def test_answer_file(self):
        for fw, os_part in (("efi", "3"), ("bios", "2")):
            iso = pycdlib.PyCdlib(); iso.open_fp(io.BytesIO(M.seed({**M.load(CONF, "sample-windows")[1], "firmware": fw}, PW)))
            def read(p): o = io.BytesIO(); iso.get_file_from_iso_fp(o, joliet_path=p); return o.getvalue()
            x = dom.parseString(read("/autounattend.xml")); t = lambda n: [e.firstChild.data for e in x.getElementsByTagName(n)]
            self.assertEqual(t("ComputerName"), ["sample-windows"]); self.assertEqual(t("PartitionID")[-1], os_part); self.assertIn(PW, t("Value")); self.assertNotIn(b"@PASSWORD@", read("/autounattend.xml"))
            self.assertEqual(json.loads(read("/config.json"))["ip"], "192.0.2.32/24"); self.assertTrue(read("/setup.ps1").startswith(b"\xef\xbb\xbf#"))

    def test_config_errors(self):
        with self.assertRaisesRegex(M.Stop, lang("がありません", "does not contain")): M.load(CONF, "none")
        self.assertEqual(M.load(CONF, "migration01")[1]["dataDiskGiB"], 100)


if __name__ == "__main__": unittest.main(warnings="ignore")
