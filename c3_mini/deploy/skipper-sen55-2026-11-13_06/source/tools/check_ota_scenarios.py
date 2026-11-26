"""Characterize the CURRENT OTA behavior with real temporary files and fake HTTP.

Run: python -B tools/check_ota_scenarios.py
These checks deliberately confirm limitations too; passing does not mean OTA
is production ready. No device, network, repository config or state is touched.
"""

import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


class Reset(BaseException):
    """A hardware reset never returns to the caller."""


class PowerCut(BaseException):
    pass


def load_module(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OtaCurrentBehavior(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pengy-ota-review-")
        self.addCleanup(self.tmp.cleanup)
        previous_cwd = Path.cwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, previous_cwd)
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

        self.http = types.SimpleNamespace(get=Mock())
        self.machine = types.SimpleNamespace(reset=Mock(side_effect=Reset))
        package = types.ModuleType("ota")
        imports = patch.dict(sys.modules, {
            "ujson": json, "uhashlib": hashlib, "machine": self.machine,
            "urequests": self.http, "ota": package,
        })
        imports.start()
        self.addCleanup(imports.stop)
        self.state = load_module("review_ota_state", "ota/ota_state.py")
        package.ota_state = self.state
        self.manager = load_module("review_ota_manager", "ota/ota_manager.py")
        # Simulate a roomy device filesystem without changing the host's os.
        self.fs = types.SimpleNamespace(
            stat=os.stat, listdir=os.listdir, mkdir=os.mkdir, remove=os.remove,
            rename=os.rename, statvfs=lambda path: (4096, 4096, 4096, 4096),
        )
        self.manager.os = self.state.os = self.fs
        self.state.ensure_initialized("2026-11-09_01")

    def put(self, path, content):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def package(self, contents, **overrides):
        files = []
        responses = []
        for path, content in contents.items():
            files.append({
                "path": path, "url": "https://ota.example/" + path,
                "size": len(content), "sha256": hashlib.sha256(content).hexdigest(),
            })
            responses.append(types.SimpleNamespace(
                status_code=200, raw=io.BytesIO(content), close=lambda: None,
            ))
        self.http.get.side_effect = responses
        manifest = {"firmware_version": "2026-11-09_02", "files": files}
        manifest.update(overrides)
        return manifest

    def apply(self, manifest):
        return self.manager._do_update_with_manifest(manifest)

    def apply_and_reset(self, manifest):
        with self.assertRaises(Reset):
            self.apply(manifest)

    def test_replace_add_backup_and_config_preservation(self):
        self.put("main.py", b"old")
        self.put("config.json", b'{"device":"test"}')
        self.apply_and_reset(self.package({"main.py": b"new", "helper.py": b"added"}))
        self.assertEqual(Path("main.py").read_bytes(), b"new")
        self.assertEqual(Path("main.py.bak").read_bytes(), b"old")
        self.assertEqual(Path("helper.py").read_bytes(), b"added")
        self.assertEqual(Path("config.json").read_bytes(), b'{"device":"test"}')
        self.assertEqual(self.state.load_state()["state"], "try_update")
        self.assertTrue(all(call.kwargs == {} for call in self.http.get.call_args_list))

    def test_config_is_replaced_without_merge_or_json_validation(self):
        self.put("config.json", b'{"wifi":{"ssid":"test-only"},"led":{}}')
        self.apply_and_reset(self.package({"config.json": b'{"led":{"night_dim_enabled":false}}'}))
        self.assertNotIn("wifi", json.loads(Path("config.json").read_text()))
        self.assertIn("wifi", json.loads(Path("config.json.bak").read_text()))
        self.apply_and_reset(self.package({"config.json": b"invalid JSON"}, firmware_version="2026-11-09_03"))
        self.assertEqual(Path("config.json").read_bytes(), b"invalid JSON")

    def test_new_single_level_directory_works(self):
        self.apply_and_reset(self.package({"new_package/helper.py": b"added"}))
        self.assertEqual(Path("new_package/helper.py").read_bytes(), b"added")

    def test_nested_directory_fails_even_when_it_already_exists(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    Path("pkg/nested").mkdir(parents=True)
                self.assertFalse(self.apply(self.package({"pkg/nested/helper.py": b"added"})))
                self.assertFalse(Path("pkg/nested/helper.py").exists())

    def test_omission_and_delete_field_do_not_remove_old_files(self):
        self.put("obsolete.py", b"old")
        self.apply_and_reset(self.package({"helper.py": b"new"}, delete=["obsolete.py"]))
        self.assertEqual(Path("obsolete.py").read_bytes(), b"old")

    def test_size_and_hash_failures_leave_original_and_staging_file(self):
        self.put("main.py", b"old")
        for field, value in (("size", 999), ("sha256", "0" * 64)):
            with self.subTest(field=field):
                manifest = self.package({"main.py": b"new"})
                manifest["files"][0][field] = value
                self.assertFalse(self.apply(manifest))
                self.assertEqual(Path("main.py").read_bytes(), b"old")
                self.assertEqual(Path("main.py.ota").read_bytes(), b"new")
                self.machine.reset.assert_not_called()

    def test_interrupted_second_download_does_not_activate_first_file(self):
        self.put("first.py", b"old first")
        self.put("second.py", b"old second")
        manifest = self.package({"first.py": b"new first", "second.py": b"new second"})
        first = types.SimpleNamespace(status_code=200, raw=io.BytesIO(b"new first"), close=lambda: None)
        second = types.SimpleNamespace(status_code=200, raw=Mock(), close=lambda: None)
        second.raw.read.side_effect = [b"partial", OSError("simulated lost connection")]
        self.http.get.side_effect = [first, second]
        self.assertFalse(self.apply(manifest))
        self.assertEqual(Path("first.py").read_bytes(), b"old first")
        self.assertEqual(Path("second.py").read_bytes(), b"old second")
        self.assertTrue(Path("first.py.ota").exists())
        self.assertEqual(self.state.load_state()["last_error"], "download_failed")

    def test_http_404_body_is_accepted_without_hash_and_size(self):
        manifest = self.package({"main.py": b"404 page"})
        manifest["files"][0].pop("sha256")
        manifest["files"][0].pop("size")
        self.http.get.side_effect = [types.SimpleNamespace(
            status_code=404, raw=io.BytesIO(b"404 page"), close=lambda: None,
        )]
        self.apply_and_reset(manifest)
        self.assertEqual(Path("main.py").read_bytes(), b"404 page")

    def test_second_activation_failure_leaves_mixed_release(self):
        self.put("first.py", b"old first")
        self.put("second.py", b"old second")
        manifest = self.package({"first.py": b"new first", "second.py": b"new second"})

        def rename(src, dst):
            if src == "second.py.ota":
                raise OSError("simulated activation failure")
            os.rename(src, dst)

        self.fs.rename = rename
        self.assertFalse(self.apply(manifest))
        self.assertEqual(Path("first.py").read_bytes(), b"new first")
        self.assertEqual(Path("second.py").read_bytes(), b"old second")
        self.assertEqual(self.state.load_state()["last_error"], "activate_failed")
        self.machine.reset.assert_not_called()

    def test_power_cut_after_backup_has_no_boot_recovery(self):
        self.put("main.py", b"old")
        manifest = self.package({"main.py": b"new"})

        def rename(src, dst):
            os.rename(src, dst)
            if src == "main.py" and dst == "main.py.bak":
                raise PowerCut()

        self.fs.rename = rename
        with self.assertRaises(PowerCut):
            self.apply(manifest)
        self.assertEqual(self.state.load_state()["state"], "activate")
        # Run the actual boot script; this does not run main.py on the host.
        load_module("review_boot", "boot.py")
        self.assertFalse(Path("main.py").exists())
        self.assertTrue(Path("main.py.bak").exists())
        self.assertTrue(Path("main.py.ota").exists())

    def test_test_ota_1_state_blocks_date_based_release(self):
        self.state.mark_successful("test-ota-1")
        self.assertFalse(self.apply(self.package({"main.py": b"new"})))
        self.http.get.assert_not_called()

    def test_missing_state_allows_older_release_than_running_main(self):
        self.put("main.py", b'FIRMWARE_VERSION = "2026-11-09_01"')
        Path("ota_state.json").unlink()
        self.apply_and_reset(self.package({"main.py": b"old release"}, firmware_version="2025-11-21_01"))
        self.assertEqual(Path("main.py").read_bytes(), b"old release")

    def test_config_only_success_forgets_manifest_version(self):
        manifest = self.package({"config.json": b"{}"})
        self.apply_and_reset(manifest)
        # main.py calls this with its own unchanged FIRMWARE_VERSION on boot.
        self.state.mark_successful("2026-11-09_01")
        self.assertIsNone(self.state.load_state()["pending_version"])
        self.apply_and_reset(self.package({"config.json": b"{}"}))

    def test_wrong_device_type_and_invalid_python_are_accepted(self):
        self.apply_and_reset(self.package({"main.py": b"def broken("}, device_type="different-board"))
        self.assertEqual(self.state.load_state()["state"], "try_update")
        with self.assertRaises(SyntaxError):
            compile(Path("main.py").read_bytes(), "main.py", "exec")
        # Even repeating the actual boot script never restores this backup.
        load_module("review_boot_again", "boot.py")
        self.assertEqual(Path("main.py").read_bytes(), b"def broken(")

    def test_state_write_failure_does_not_stop_activation_or_reset(self):
        Path("ota_state.json").unlink()

        def rename(src, dst):
            if dst == "ota_state.json":
                raise OSError("simulated state write failure")
            os.rename(src, dst)

        self.fs.rename = rename
        self.apply_and_reset(self.package({"main.py": b"new"}))
        self.assertEqual(Path("main.py").read_bytes(), b"new")
        self.assertEqual(self.state.load_state()["state"], "idle")
        self.assertEqual(self.state.load_state()["current_version"], "unknown")

    def test_insufficient_space_aborts_before_file_download(self):
        self.fs.statvfs = lambda path: (1, 1, 1, 1)
        self.assertFalse(self.apply(self.package({"main.py": b"new"})))
        self.http.get.assert_not_called()
        self.assertEqual(self.state.load_state()["last_error"], "no_space")

    def test_malformed_file_entry_escapes_as_exception(self):
        with self.assertRaises(AttributeError):
            self.apply({"firmware_version": "2026-11-09_02", "files": ["main.py"]})
        self.assertEqual(self.state.load_state()["state"], "idle")

    def test_public_entry_downloads_manifest_before_applying_files(self):
        manifest = self.package({"helper.py": b"new"})
        file_response = self.http.get.side_effect
        self.http.get.side_effect = [types.SimpleNamespace(
            status_code=200, text=json.dumps(manifest), close=lambda: None,
        )] + list(file_response)
        with self.assertRaises(Reset):
            self.manager.start_update({"ota": {"manifest_url": "https://ota.example/release.json"}})
        self.assertEqual(self.http.get.call_args_list[0].args[0], "https://ota.example/release.json")
        self.assertEqual(Path("helper.py").read_bytes(), b"new")
        self.assertEqual(json.loads(Path("ota_manifest.json").read_text()), manifest)

    def test_manifest_http_error_aborts_without_touching_application(self):
        self.put("main.py", b"old")
        self.http.get.side_effect = None
        self.http.get.return_value = types.SimpleNamespace(status_code=404, close=lambda: None)
        self.assertFalse(self.manager.start_update())
        self.assertEqual(Path("main.py").read_bytes(), b"old")
        self.assertEqual(self.state.load_state()["last_error"], "no_manifest")

    def test_command_payload_does_not_override_manifest_url(self):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "handle_ota_cycle")
        updater = types.SimpleNamespace(start_update=Mock(return_value=False))
        namespace = {"ota_manager": updater, "led_status": Mock()}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "main.py", "exec"), namespace)
        handler = Mock()
        handler.consume_ota_request.return_value = (True, {"manifest_url": "https://ota.example/override.json"})
        config = {"ota": {"channel": "latest"}}
        namespace["handle_ota_cycle"](handler, config)
        updater.start_update.assert_called_once_with(config)

    def test_valid_command_can_be_requested_again_and_logs_its_token(self):
        maintenance = load_module("review_maintenance", "maintenance_handler.py")
        handler = maintenance.MaintenanceHandler(None, {"security": {"ota_token": "review-only"}}, None, "test", "device")
        handler.handle_command(b"test/device/cmd/ota", b'{"op":"ota","token":"wrong"}')
        self.assertEqual(handler.consume_ota_request(), (False, None))
        for _ in range(2):
            with contextlib.redirect_stdout(io.StringIO()) as log:
                handler.handle_command(b"test/device/cmd/ota", b'{"op":"ota","token":"review-only"}')
            self.assertTrue(handler.consume_ota_request()[0])
            self.assertIn("review-only", log.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
