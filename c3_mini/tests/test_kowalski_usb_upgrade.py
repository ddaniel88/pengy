"""USB orchestration with real files and the exact staged recovery implementation."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
from tools import upgrade_kowalski_usb as usb


class Reset(BaseException):
    pass


class FileDevice:
    def __init__(self, root):
        self.root = root
        self.identity = {"physical_uid":usb.PHYSICAL_UID,"device_uid":usb.DEVICE_UID,
                         "board":"esp32s3_n16r8","epoch":2000}
        self.writes = []
        self.resets = 0
        self.corrupt = False
        self.recovery = None
    def info(self): return self.identity
    def begin(self): pass
    def feed(self): pass
    def inventory(self):
        return {p.relative_to(self.root).as_posix():{"size":p.stat().st_size,"sha256":usb.sha(p.read_bytes())}
                for p in self.root.rglob("*") if p.is_file()}
    def read(self, path): return (self.root/path).read_bytes()
    def stage(self, path, data):
        self.writes.append(path+".ota")
        target = self.root/(path+".ota")
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(data[:-1] if self.corrupt else data)
    def compile_staged(self, path): compile(self.read(path+".ota"),path,"exec")
    def activate(self, manifest):
        # LittleFS rename replaces destinations, unlike native Windows rename.
        namespace = {"__name__":"test_usb_recovery"}
        exec(compile(self.read("ota_recovery.py.ota"),"ota_recovery.py","exec"),namespace)
        namespace["os"] = types.SimpleNamespace(stat=os.stat,rename=os.replace,remove=os.remove)
        namespace["activate"](manifest,self.feed)
        self.recovery = namespace
    def reset(self): self.resets += 1


class UsbUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/"device"
        self.root.mkdir()
        self.before_cwd = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir,self.before_cwd)
        (self.root/"sensors").mkdir()
        (self.root/"sensors/pm_validation.py").write_bytes((usb.ROOT/"sensors/pm_validation.py").read_bytes())
        (self.root/"main.py").write_text('FIRMWARE_VERSION = "2026-11-06_03"\n')
        (self.root/"boot.py").write_text('# old boot\n')
        self.config = b'{"device":{"uid":"test-only"},"password":"unit-test-private"}\n'
        (self.root/"config.json").write_bytes(self.config)
        self.state = b'{"state":"idle","current_version":"2026-11-06_03"}\n'
        (self.root/"ota_state.json").write_bytes(self.state)
        self.device = FileDevice(self.root)
        self.manifest = usb.package()
        self.output = Path(self.temp.name)/"backup"
        self.machine = types.SimpleNamespace(WDT=lambda **kw: None,
                                            reset=lambda: (_ for _ in ()).throw(Reset()))
        p = patch.dict("sys.modules",{"ujson":json,"machine":self.machine})
        p.start()
        self.addCleanup(p.stop)
        silent = contextlib.redirect_stdout(io.StringIO())
        silent.__enter__()
        self.addCleanup(silent.__exit__,None,None,None)

    def install(self):
        return usb.install(self.device,self.manifest,self.output)

    def test_wrong_identity_refuses_all_writes_and_backup(self):
        self.device.identity["physical_uid"] = "1cdbd45c00f8"
        with self.assertRaisesRegex(ValueError,"Wrong device"): self.install()
        self.assertEqual(self.device.writes,[])
        self.assertFalse(self.output.exists())

    def test_pending_recovery_or_boot_update_refuses_new_transaction(self):
        for name in ("ota_transaction.json", "update_pengy_api.py"):
            with self.subTest(name=name):
                p = self.root/name
                p.write_text("{}")
                try:
                    with self.assertRaises(ValueError): self.install()
                    self.assertEqual(self.device.writes,[])
                finally: p.unlink()

    def test_changed_pm_filter_or_unknown_version_refuses_writes(self):
        pm = self.root/"sensors/pm_validation.py"
        saved = pm.read_bytes()
        pm.write_bytes(b"# altered policy")
        with self.assertRaisesRegex(ValueError,"PM policy"): self.install()
        pm.write_bytes(saved)
        (self.root/"main.py").write_text('FIRMWARE_VERSION = "2099-01-01_01"')
        with self.assertRaisesRegex(ValueError,"installed version"): self.install()
        self.assertEqual(self.device.writes,[])

    def test_short_staging_never_activates_or_resets(self):
        old_main = self.device.read("main.py")
        self.device.corrupt = True
        with self.assertRaisesRegex(ValueError,"Staged hash"): self.install()
        self.assertEqual(self.device.read("main.py"),old_main)
        self.assertFalse((self.root/"ota_transaction.json").exists())
        self.assertEqual(self.device.resets,0)

    def test_exact_files_config_and_runtime_preserved_trial_is_real(self):
        (self.root/"main.py.ota").write_bytes(b"old failed OTA evidence")
        report = self.install()
        self.assertTrue(report["activated_verified"])
        self.assertFalse(report["runtime_confirmed"])
        self.assertEqual((self.output/"before/main.py.ota").read_bytes(),b"old failed OTA evidence")
        self.assertEqual((self.output/"before/config.json").read_bytes(),self.config)
        self.assertEqual(self.device.read("config.json"),self.config)
        self.assertEqual(self.device.read("ota_state.json"),self.state)
        self.assertTrue(all(name.endswith(".py.ota") for name in self.device.writes))
        self.assertEqual(len(self.device.writes),15)
        for entry in self.manifest["files"]:
            self.assertEqual(usb.sha(self.device.read(entry["path"])),entry["sha256"])
        journal = json.loads(self.device.read("ota_transaction.json"))
        self.assertEqual((journal["phase"],journal["boots"]),("trial",0))
        self.assertEqual(self.device.resets,1)

    def test_bad_boot_restores_old_boot_main_and_config(self):
        old_main = self.device.read("main.py")
        old_boot = self.device.read("boot.py")
        self.install()
        recovery = self.device.recovery
        recovery["boot_check"]()
        recovery["boot_check"]()
        with self.assertRaises(Reset): recovery["boot_check"]()
        self.assertEqual(self.device.read("main.py"),old_main)
        self.assertEqual(self.device.read("boot.py"),old_boot)
        self.assertEqual(self.device.read("config.json"),self.config)
        self.assertFalse((self.root/"sensors/sps30_capture.py").exists())
        self.assertFalse((self.root/"ota_transaction.json").exists())

    def test_successful_trial_confirmation_removes_journal(self):
        self.install()
        self.device.recovery["boot_check"]()
        self.device.recovery["confirm"](usb.VERSION)
        self.assertFalse((self.root/"ota_transaction.json").exists())
        self.assertEqual(self.device.read("config.json"),self.config)

    def test_serial_activation_uses_small_manifest_and_explicit_timeout(self):
        device = usb.UsbDevice.__new__(usb.UsbDevice)
        device.transport = Mock()
        device.transport.exec_raw.return_value = (b"",b"")
        device.activate(self.manifest)
        code = device.transport.exec_raw.call_args.args[0]
        compile(code,"usb_activation","exec")
        self.assertNotIn("https://",code)
        self.assertNotIn("sha256",code)  # already checked before activation
        self.assertIn("_usb_recovery['activate']",code)
        self.assertEqual(device.transport.exec_raw.call_args.kwargs,{"timeout":60})


if __name__ == "__main__":
    unittest.main()
