"""Keep deliberately different SPS30 PM channels separate through all outputs."""
import json
from pathlib import Path
import types
import unittest
from unittest.mock import Mock, patch

from sensors.sps30 import Sps30Sensor
from sensors.manager import SensorManager
from test_pm_validation import main_functions, sc
from tools.decode_sps30_capture import decode

FIXTURE = json.loads((Path(__file__).parent/"fixtures/sps30_distinct_channels.json").read_text())


class ChannelMappingTests(unittest.TestCase):
    def setUp(self):
        self.raw = bytes.fromhex(FIXTURE["raw_hex"])
        self.bus = Mock()
        self.bus.readfrom.return_value = self.raw
        self.sensor = Sps30Sensor(self.bus)
        self.sensor._started = True
        self.ns = main_functions()
        p = patch("sensors.sps30.time", types.SimpleNamespace(sleep=lambda sec: None))
        p.start()
        self.addCleanup(p.stop)

    def test_distinct_wire_fields_match_independent_decoder(self):
        self.assertEqual(decode(self.raw)["decoded"], FIXTURE["decoded"])
        self.assertEqual(self.sensor._parse_10_floats(self.raw), FIXTURE["decoded"])
        self.assertNotEqual(self.raw[6:12], self.raw[18:24])

    def test_distinct_channels_survive_sampling_minute_aggregate_and_sc(self):
        manager = SensorManager([self.sensor])
        external = Mock()
        minute, pm25, pm10 = self.ns["perform_minute_sampling"](
            manager, 10, True, "test", [], {}, external, 42)
        self.assertEqual(minute["data"], FIXTURE["pm"])
        self.assertEqual((pm25, pm10), (12.5, 50))
        external.send_all.assert_called_once_with(FIXTURE["pm"])
        agg = self.ns["calculate_aggregated"]([minute["data"], minute["data"]], 2)
        self.assertEqual(agg["data"], FIXTURE["pm"])
        sums, counts = {}, {}
        self.ns["sc_accumulate"](sums, counts, minute["data"])
        avg = self.ns["sc_build_avg"](sums, counts)
        self.assertEqual(avg, {"pm1":1.25,"pm25":12.5,"pm4":25,"pm10":50})
        uploader = sc.SensorCommunityUploader({"external":{"sensor_community":{"enabled":True}}}, {})
        uploader._post_json = Mock(return_value=True)
        self.assertTrue(uploader._send_pm(avg))
        values = uploader._post_json.call_args.args[0]["sensordatavalues"]
        mapped = {v["value_type"]:float(v["value"]) for v in values}
        self.assertEqual(mapped, {"P0":1.25,"P2":12.5,"P4":25,"P1":50})

    def test_pm25_crc_failure_cannot_replace_or_alias_pm10(self):
        raw = bytearray(self.raw)
        raw[8] ^= 1
        values = self.sensor._parse_10_floats(raw)
        self.assertIsNone(values[1])
        self.assertEqual(values[3], 50)
        self.assertEqual(values[0], 1.25)


if __name__ == "__main__":
    unittest.main()
