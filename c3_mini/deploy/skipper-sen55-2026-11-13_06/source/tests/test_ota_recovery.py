"""Real file transactions with failures at rename and boot boundaries."""
import hashlib
import ast
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Reset(BaseException):
    pass


class PowerCut(BaseException):
    pass


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.temp.name)
        self.addCleanup(self.cleanup)
        self.machine = types.SimpleNamespace(reset=lambda: (_ for _ in ()).throw(Reset()),
                                             WDT=lambda **kw: None)
        self.modules = patch.dict(sys.modules, {"ujson": json, "machine": self.machine})
        self.modules.start()
        self.recovery = load("recovery_test", "ota_recovery.py")
        self.recovery.os = types.SimpleNamespace(stat=os.stat, rename=os.replace,
                                                 remove=os.remove)

    def cleanup(self):
        self.modules.stop()
        os.chdir(self.old_cwd)
        self.temp.cleanup()

    def staged(self):
        Path("main.py").write_bytes(b"old-main")
        Path("main.py.ota").write_bytes(b"new-main")
        Path("helper.py.ota").write_bytes(b"new-helper")
        return {"firmware_version": "2026-11-12_02",
                "files": [{"path": "main.py"}, {"path": "helper.py"}]}

    def assert_old(self):
        self.assertEqual(Path("main.py").read_bytes(), b"old-main")
        self.assertFalse(Path("helper.py").exists())
        self.assertFalse(self.recovery.pending())

    def test_activate_confirm_keeps_new_files(self):
        self.recovery.activate(self.staged())
        self.recovery.boot_check()
        self.recovery.confirm("2026-11-12_02")
        self.assertEqual(Path("main.py").read_bytes(), b"new-main")
        self.assertFalse(self.recovery.pending())

    def test_failed_second_activation_rolls_back_entire_group(self):
        manifest = self.staged()
        def rename(src, dst):
            if src == "helper.py.ota":
                raise OSError("injected rename failure")
            os.replace(src, dst)
        self.recovery.os.rename = rename
        with self.assertRaises(OSError):
            self.recovery.activate(manifest)
        self.assert_old()

    def test_power_cut_at_every_activation_rename_is_recovered_before_main(self):
        manifest = self.staged()
        for cut in range(1, 6):
            # Isolate each interruption inside the same test temp directory.
            for path in Path('.').glob('*'):
                path.unlink()
            manifest = self.staged()
            counter = [0]
            def rename(src, dst):
                os.replace(src, dst)
                counter[0] += 1
                if counter[0] == cut:
                    raise PowerCut()
            self.recovery.os.rename = rename
            with self.assertRaises(PowerCut):
                self.recovery.activate(manifest)
            self.recovery.os.rename = os.replace
            if self.recovery.read_json(self.recovery.JOURNAL)["phase"] == "trial":
                # Successful activation interrupted just after journal commit.
                self.recovery.boot_check()
                self.recovery.boot_check()
            with self.assertRaises(Reset):
                self.recovery.boot_check()
            self.assert_old()

    def test_unhealthy_two_boots_rollback_and_ota_modules_restored(self):
        manifest = self.staged()
        self.recovery.activate(manifest)
        self.recovery.boot_check()
        self.recovery.boot_check()
        with self.assertRaises(Reset):
            self.recovery.boot_check()
        self.assert_old()

    def test_wrong_version_cannot_confirm(self):
        self.recovery.activate(self.staged())
        with self.assertRaises(ValueError):
            self.recovery.confirm("wrong")
        self.assertTrue(self.recovery.pending())

    def test_journal_write_failure_preserves_originals(self):
        manifest = self.staged()
        self.recovery.os.rename = lambda *args: (_ for _ in ()).throw(OSError("disk"))
        with self.assertRaises(OSError):
            self.recovery.activate(manifest)
        self.assert_old()

    def test_legacy_completed_update_adopted_but_activation_not_claimed_safe(self):
        manifest = self.staged()
        # Model the existing Rico updater, including its backups.
        os.replace("main.py", "main.py.bak")
        os.replace("main.py.ota", "main.py")
        os.replace("helper.py.ota", "helper.py")
        self.recovery.write_json("ota_manifest.json", manifest)
        state = {"state": "activate", "pending_version": manifest["firmware_version"]}
        self.recovery.write_json("ota_state.json", state)
        self.recovery.boot_check()
        self.assertFalse(self.recovery.pending())
        state["state"] = "try_update"
        self.recovery.write_json("ota_state.json", state)
        self.recovery.boot_check()
        self.recovery.boot_check()
        with self.assertRaises(Reset):
            self.recovery.boot_check()
        self.assert_old()
        self.recovery.boot_check()  # Must not re-adopt the rejected release.


class OtaDownloadTests(RecoveryTests):
    def setUp(self):
        super().setUp()
        self.http = types.SimpleNamespace(get=None)
        self.extra = patch.dict(sys.modules, {"ota_recovery": self.recovery,
                                              "urequests": self.http, "uhashlib": hashlib})
        self.extra.start()
        self.addCleanup(self.extra.stop)
        state = load("state_test", "ota/ota_state.py")
        import ota
        self.state_patch = patch.object(ota, "ota_state", state, create=True)
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)
        self.manager = load("manager_test", "ota/ota_manager.py")
        self.manager._has_enough_space = lambda total: True

    def manifest(self, payload=b"# new firmware\n"):
        return {"firmware_version": "2026-11-12_02", "device_type": "pengy-wifi",
                "total_size": len(payload), "files": [{"path": "main.py", "size": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(), "url": "http://test/main.py"}]}

    def test_public_update_timeouts_feed_hash_and_second_update(self):
        payload = b"# new firmware\n"
        manifest = self.manifest(payload)
        urls = []
        def get(url, **kwargs):
            self.assertEqual(kwargs, {"timeout": 15})
            urls.append(url)
            data = json.dumps(manifest).encode() if url.endswith("manifest") else payload
            return types.SimpleNamespace(status_code=200, raw=io.BytesIO(data), close=lambda: None)
        self.http.get = get
        feeds = []
        for version in ("2026-11-12_02", "2026-11-12_03"):
            manifest["firmware_version"] = version
            with self.assertRaises(Reset):
                self.manager.start_update({"ota": {"manifest_url": "http://test/manifest"}},
                                          feed=lambda: feeds.append(True))
            self.recovery.boot_check()
            self.manager.ota_state.mark_successful(version)
            self.recovery.confirm(version)
        self.assertGreaterEqual(len(feeds), 8)
        self.assertEqual(len(urls), 4)

    def test_bad_hash_http_and_truncated_body_never_activate(self):
        payload = b"# new firmware\n"
        for status, body in ((404, payload), (200, b"bad"), (200, b""),
                             (200, b"X" * len(payload))):
            Path("main.py").write_bytes(b"old-main")
            self.http.get = lambda *a, **kw: types.SimpleNamespace(
                status_code=status, raw=io.BytesIO(body), close=lambda: None)
            self.assertFalse(self.manager._do_update_with_manifest(self.manifest()))
            self.assertEqual(Path("main.py").read_bytes(), b"old-main")

    def test_manifest_protects_config_boot_runtime_and_paths(self):
        for path in ("../main.py", "/main.py", "config.json", "ota_recovery.py", "boot.py",
                     "main.py.bak", "a/../main.py", "a\\main.py"):
            manifest = self.manifest()
            manifest["files"][0]["path"] = path
            with self.assertRaises(ValueError):
                self.manager._validate_manifest(manifest)
        manifest = self.manifest()
        manifest["files"][0].pop("sha256")
        with self.assertRaises(ValueError):
            self.manager._validate_manifest(manifest)


class TrialHealthTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == "check_ota_trial"]
        self.elapsed = 0
        self.events = []
        self.pending = True
        self.namespace = {
            "time": types.SimpleNamespace(ticks_ms=lambda: self.elapsed, ticks_diff=lambda a, b: a-b),
            "ota_recovery": types.SimpleNamespace(pending=lambda: self.pending,
                confirm=lambda version: self.events.append(("confirm", version))),
            "ota_state": types.SimpleNamespace(mark_successful=lambda version:
                self.events.append(("state", version))),
            "machine": types.SimpleNamespace(reset=lambda: (_ for _ in ()).throw(Reset())),
            "FIRMWARE_VERSION": "2026-11-12_06"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "main.py", "exec"), self.namespace)

    def test_confirmation_requires_time_subscription_and_publish(self):
        healthy = {"subscribed": True, "last_diag_ok": True}
        self.elapsed = 29999
        self.namespace["check_ota_trial"](healthy, 0)
        self.assertEqual(self.events, [])
        self.elapsed = 30000
        self.namespace["check_ota_trial"]({"subscribed": True}, 0)
        self.assertEqual(self.events, [])
        self.namespace["check_ota_trial"](healthy, 0)
        self.assertEqual([event[0] for event in self.events], ["state", "confirm"])

    def test_live_loop_without_ota_connection_has_bounded_trial(self):
        self.elapsed = 179999
        self.namespace["check_ota_trial"](None, 0)
        self.elapsed = 180000
        with self.assertRaises(Reset):
            self.namespace["check_ota_trial"]({"subscribed": False, "last_diag_ok": True}, 0)
        self.assertEqual(self.events, [])

    def test_normal_confirmed_firmware_does_not_reset_on_later_outage(self):
        self.pending = False
        self.elapsed = 999999
        self.namespace["check_ota_trial"](None, 0)
        self.assertEqual(self.events, [])


if __name__ == "__main__":
    unittest.main()
