"""Wire evidence, independent decoding, unchanged policy, bounded reporting."""
import ast
import json
from pathlib import Path
import struct
import types
import unittest
from unittest.mock import Mock, patch
from sensors import sps30, sps30_capture as capture
from tools.decode_sps30_capture import decode, crc_word, check_report
from test_pm_validation import main_functions

ROOT = Path(__file__).resolve().parents[1]


class Clock:
    now = 0
    def ticks_ms(self): return self.now
    def ticks_diff(self, a, b): return a-b
    def time(self): return self.now / 1000
    def sleep(self, sec): self.now += int(sec * 1000)


def wire(values):
    # Host reference encoder uses independent polynomial CRC, not the driver.
    result = bytearray()
    for value in values:
        data = struct.pack(">f", value)
        for i in (0, 2):
            word = data[i:i+2]
            result.extend(word + bytes([crc_word(word)]))
    return result


class Bus:
    def __init__(self, frames):
        self.frames = iter(frames)
        self.commands = []
        self.ready = b"\x00\x01\xb0"
    def writeto(self, addr, data): self.commands.append(bytes(data))
    def readfrom(self, addr, length):
        if length == 3:
            if isinstance(self.ready, Exception): raise self.ready
            return self.ready
        value = next(self.frames)
        if isinstance(value, Exception): raise value
        return value


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        for module in (sps30, capture):
            p = patch.object(module, "time", self.clock)
            p.start()
            self.addCleanup(p.stop)
        self.capture = capture.Sps30Capture()

    def measure(self, frames, bus=None, enabled=True, sensor=None):
        bus = bus or Bus(frames)
        sensor = sensor or sps30.Sps30Sensor(bus)
        sensor.capture = self.capture if enabled else None
        result = sensor.measure_one_minute(len(frames), 2, True)
        if enabled:
            self.capture.output({"ts": 42, "data": result or {"temperature": 20}})
        return result, bus, sensor

    def report(self):
        return self.capture.take_due()

    def test_reference_crc_and_field_offsets(self):
        self.assertEqual(crc_word(bytes.fromhex("beef")), 0x92)
        values = [1, 909, 1000, 12000, 100, 200, 300, 400, 500, .625]
        raw = wire(values)
        self.assertEqual(decode(raw)["decoded"], values)
        self.assertEqual(sps30.Sps30Sensor(None)._parse_10_floats(raw), values)
        bus = Bus([])
        sps30.Sps30Sensor(bus)._start_measurement()
        self.assertEqual(bus.commands, [bytes.fromhex("00100300ac")])

    def test_raw_copy_precedes_parser_and_survives_buffer_mutation(self):
        raw = wire([12000] * 4 + [55] * 5 + [.5])
        bus = Bus([raw])
        sensor = sps30.Sps30Sensor(bus)
        original = sensor._parse_10_floats
        def parse(data):
            raw[:] = bytes(60)
            return original(data)
        sensor._parse_10_floats = parse
        result, _, _ = self.measure([raw], bus, sensor=sensor)
        report = self.report()
        self.assertIsNone(result)
        self.assertEqual(report["cycle"]["examples"][0]["decoded"][1], 12000)
        self.assertEqual(check_report(report)["errors"], [])

    def test_capture_preserves_pm_math_and_existing_waits(self):
        frames = [wire([n]*10) for n in [1, 3, 4, 8, 909]]
        plain, plain_bus, _ = self.measure(frames, enabled=False)
        self.clock.now = 0
        traced, bus, _ = self.measure(frames)
        self.assertEqual(plain, traced)
        self.assertEqual(traced["pm2_5"], 5)
        self.assertEqual([c for c in bus.commands if c != b"\x02\x02"], plain_bus.commands)
        self.assertEqual(self.clock.now, 11000)
        self.assertEqual(check_report(self.report())["errors"], [])

    def test_invalid_rejects_entire_cycle_and_next_cycle_is_fresh(self):
        for bad in (12000, -1, float("nan"), float("inf")):
            result, _, sensor = self.measure([wire([4]*10), wire([bad]*4 + [3]*6)])
            self.assertIsNone(result)
            self.assertTrue(self.capture.pending["range_rejected"])
            self.assertEqual(self.capture.pending["minute_pm"], {})
            self.assertEqual(check_report({"format":"float32_be_0x03", "cycle":self.capture.pending})["errors"], [])
            sensor.i2c = Bus([wire([0]*10), wire([1000]*10)])
            result, _, _ = self.measure([None]*2, sensor=sensor)
            self.assertEqual(result["pm2_5"], 500)
            # Remove retained evidence between independent cases.
            self.capture = capture.Sps30Capture()

    def test_crc_partial_short_and_read_errors_are_separate(self):
        bad_pm = wire([4]*10); bad_pm[2] ^= 1
        bad_number = wire([5]*10); bad_number[26] ^= 1
        result, _, _ = self.measure([bad_pm, bad_number, wire([9]*10)[:30], OSError(5)])
        self.assertEqual(result["pm1"], 5)  # ancillary CRC does not change PM policy
        self.assertEqual(self.capture.totals["crc"], 2)
        self.assertEqual(self.capture.totals["read_errors"], 2)
        self.assertEqual(self.capture.totals["valid"], 1)
        self.assertTrue(any(e["length"] == 30 for e in self.capture.pending["examples"]))
        self.assertEqual(check_report(self.report())["errors"], [])

    def test_data_ready_false_or_error_is_observational(self):
        for ready in (b"\x00\x00\x81", OSError(5), b"\x00\x01\x00", b"\x00"):
            bus = Bus([wire([3]*10)]); bus.ready = ready
            result, _, _ = self.measure([None], bus=bus)
            self.assertEqual(result["pm1"], 3)
        self.assertEqual(self.capture.totals["no_new_data"], 1)
        self.assertEqual(self.capture.totals["ready_errors"], 3)

    def test_bounds_priority_and_rate_limits_continue_after_normalization(self):
        self.measure([wire([3]*10)]*30)
        report = self.report()
        self.assertEqual(len(report["cycle"]["examples"]), 3)
        self.assertEqual(len(report["cycle"]["trace"]), 16)
        self.assertTrue(report["cycle"]["trace_truncated"])
        self.measure([wire([3]*10)])
        self.assertIsNone(self.report())
        self.measure([wire([12000]*10)])
        self.clock.now += 60000
        self.assertIsNotNone(self.report())  # rejected sample bypasses normal 10 minute gate
        self.measure([wire([3]*10)])
        self.clock.now += 600000
        self.assertIsNotNone(self.report())

    def test_reinitialization_shares_evidence_and_counters_only_for_target_uid(self):
        with patch.object(capture, "_capture", None):
            a = capture.for_device("pengy-wifi-kowalski-a9a4")
            a.totals["reads"] = 123
            self.assertIs(a, capture.for_device("pengy-wifi-kowalski-a9a4"))
            self.assertEqual(capture.for_device("pengy-wifi-kowalski-a9a4").totals["reads"], 123)
            self.assertIsNone(capture.for_device("pengy-wifi-rico-3e42"))

    def test_publisher_uses_raw_topic_no_retain_no_offline_buffer(self):
        tree = ast.parse((ROOT/"main.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "publish_sps30_capture")
        publish = Mock(return_value=(None, False, True, False))
        ns = {"ujson": json, "FIRMWARE_VERSION":"test", "wdt_feed":lambda w: None, "_mqtt_publish_entry":publish}
        exec(compile(ast.Module(body=[node], type_ignores=[]), "main.py", "exec"), ns)
        self.measure([wire([12000]*10)])
        manager = types.SimpleNamespace(sensors=[types.SimpleNamespace(capture=self.capture)])
        slot = {"client":object(),"subscribed":True,"cfg":{"base_topic":"test"}}
        ns["publish_sps30_capture"](manager, slot, "kowalski")
        self.assertEqual(publish.call_args.args[2], "test/kowalski/sps30_raw")
        self.assertEqual(publish.call_args.kwargs, {"retain":False,"msg_type":"sps30_raw","from_flush":True})
        self.assertEqual(self.capture.totals["publish_failed"], 1)
        ns["publish_sps30_capture"](manager, slot, "kowalski")
        self.assertEqual(publish.call_count, 1)


class AccumulatorTests(unittest.TestCase):
    def test_missing_pm_does_not_reuse_previous_minute_and_reset_clears_both_maps(self):
        ns = main_functions()
        tree = ast.parse((ROOT/"main.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "sc_reset")
        exec(compile(ast.Module(body=[node], type_ignores=[]), "main.py", "exec"), ns)
        sums, counts = {}, {}
        ns["sc_accumulate"](sums, counts, {"pm2_5": 909, "temperature": 20})
        ns["sc_accumulate"](sums, counts, {"temperature": 22})
        self.assertEqual(ns["sc_build_avg"](sums, counts), {"pm25": 909, "temperature": 21})
        ns["sc_reset"](sums, counts)
        self.assertEqual((sums, counts), ({}, {}))
        ns["sc_accumulate"](sums, counts, {"temperature": 24})
        self.assertEqual(ns["sc_build_avg"](sums, counts), {"temperature": 24})
        self.assertEqual(ns["calculate_aggregated"]([{"pm2_5":909}, {"temperature":20}],2)["data"],
                         {"pm2_5":909, "temperature":20})
        self.assertEqual(ns["calculate_aggregated"]([{"temperature":20}],1)["data"], {"temperature":20})


if __name__ == "__main__":
    unittest.main()
