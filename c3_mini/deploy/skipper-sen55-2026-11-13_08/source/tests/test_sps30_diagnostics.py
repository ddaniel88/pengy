"""Optional SPS30 diagnostics must expose rejected data without altering I/O."""

import ast
import json
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sensors import sps30
from sensors.manager import SensorManager


def frame(value=2, pm10=None, crc_bad=False):
    encoded = bytearray()
    for item in [value, value, value, value if pm10 is None else pm10] + [10.0] * 6:
        raw = struct.pack(">f", item)
        for offset in (0, 2):
            word = raw[offset:offset + 2]
            encoded.extend(word)
            encoded.append(sps30._crc8(word))
    if crc_bad:
        encoded[20] ^= 1
    return bytes(encoded)


class Sps30DiagnosticsTests(unittest.TestCase):
    def measure(self, frames, diagnostics=True, sensor=None):
        bus = Mock()
        bus.readfrom.side_effect = frames
        sleep = Mock()
        sensor = sensor or sps30.Sps30Sensor(bus, diagnostics=diagnostics)
        sensor.i2c = bus
        with patch.object(sps30, "time", types.SimpleNamespace(sleep=sleep)):
            result = sensor.measure_one_minute(len(frames), 2, True)
        return sensor, result, bus.mock_calls, sleep.mock_calls

    def test_default_is_off(self):
        sensor = sps30.Sps30Sensor(Mock())
        self.assertIsNone(sensor._diagnostics)
        self.assertIsNone(sensor.get_diagnostics())

    def test_factory_enables_diagnostics_only_for_explicit_true(self):
        tree = ast.parse((ROOT / "sensors/factory.py").read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        cfg = types.SimpleNamespace(I2C_ID=0, I2C_SDA=4, I2C_SCL=5, I2C_FREQ=100_000)
        bus = Mock()
        bus.scan.return_value = []
        namespace = {"Pin": lambda pin: pin, "I2C": lambda *args, **kwargs: bus,
                     "load_board_config": lambda device: cfg, "Sps30Sensor": sps30.Sps30Sensor}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "factory.py", "exec"), namespace)
        for value in (True, False, "true", None):
            with self.subTest(value=value):
                sensor = namespace["create_sensors"]({"sensors": ["sps30"],
                                                      "sps30_diagnostics": value})[0]
                self.assertEqual(sensor._diagnostics is not None, value is True)

    def test_diagnostics_preserve_result_bus_calls_and_waits(self):
        frames = [frame(2)] * 5 + [frame(100)] * 5
        _, plain, plain_io, plain_waits = self.measure(frames, diagnostics=False)
        _, traced, traced_io, traced_waits = self.measure(frames, diagnostics=True)
        self.assertEqual(plain, traced)
        self.assertEqual(plain_io, traced_io)
        self.assertEqual(plain_waits, traced_waits)
        self.assertEqual(traced["pm2_5"], 51)

    def test_trace_exposes_high_samples_excluded_by_other_field_crc(self):
        sensor, result, _, _ = self.measure([frame(2)] * 5 + [frame(100, crc_bad=True)] * 5)
        snapshot = sensor.get_diagnostics()
        self.assertEqual(result["pm2_5"], 2)
        self.assertEqual(snapshot["totals"]["crc_bad_samples"], 5)
        self.assertEqual(snapshot["last"]["accepted"], 5)
        self.assertEqual(snapshot["last"]["raw_pm"][5], [100, 100, 100, None, False])
        self.assertEqual(snapshot["last"]["pm_max"], [100, 100, 100, 2])
        self.assertEqual(snapshot["last"]["crc_bad_fields"], [0, 0, 0, 5])
        self.assertEqual(snapshot["last"]["result"], result)

    def test_range_rejection_is_visible_without_publishing_false_measurement(self):
        sensor, result, _, _ = self.measure([frame(2), frame(100, pm10=1200)])
        self.assertIsNone(result)
        snapshot = sensor.get_diagnostics()
        self.assertTrue(snapshot["last"]["range_rejected"])
        self.assertEqual(snapshot["totals"]["range_rejected_cycles"], 1)
        self.assertEqual(snapshot["last"]["raw_pm"][1], [100, 100, 100, 1200, False])

    def test_nonfinite_diagnostics_are_valid_json(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value):
                sensor, result, _, _ = self.measure([frame(value)])
                self.assertIsNone(result)
                json.dumps(sensor.get_diagnostics(), allow_nan=False)
                self.assertIsInstance(sensor.get_diagnostics()["last"]["raw_pm"][0][1], str)

    def test_read_failure_does_not_become_zero(self):
        sensor, result, _, _ = self.measure([OSError(110), frame(50)])
        self.assertEqual(result["pm2_5"], 50)
        last = sensor.get_diagnostics()["last"]
        self.assertEqual((last["read_errors"], last["last_errno"], last["last_error_type"]),
                         (1, 110, "OSError"))

    def test_start_failure_keeps_original_exception_behavior(self):
        bus = Mock()
        bus.writeto.side_effect = OSError(5)
        sensor = sps30.Sps30Sensor(bus, diagnostics=True)
        with self.assertRaises(OSError):
            sensor.measure_one_minute(10, 2, True)
        self.assertEqual(sensor.get_diagnostics()["totals"]["start_errors"], 1)
        self.assertIsNone(sensor.get_diagnostics()["last"]["result"])

    def test_trace_is_bounded_and_counters_survive_multiple_cycles(self):
        sensor, _, _, _ = self.measure([frame(5)] * 40)
        self.assertEqual(len(sensor.get_diagnostics()["last"]["raw_pm"]), 16)
        self.assertEqual(sensor.get_diagnostics()["last"]["accepted"], 40)
        self.measure([frame(10, crc_bad=True)], sensor=sensor)
        snapshot = sensor.get_diagnostics()
        self.assertEqual(snapshot["totals"]["cycles"], 2)
        self.assertEqual(snapshot["totals"]["accepted_samples"], 40)
        self.assertEqual(snapshot["totals"]["crc_bad_samples"], 1)
        self.assertEqual(len(snapshot["last"]["raw_pm"]), 1)

    def test_broken_diagnostics_do_not_interrupt_measurements(self):
        sensor = sps30.Sps30Sensor(Mock())
        sensor._diagnostics = Mock()
        for name in ("begin", "frame", "finish", "snapshot"):
            getattr(sensor._diagnostics, name).side_effect = MemoryError("diagnostic failure")
        _, result, _, _ = self.measure([frame(50)], sensor=sensor)
        self.assertEqual(result["pm2_5"], 50)
        self.assertIsNone(sensor.get_diagnostics())

    def test_manager_ignores_absent_or_failing_diagnostics(self):
        class Broken:
            def get_diagnostics(self):
                raise RuntimeError("diagnostic failure")
        sensor, _, _, _ = self.measure([frame(5)])
        manager = SensorManager([object(), Broken(), sensor])
        self.assertEqual(list(manager.get_diagnostics()), ["Sps30Sensor"])

    def test_attachment_to_existing_diag_is_best_effort(self):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "add_sensor_diagnostics")
        namespace = {}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec"), namespace)
        attach = namespace["add_sensor_diagnostics"]
        payload = {"kind": "periodic"}
        attach(payload, object())
        self.assertEqual(payload, {"kind": "periodic"})
        manager = Mock()
        manager.get_diagnostics.return_value = {"Sps30Sensor": {"last": {"accepted": 10}}}
        attach(payload, manager)
        self.assertIn("sensor_diagnostics", payload)


if __name__ == "__main__":
    unittest.main()
