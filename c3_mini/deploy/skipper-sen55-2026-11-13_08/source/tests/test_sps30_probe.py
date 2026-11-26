"""Protocol simulations, bounded diagnostics and intervention ordering."""
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from sensors import sps30
from sensors import sps30_probe as probe_module
from sensors.sps30_probe import Sps30Probe
from test_sps30_diagnostics import frame


class Clock:
    now = 0

    def ticks_ms(self):
        return self.now

    @staticmethod
    def ticks_add(a, b):
        return a + b

    @staticmethod
    def ticks_diff(a, b):
        return a - b


def words(data):
    return b"".join(data[i:i+2] + bytes([sps30._crc8(data[i:i+2])])
                    for i in range(0, len(data), 2))


class Bus:
    def __init__(self, version=(2, 2), status=0, frames=None, absent=False, ready=True):
        self.version = version
        self.status = status
        self.frames = frames or [frame(2)] * 10
        self.commands = []
        self.absent = absent
        self.ready = ready

    def writeto(self, addr, data):
        self.commands.append(bytes(data))
        if self.absent:
            raise OSError(19)

    def readfrom(self, addr, length):
        cmd = self.commands[-1]
        if cmd == b"\xd1\x00":
            return words(bytes(self.version))
        if cmd == b"\xd0\x02":
            return words(b"00080000")
        if cmd == b"\xd0\x33":
            return words(b"test-serial" + b"\x00" * 21)
        if cmd == b"\xd2\x06":
            return words(self.status.to_bytes(4, "big"))
        if cmd == b"\x80\x04":
            return words((604800).to_bytes(4, "big"))
        if cmd == b"\x02\x02":
            return words(bytes([0, int(self.ready)]))
        return self.frames.pop(0)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.clock.now = 0
        self.patch = patch.object(probe_module, "time", self.clock)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def run_probe(self, bus, started=True):
        sensor = sps30.Sps30Sensor(bus)
        sensor._started = started
        probe = Sps30Probe(sensor, "test")
        sensor.probe = probe
        self.drain(probe)
        return sensor, probe

    def drain(self, probe):
        for _ in range(650):
            probe.tick()
            if not probe.active:
                return
            self.clock.now += 300
        self.fail("Probe did not finish within bounded ticks")

    def test_known_status_bits_and_crc(self):
        sensor = sps30.Sps30Sensor(Bus(status=(1 << 21) | 32 | 16 | 256))
        self.assertEqual(sensor.read_status(), {"raw": 2097456,
                         "fan_speed": True, "laser": True, "fan": True})
        sensor.i2c.readfrom = lambda *_: b"\x00\x01\x00"
        with self.assertRaises(ValueError):
            sensor.data_ready()

    def test_baseline_does_not_reset_stop_or_clean_and_matches_normal_average(self):
        frames = [frame(2)] * 5 + [frame(100)] * 5
        bus = Bus(frames=list(frames))
        sensor, probe = self.run_probe(bus)
        self.assertEqual(probe.report["samples"]["result"]["pm2_5"], 51)
        self.assertEqual(probe.report["ready"], {"yes": 10, "no": 0, "errors": 0})
        self.assertEqual(len(probe.report["raw_all"]), 10)
        self.assertNotIn(b"\xd3\x04", bus.commands)
        self.assertNotIn(b"\x01\x04", bus.commands)
        self.assertNotIn(b"\x56\x07", bus.commands)
        self.assertFalse(any(cmd.startswith(b"\x00\x10") for cmd in bus.commands))
        normal = sps30.Sps30Sensor(Bus(frames=frames))
        normal._started = True
        with patch.object(sps30.time, "sleep"):
            result = normal.measure_one_minute(10, 2, True)
        self.assertEqual(result, probe.report["samples"]["result"])

    def test_old_sensor_skips_unsupported_status(self):
        _, probe = self.run_probe(Bus(version=(2, 1)))
        self.assertEqual(probe.report["info"]["status_before"], {"unsupported": True})
        self.assertNotIn(b"\xd2\x06", probe.sensor.i2c.commands)

    def test_absence_and_not_ready_never_become_clean_air(self):
        for bus in (Bus(absent=True), Bus(ready=False)):
            _, probe = self.run_probe(bus, started=False if bus.absent else True)
            self.assertIsNone(probe.report["samples"]["result"])
            self.assertLessEqual(probe.attempts, 20)
            self.assertLessEqual(len(probe.report["raw_all"]), 10)
            json.dumps(probe.report, allow_nan=False)

    def test_crc_selection_and_nonfinite_group_rejection_visible(self):
        _, probe = self.run_probe(Bus(frames=[frame(2)] * 5 + [frame(100, crc_bad=True)] * 5))
        self.assertEqual(probe.report["samples"]["crc_bad"], 5)
        self.assertEqual(probe.report["samples"]["result"]["pm2_5"], 2)
        _, probe = self.run_probe(Bus(frames=[frame(float("nan"))] + [frame(2)] * 9))
        self.assertIsNone(probe.report["samples"]["result"])
        json.dumps(probe.report, allow_nan=False)

    def test_interventions_require_delivered_reports_and_are_one_shot(self):
        sensor, probe = self.run_probe(Bus())
        self.assertFalse(probe.command("restart", "test"))
        probe.delivered()
        sensor.i2c.frames = [frame(3)] * 10
        self.assertFalse(probe.command("reset", "test"))
        self.assertTrue(probe.command("restart", "test"))
        self.drain(probe)
        self.assertIn(b"\x01\x04", sensor.i2c.commands)
        self.assertFalse(probe.command("reset", "test"))
        probe.delivered()
        sensor.i2c.frames = [frame(3)] * 10
        self.assertTrue(probe.command("reset", "test"))
        self.drain(probe)
        self.assertEqual(sensor.i2c.commands.count(b"\xd3\x04"), 1)
        probe.delivered()
        self.assertFalse(probe.command("reset", "test"))
        self.assertFalse(probe.command("restart", "test"))

    def test_cancel_and_deadline_restore_normal_measurement(self):
        sensor = sps30.Sps30Sensor(Bus())
        probe = Sps30Probe(sensor, "test")
        sensor.probe = probe
        self.assertIsNone(sensor.measure_one_minute())
        self.assertTrue(probe.command("cancel", "test"))
        self.assertFalse(probe.active)
        probe.begin("observe")
        self.clock.now = 120001
        probe.tick()
        self.assertEqual(probe.report["outcome"], "timeout")

    def test_clean_requires_baseline_is_one_shot_and_keeps_status(self):
        bus = Bus(status=16)
        sensor, probe = self.run_probe(bus)
        self.assertFalse(probe.command("clean", "test"))
        self.assertEqual(probe.report["info"]["auto_cleaning_interval_s"], 604800)
        probe.delivered()
        bus.frames = [frame(3)] * 10
        with patch.object(sps30, "time", self.clock):
            self.assertTrue(probe.command("clean", "test"))
            self.drain(probe)
            report = probe.report
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["samples"]["accepted"], 10)
            self.assertEqual(report["info"]["status_before"]["raw"], 16)
            self.assertEqual(report["info"]["status_after"]["raw"], 16)
            self.assertTrue(report["info"]["cleaning_command_sent"])
            self.assertFalse(sensor.cleaning_pending())
        self.assertEqual(bus.commands.count(b"\x56\x07"), 1)
        self.assertNotIn(b"\x01\x04", bus.commands)
        self.assertNotIn(b"\xd3\x04", bus.commands)
        self.assertNotIn(b"\xd2\x10", bus.commands)
        self.assertFalse(any(cmd.startswith(b"\x00\x10") for cmd in bus.commands))
        probe.delivered()
        self.assertFalse(probe.command("clean", "test"))

    def test_cancel_during_cleaning_still_suppresses_pm_until_settled(self):
        sensor, probe = self.run_probe(Bus())
        probe.delivered()
        with patch.object(sps30, "time", self.clock):
            self.assertTrue(probe.command("clean", "test"))
            for _ in range(10):
                probe.tick()
                if probe.info.get("cleaning_command_sent"):
                    break
                self.clock.now += 300
            sent_at = self.clock.now
            commands = len(sensor.i2c.commands)
            self.clock.now += 5000
            probe.tick()
            self.assertEqual(len(sensor.i2c.commands), commands)
            self.assertTrue(probe.command("cancel", "test"))
            self.assertIsNone(sensor.measure_one_minute())
            self.assertTrue(sensor.cleaning_pending())
            self.clock.now = sent_at + 39999
            self.assertIsNone(sensor.measure_one_minute())
            self.clock.now += 1
            self.assertFalse(sensor.cleaning_pending())

    def test_clean_write_failure_is_not_retried_and_still_suppresses_stale_pm(self):
        sensor, probe = self.run_probe(Bus())
        probe.delivered()
        original = sensor.i2c.writeto
        def fail_clean(addr, data):
            original(addr, data)
            if data == b"\x56\x07":
                raise OSError(19)
        sensor.i2c.writeto = fail_clean
        with patch.object(sps30, "time", self.clock):
            self.assertTrue(probe.command("clean", "test"))
            self.drain(probe)
            self.assertEqual(probe.report["outcome"], "command_failed")
            self.assertTrue(sensor.cleaning_pending())
            self.assertIsNone(sensor.measure_one_minute())
            for _ in range(5):
                probe.tick()
            self.assertEqual(sensor.i2c.commands.count(b"\x56\x07"), 1)

    def test_cleaning_requires_started_sensor_and_interval_checks_crc(self):
        sensor = sps30.Sps30Sensor(Bus())
        with self.assertRaises(RuntimeError):
            sensor.start_fan_cleaning()
        self.assertNotIn(b"\x56\x07", sensor.i2c.commands)
        self.assertEqual(sensor.read_cleaning_interval(), 604800)
        sensor.i2c.readfrom = lambda *_: b"\x00" * 6
        with self.assertRaises(sps30.Sps30CRCError):
            sensor.read_cleaning_interval()


class CommandTests(unittest.TestCase):
    def test_retain_duplicate_reboot_wrong_token_and_journal_failure(self):
        with patch.dict(sys.modules, {"ujson": json, "machine": types.SimpleNamespace()}):
            import maintenance_handler as module
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                # Use replace semantics, as on MicroPython/LittleFS.
                proxy = types.SimpleNamespace(stat=os.stat, rename=os.replace)
                with patch.object(module, "os", proxy):
                    def handler():
                        return module.MaintenanceHandler(None, {"security": {"ota_token": "test"}},
                                                         None, "test", "unit")
                    def send(h, seq=1, retained=False, token="test"):
                        msg = {"op": "sps30_diag", "action": "clean", "seq": seq,
                               "test_id": "t", "token": token}
                        h.handle_command(b"cmd", json.dumps(msg).encode(), retained)
                    h = handler()
                    send(h, retained=True)
                    self.assertIsNone(h.consume_sps30_request())
                    send(h, token="wrong")
                    self.assertIsNone(h.consume_sps30_request())
                    send(h)
                    self.assertEqual(h.consume_sps30_request()["seq"], 1)
                    send(h)
                    self.assertIsNone(h.consume_sps30_request())
                    h = handler()
                    send(h)
                    self.assertIsNone(h.consume_sps30_request())
                    send(h, seq=2)
                    self.assertEqual(h.consume_sps30_request()["seq"], 2)
                    Path("sps30_command.json").write_text("broken")
                    h = handler()
                    send(h, seq=3)
                    self.assertIsNone(h.consume_sps30_request())
            finally:
                os.chdir(old)


class ServiceTests(unittest.TestCase):
    def test_driver_reinitialization_does_not_escape_diagnostic_pause(self):
        from sensors import sps30_service as module
        clock = Clock()
        with patch.object(module, "time", clock), patch.object(probe_module, "time", clock):
            service = module.Sps30Service()
            first = sps30.Sps30Sensor(Bus())
            manager = types.SimpleNamespace(sensors=[first])
            service.tick(manager, {"action": "observe", "test_id": "t", "seq": 1})
            first.probe.finish("complete")
            first.probe.delivered()
            replacement = sps30.Sps30Sensor(Bus())
            manager.sensors = [replacement]
            service.tick(manager, {"action": "restart", "test_id": "t", "seq": 2})
            self.assertIs(service.probe.sensor, replacement)
            self.assertIs(replacement.probe, service.probe)
            self.assertIsNone(replacement.measure_one_minute())


if __name__ == "__main__":
    unittest.main()
