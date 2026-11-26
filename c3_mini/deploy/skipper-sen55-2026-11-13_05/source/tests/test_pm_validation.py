"""PM policy tests across sampling, averages, both outputs and old buffers."""

import ast
import binascii
import json
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sensors import pm_validation as pm
from sensors import sps30

with patch.dict(sys.modules, {"ujson": json, "urequests": types.ModuleType("urequests"),
                             "machine": types.ModuleType("machine"), "ubinascii": binascii}):
    from uploader import sensor_community as sc
    from net import mqtt_client as mqtt
    import offline_buffer


def encoded(data):
    return json.dumps({"device": "test", "ts": 1, "data": data})


def main_functions():
    # Load actual functions without running main.py's hardware initialization.
    names = {"perform_minute_sampling", "calculate_aggregated", "_sc_pick",
             "sc_accumulate", "sc_build_avg"}
    tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {
        "sanitize_pm": pm.sanitize_pm, "first_value": pm.first_value,
        "PM25_KEYS": pm.PM25_KEYS, "PM10_KEYS": pm.PM10_KEYS,
        "aqi_utils": types.SimpleNamespace(get_aqi_level=lambda **kwargs: 0),
        "led_status": types.SimpleNamespace(set_aqi_level=lambda level: None),
        "ensure_time_synced": lambda **kwargs: None,
        "time": types.SimpleNamespace(time=lambda: 1), "UNIX_EPOCH_OFFSET": 946684800,
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "main.py", "exec"), namespace)
    return namespace


class PmTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(sys.modules, {"ujson": json})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.main = main_functions()

    def test_every_alias_rejects_entire_pm_group_and_preserves_meteo(self):
        for key in pm.PM_KEYS:
            for value in (-0.1, 1000.1, float("nan"), float("inf"), -float("inf"), "12", True):
                with self.subTest(key=key, value=value):
                    data = {"pm1": 1, "pm10": 10, key: value, "temperature": 21}
                    clean = pm.sanitize_pm(data)
                    self.assertEqual(clean, {"temperature": 21})
                    self.assertIn(key, data)  # no mutation of caller's measurement

    def test_zero_and_maximum_are_valid(self):
        data = {"pm1": 0.0, "pm2_5": 0.0, "pm4": 1000.0, "pm10": 1000}
        self.assertIs(pm.sanitize_pm(data), data)
        self.assertEqual(pm.first_value(data, pm.PM25_KEYS), 0.0)

    def test_encoded_invalid_pm_only_message_is_dropped(self):
        self.assertIsNone(pm.sanitize_pm_message(encoded({"pm10": 12000})))
        self.assertIsNone(pm.sanitize_pm_message("not json"))

    def test_sampling_zero_is_not_a_missing_sensor(self):
        manager = Mock()
        manager.measure_minute_all.return_value = {"pm2_5": 0.0, "pm10": 0.0}
        manager.get_supported_fields.return_value = ["pm2_5", "pm10"]
        payload, pm25, pm10 = self.main["perform_minute_sampling"](
            manager, 10, True, "test", [], {}, Mock(), 1)
        self.assertEqual((pm25, pm10), (0.0, 0.0))
        self.assertEqual(payload["data"], {"pm2_5": 0.0, "pm10": 0.0})

    def test_sampling_removes_invalid_group_before_external_upload(self):
        manager = Mock()
        manager.measure_minute_all.return_value = {"pm2_5": 10, "pm10": 12000, "temperature": 21}
        manager.get_supported_fields.return_value = ["pm2_5", "pm10", "temperature"]
        external = Mock()
        payload, pm25, pm10 = self.main["perform_minute_sampling"](
            manager, 10, True, "test", [], {}, external, 1)
        self.assertEqual(payload["data"], {"temperature": 21})
        self.assertEqual((pm25, pm10), (None, None))
        external.send_all.assert_called_once_with({"temperature": 21})

    def test_mqtt_average_does_not_hide_outlier(self):
        avg = self.main["calculate_aggregated"]([
            {"pm2_5": 10, "temperature": 20},
            {"pm2_5": 1500, "temperature": 22},
        ], 2)
        self.assertEqual(avg["data"], {"pm2_5": 10, "temperature": 21})
        self.assertIsNone(self.main["calculate_aggregated"]([{"pm10": 12000}], 1))

    def test_sc_average_excludes_whole_invalid_group_and_keeps_zero(self):
        sums, counts = {}, {}
        self.main["sc_accumulate"](sums, counts, {"pm2_5": 0.0, "pm10": 0.0})
        self.main["sc_accumulate"](sums, counts, {"pm2_5": 10, "pm10": 12000, "temperature": 21})
        self.assertEqual(self.main["sc_build_avg"](sums, counts),
                         {"pm25": 0.0, "pm10": 0.0, "temperature": 21.0})

    def test_sc_skips_invalid_pm_post_but_sends_meteo(self):
        uploader = sc.SensorCommunityUploader({"external": {"sensor_community": {"enabled": True}}}, {})
        uploader._post_json = Mock(return_value=True)
        self.assertTrue(uploader._send_both({"pm1": 10, "pm10": 12000, "temperature": 21}))
        self.assertEqual(uploader._post_json.call_count, 1)
        self.assertEqual(uploader._post_json.call_args.kwargs["x_pin"], "11")

    def test_sc_sends_zero_and_1000(self):
        uploader = sc.SensorCommunityUploader({"external": {"sensor_community": {"enabled": True}}}, {})
        uploader._post_json = Mock(return_value=True)
        self.assertTrue(uploader._send_pm({"pm1": 0.0, "pm2_5": 0.0, "pm4": 1000, "pm10": 1000}))
        values = uploader._post_json.call_args.args[0]["sensordatavalues"]
        self.assertEqual([float(v["value"]) for v in values], [0, 0, 1000, 1000])

    def test_mqtt_boundary_scrubs_mixed_message(self):
        client = Mock()
        client.sock = None
        with patch.object(mqtt, "socket", types.SimpleNamespace(setdefaulttimeout=lambda value: None)):
            _, ok, _, _ = mqtt.publish(client, {}, b"test/minute",
                                      encoded({"pm1": 10, "pm10": 12000, "humidity": 40}))
        self.assertTrue(ok)
        self.assertEqual(json.loads(client.publish.call_args.args[1])["data"], {"humidity": 40})

    def test_mqtt_does_not_connect_for_invalid_pm_only(self):
        with patch.object(mqtt, "connect_mqtt") as connect:
            self.assertEqual(mqtt.publish(None, {}, b"test/agg", encoded({"pm10": 12000}),
                                          message_type="agg"), (None, False, False, False))
        connect.assert_not_called()

    def test_file_buffer_purges_bad_pm_and_keeps_cleaned_failed_message(self):
        items = [
            {"type": "agg", "payload": encoded({"pm10": 12000})},
            {"type": "agg", "payload": encoded({"pm1": 10, "pm10": 12000, "pressure": 1000})},
        ]
        fake_time = types.SimpleNamespace(ticks_ms=lambda: 0, ticks_diff=lambda a, b: 0, sleep_ms=lambda ms: None)
        publish = Mock(return_value=(None, False, True, False))
        with patch.object(offline_buffer, "_load_all", return_value=items), \
             patch.object(offline_buffer, "_rewrite") as rewrite, patch.object(offline_buffer, "time", fake_time):
            offline_buffer.flush_buffer(None, {}, publish)
        self.assertEqual(publish.call_count, 1)
        self.assertEqual(json.loads(publish.call_args.args[3])["data"], {"pressure": 1000})
        remaining = rewrite.call_args.args[0]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(json.loads(remaining[0]["payload"])["data"], {"pressure": 1000})


def sps_frame(values):
    raw = bytearray()
    for value in values:
        packed = struct.pack(">f", value)
        for offset in (0, 2):
            word = packed[offset:offset + 2]
            raw.extend(word)
            raw.append(sps30._crc8(word))
    return bytes(raw)


class Sps30PolicyTests(unittest.TestCase):
    def measure(self, frames):
        bus = Mock()
        bus.readfrom.side_effect = frames
        fake_time = types.SimpleNamespace(sleep=lambda seconds: None)
        with patch.object(sps30, "time", fake_time):
            return sps30.Sps30Sensor(bus).measure_one_minute(len(frames), 0, True)

    def test_single_bad_sample_invalidates_cycle_before_trimming(self):
        for value in (12000, -1, float("nan"), float("inf")):
            with self.subTest(value=value):
                bad = [10.0] * 10
                bad[3] = value
                self.assertIsNone(self.measure([sps_frame([10.0] * 10), sps_frame(bad),
                                                sps_frame([10.0] * 10)]))

    def test_valid_boundaries_survive_sampling(self):
        for value in (0, 1000):
            with self.subTest(value=value):
                self.assertEqual(self.measure([sps_frame([value] * 10)]),
                                 {"pm1": value, "pm2_5": value, "pm4": value, "pm10": value})

    def test_corrupt_crc_is_not_replaced_with_zero(self):
        self.assertIsNone(self.measure([bytes(60)]))


if __name__ == "__main__":
    unittest.main()
