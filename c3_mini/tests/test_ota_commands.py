"""Correlated OTA receipts, pinned manifests and recovery boundary regressions."""
import ast
import contextlib
import hashlib
import io
import json
from pathlib import Path
import types
import unittest
from unittest.mock import Mock, patch
import test_ota_recovery as recovery_tests
Reset, load = recovery_tests.Reset, recovery_tests.load

ROOT = Path(__file__).resolve().parents[1]


class CommandTests(unittest.TestCase):
    def setUp(self):
        p = patch.dict("sys.modules",{"ujson":json,"machine":types.SimpleNamespace()})
        p.start(); self.addCleanup(p.stop)
        self.module = load("maintenance_command_test","maintenance_handler.py")
        self.config = {"security":{"ota_enabled":True,"ota_token":"unit-private-token","require_secure_ota":True}}
        self.handler = self.module.MaintenanceHandler(None,self.config,None,"test","target")

    def send(self, **updates):
        data = {"op":"ota","token":"unit-private-token","request_id":"job-1"}
        data.update(updates)
        self.handler.handle_command(b"test/target/cmd",json.dumps(data).encode())

    def test_acceptance_has_id_and_never_retains_token(self):
        self.send()
        self.assertEqual(self.handler.consume_ota_status(),{"request_id":"job-1","status":"accepted"})
        yes, payload = self.handler.consume_ota_request()
        self.assertTrue(yes)
        self.assertEqual(payload,{"request_id":"job-1"})
        self.assertTrue(self.handler.ota_active)

    def test_retained_and_wrong_auth_cannot_enqueue(self):
        self.handler.handle_command(b"x",b'{"op":"ota","request_id":"old","token":"unit-private-token"}',True)
        self.assertFalse(self.handler.ota_requested)
        self.assertEqual(self.handler.consume_ota_status()["reason"],"retained_command")
        self.send(token="wrong")
        self.assertFalse(self.handler.ota_requested)
        self.assertEqual(self.handler.consume_ota_status()["reason"],"unauthorized")

    def test_pinned_override_requires_target_url_and_hash(self):
        self.send(manifest_url="https://example/manifest")
        self.assertFalse(self.handler.ota_requested)
        self.send(device="wrong",manifest_url="https://example/manifest",manifest_sha256="a"*64)
        self.assertFalse(self.handler.ota_requested)
        self.send(device="target",manifest_url="http://example/manifest",manifest_sha256="a"*64)
        self.assertFalse(self.handler.ota_requested)
        self.send(device="target",manifest_url="https://example/manifest",manifest_sha256="a"*64)
        self.assertTrue(self.handler.ota_requested)
        _, payload = self.handler.consume_ota_request()
        self.assertEqual(payload["manifest_sha256"],"a"*64)
        self.assertNotIn("token",payload)

    def test_pending_and_active_cannot_be_overwritten(self):
        self.send()
        self.send(request_id="second")
        self.assertEqual(self.handler._ota_payload["request_id"],"job-1")
        self.handler.consume_ota_request()
        self.send(request_id="third")
        self.assertFalse(self.handler.ota_requested)
        self.assertEqual(self.handler.ota_status[-1]["reason"],"request_pending")

    def test_bad_id_is_ignored_and_receipts_are_bounded(self):
        self.send(request_id="not valid")
        self.assertEqual(self.handler.ota_status,[])
        for i in range(20): self.send(token="wrong",request_id="reject-"+str(i))
        self.assertEqual(len(self.handler.ota_status),4)
        self.assertNotIn("unit-private-token",json.dumps(self.handler.ota_status))

    def test_legacy_command_still_uses_config_without_override(self):
        self.send(request_id=None)
        self.assertEqual(self.handler.consume_ota_request(),(True,{"request_id":"legacy-1"}))


class PinAndRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = recovery_tests.OtaDownloadTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.manager = self.fixture.manager
        self.http = self.fixture.http
        self.state = self.manager.ota_state
        self.events = []
        self.manifest = self.fixture.manifest()
        self.raw = json.dumps(self.manifest).encode()

    def setup_http(self, close_error=False):
        def close():
            if close_error: raise OSError("close failed")
        self.http.get = Mock(side_effect=lambda url,**kw: types.SimpleNamespace(
            status_code=200, raw=io.BytesIO(self.raw if url.endswith("manifest") else b"# new firmware\n"),close=close))

    def request(self, digest=None):
        return {"request_id":"unit-ota","manifest_url":"https://chosen/manifest",
                "manifest_sha256":digest or hashlib.sha256(self.raw).hexdigest()}

    def run_update(self, request, callback=None):
        return self.manager.start_update({"ota":{"manifest_url":"https://shared/manifest"}},
            request=request,on_status=callback or (lambda status,details:self.events.append((status,details))))

    def test_wrong_pin_aborts_before_manifest_save_or_file_download(self):
        self.setup_http()
        self.assertFalse(self.run_update(self.request("0"*64)))
        self.assertEqual(self.http.get.call_count,1)
        self.assertFalse(Path("ota_manifest.json").exists())
        self.assertFalse(Path("main.py").exists())
        self.assertEqual(self.state.load_state()["last_error"],"manifest_hash_mismatch")

    def test_override_and_request_id_survive_successful_activation(self):
        self.setup_http()
        with self.assertRaises(Reset): self.run_update(self.request())
        self.assertEqual(self.http.get.call_args_list[0].args[0],"https://chosen/manifest")
        self.assertEqual(self.state.load_state()["request_id"],"unit-ota")
        self.assertEqual([x[0] for x in self.events],["starting","manifest_validated","downloading","activating","rebooting"])
        self.assertIsNone(self.manager._feed)
        self.assertIsNone(self.manager._status)
        self.assertTrue(self.fixture.recovery.pending())

    def test_telemetry_exception_does_not_abort_verified_update(self):
        self.setup_http()
        def broken(*args): raise OSError("MQTT down")
        with self.assertRaises(Reset): self.run_update(self.request(),broken)
        self.assertEqual(Path("main.py").read_bytes(),b"# new firmware\n")

    def test_http_close_failure_does_not_mask_valid_body(self):
        self.setup_http(close_error=True)
        with self.assertRaises(Reset): self.run_update(self.request())
        self.assertTrue(self.fixture.recovery.pending())

    def test_legacy_boot_scripts_cannot_bypass_transaction(self):
        for name in self.manager.LEGACY_UPDATES:
            candidate = json.loads(self.raw)
            candidate["files"][0]["path"] = name
            with self.assertRaises(ValueError): self.manager._validate_manifest(candidate)
        Path("update_setup.py").write_bytes(b"# pending unjournaled boot write")
        self.assertFalse(self.manager._do_update_with_manifest(self.manifest))
        self.assertEqual(self.state.load_state()["last_error"],"legacy_update_pending")
        self.assertFalse(Path("main.py.ota").exists())

    def test_malformed_manifest_entry_is_rejected(self):
        self.manifest["files"] = ["main.py"]
        with self.assertRaises(ValueError): self.manager._validate_manifest(self.manifest)

    def test_second_command_during_trial_preserves_original_request_id(self):
        self.setup_http()
        self.state.set_request("original-trial")
        self.fixture.recovery.activate(self.fixture.staged())
        self.assertFalse(self.run_update(self.request()))
        self.assertEqual(self.http.get.call_count,0)
        self.assertEqual(self.state.load_state()["request_id"],"original-trial")
        self.assertEqual(self.events,[("failed",{"reason":"transaction_pending"})])

    def test_real_trial_confirmation_replaces_kowalski_legacy_test_version(self):
        self.state.set_state("idle",current_version="test-ota-1")
        manifest = self.fixture.staged()
        manifest["firmware_version"] = "2026-11-13_04"
        self.fixture.recovery.activate(manifest)
        self.fixture.recovery.boot_check()
        tree = ast.parse((ROOT/"main.py").read_text(encoding="utf-8"))
        function = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="check_ota_trial")
        ns = {"time":types.SimpleNamespace(ticks_ms=lambda:30000,ticks_diff=lambda a,b:a-b),
              "ota_state":self.state,"ota_recovery":self.fixture.recovery,
              "machine":self.fixture.machine,"FIRMWARE_VERSION":"2026-11-13_04"}
        exec(compile(ast.Module(body=[function],type_ignores=[]),"main.py","exec"),ns)
        self.assertTrue(ns["check_ota_trial"]({"subscribed":True,"last_diag_ok":True},0))
        self.assertEqual(self.state.load_state()["current_version"],"2026-11-13_04")
        self.assertFalse(self.fixture.recovery.pending())


class MainStatusTests(unittest.TestCase):
    def setUp(self):
        output = contextlib.redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__,None,None,None)

    def namespace(self):
        tree = ast.parse((ROOT/"main.py").read_text(encoding="utf-8"))
        names = {"publish_ota_status","handle_ota_cycle"}
        nodes = [n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        ns = {"ujson":json,"FIRMWARE_VERSION":"2026-11-13_02","wdt_feed":Mock(),
              "led_status":Mock(),"_mqtt_publish_entry":Mock(return_value=(None,True,False,False)),
              "_ensure_ota_subscribed":Mock(),
              "ota_manager":types.SimpleNamespace(start_update=Mock(return_value=False))}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),"main.py","exec"),ns)
        return ns

    def test_status_is_separate_unretained_without_offline_buffer(self):
        ns = self.namespace()
        slot = {"client":object(),"cfg":{"base_topic":"test"}}
        self.assertTrue(ns["publish_ota_status"](slot,"target",{"status":"accepted","request_id":"one"}))
        call = ns["_mqtt_publish_entry"].call_args
        self.assertEqual(call.args[2],"test/target/ota_status")
        self.assertEqual(call.kwargs,{"retain":False,"msg_type":"ota_status","from_flush":True})
        self.assertFalse(ns["publish_ota_status"]({"client":None},"target",{}))

    def test_receipt_precedes_update_and_failure_clears_busy(self):
        ns = self.namespace()
        handler = Mock()
        handler.consume_ota_status.side_effect = [{"request_id":"one","status":"accepted"},None]
        handler.consume_ota_request.return_value = (True,{"request_id":"one"})
        slot = {"client":object(),"cfg":{"base_topic":"test"}}
        ns["ota_manager"].start_update.side_effect = lambda *a,**kw: (self.assertTrue(ns["_mqtt_publish_entry"].called) or False)
        ns["handle_ota_cycle"](handler,{},ota_slot=slot,uid="target")
        self.assertFalse(handler.ota_active)

    def test_status_reconnect_restores_command_subscription(self):
        ns = self.namespace()
        ns["_mqtt_publish_entry"].return_value = (None,True,False,True)
        maintenance = types.SimpleNamespace(config={"test":1},sensor_manager=object())
        slot = {"client":object(),"cfg":{"base_topic":"test"},"maintenance":maintenance}
        self.assertTrue(ns["publish_ota_status"](slot,"target",{"status":"starting"}))
        ns["_ensure_ota_subscribed"].assert_called_once_with(slot,maintenance.config,maintenance.sensor_manager,"target")


if __name__ == "__main__": unittest.main()
