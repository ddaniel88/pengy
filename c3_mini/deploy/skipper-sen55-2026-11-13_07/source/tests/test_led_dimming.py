"""Exercise UTC LED dimming without a board, networking or real waiting."""

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class Clock:
    def __init__(self):
        self.ms = 0
        self.hour = 12
        self.year = 2026
        self.fail = False
        self.reads = 0

    def ticks_ms(self):
        return self.ms

    def ticks_diff(self, current, previous):
        period = 1 << 30
        return (current - previous + period // 2) % period - period // 2

    def gmtime(self):
        self.reads += 1
        if self.fail:
            raise OSError("clock unavailable")
        return (self.year, 11, 6, self.hour, 0, 0, 4, 310)


class Pixel:
    def __init__(self):
        self.color = None
        self.writes = 0
        self.fail = False

    def __setitem__(self, index, color):
        if self.fail:
            raise OSError("pixel unavailable")
        self.color = color

    def write(self):
        self.writes += 1


class LedDimmingTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.pixel = Pixel()
        fake_machine = types.SimpleNamespace(Pin=lambda pin: pin)
        fake_neopixel = types.SimpleNamespace(NeoPixel=lambda pin, count: self.pixel)
        path = Path(__file__).resolve().parents[1] / "led_status.py"
        spec = importlib.util.spec_from_file_location("led_under_test", path)
        self.led = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"machine": fake_machine, "neopixel": fake_neopixel,
                                     "time": self.clock}):
            spec.loader.exec_module(self.led)

    def advance_to(self, hour):
        self.clock.hour = hour
        self.clock.ms += 30_000
        self.led.tick()

    def test_default_utc_boundaries_midnight_and_restore(self):
        self.clock.hour = 16
        self.led.configure()
        self.led.set_aqi_level(0)
        self.assertEqual(self.pixel.color, (0, 200, 120))
        for hour in (17, 23, 0, 5):
            self.advance_to(hour)
            self.assertEqual(self.pixel.color, (0, 20, 12))
            self.assertEqual(self.led._current, (0, 200, 120))
        self.advance_to(6)
        self.assertEqual(self.pixel.color, (0, 200, 120))

    def test_custom_hours_and_percentage(self):
        self.led.configure({"night_start_hour_utc": 8, "night_end_hour_utc": 14,
                            "night_brightness_percent": 25})
        self.led.set_aqi_level(4)
        self.assertEqual(self.pixel.color, (37, 0, 0))
        self.advance_to(14)
        self.assertEqual(self.pixel.color, (150, 0, 0))
        self.advance_to(8)
        self.assertEqual(self.pixel.color, (37, 0, 0))

    def test_equal_hours_allow_constant_dimming(self):
        self.led.configure({"night_start_hour_utc": 7, "night_end_hour_utc": 7})
        self.led.set_aqi_level(4)
        for hour in (0, 7, 12, 23):
            self.advance_to(hour)
            self.assertEqual(self.pixel.color, (15, 0, 0))

    def test_disabled_schedule_keeps_full_brightness_without_reading_clock(self):
        self.clock.fail = True
        self.led.configure({"night_dim_enabled": False})
        self.led.set_aqi_level(0)
        self.assertEqual(self.pixel.color, (0, 200, 120))
        self.assertEqual(self.clock.reads, 0)

    def test_invalid_config_falls_back_without_throwing(self):
        self.clock.hour = 18
        for cfg in (None, [], "invalid", {"night_dim_enabled": "false",
                    "night_start_hour_utc": 24, "night_end_hour_utc": -1,
                    "night_brightness_percent": float("inf")},
                    {"night_start_hour_utc": True, "night_end_hour_utc": {},
                     "night_brightness_percent": 101}):
            with self.subTest(cfg=cfg):
                self.led.configure(cfg)
                self.led.set_aqi_level(0)
                self.assertEqual(self.pixel.color, (0, 20, 12))

    def test_unset_and_failing_clock_stay_dim_then_recover(self):
        self.clock.year = 2000
        self.led.configure()
        self.led.set_aqi_level(0)
        self.assertEqual(self.pixel.color, (0, 20, 12))
        self.clock.year = 2026
        self.advance_to(12)
        self.assertEqual(self.pixel.color, (0, 200, 120))
        self.clock.fail = True
        self.advance_to(12)
        self.assertEqual(self.pixel.color, (0, 20, 12))
        self.clock.fail = False
        self.advance_to(12)
        self.assertEqual(self.pixel.color, (0, 200, 120))

    def test_tick_does_not_poll_clock_or_rewrite_pixel_every_loop(self):
        self.led.configure()
        self.led.set_aqi_level(0)
        reads, writes = self.clock.reads, self.pixel.writes
        for ms in range(0, 30_000, 300):
            self.clock.ms = ms
            self.led.tick()
        self.assertEqual((self.clock.reads, self.pixel.writes), (reads, writes))
        self.clock.ms = 30_000
        self.led.tick()
        self.assertEqual((self.clock.reads, self.pixel.writes), (reads + 1, writes))

    def test_repeated_restore_preserves_color_without_compounding_dimming(self):
        self.clock.hour = 18
        self.led.configure()
        self.led.set_aqi_level(0)
        for _ in range(5):
            self.led.restore()
            self.assertEqual(self.pixel.color, (0, 20, 12))
        self.led._stable_color = None
        self.led.restore()
        self.assertEqual(self.pixel.color, (0, 20, 12))

    def test_zero_percent_does_not_trigger_logical_off_restore_loop(self):
        self.clock.hour = 18
        self.led.configure({"night_brightness_percent": 0})
        self.led.set_aqi_level(0)
        self.assertEqual(self.pixel.color, (0, 0, 0))
        self.assertFalse(self.led.is_off())
        self.led.set_off()
        self.assertTrue(self.led.is_off())

    def test_wifi_and_ota_keep_blink_priority_and_are_dimmed(self):
        self.clock.hour = 18
        self.led.configure()
        self.led.set_wifi_fail_mode(True)
        self.assertEqual(self.pixel.color, (22, 0, 0))
        self.led.set_mode("OTA_IN_PROGRESS")
        self.clock.ms = 200
        self.led.tick()
        self.assertEqual(self.pixel.color, (15, 0, 0))
        self.led.set_mode("OTA_ERROR")
        self.clock.ms = 900
        self.led.tick()
        self.assertEqual(self.pixel.color, (0, 0, 0))
        self.clock.ms = 1600
        self.led.tick()
        self.assertEqual(self.pixel.color, (15, 0, 0))

    def test_pixel_error_does_not_escape_into_main_loop(self):
        self.pixel.fail = True
        with patch("builtins.print"):
            self.led.configure()
            self.led.set_aqi_level(0)
            self.advance_to(18)

    def test_schedule_checks_survive_ticks_wrap(self):
        self.clock.ms = (1 << 30) - 10_000
        self.led.configure()
        self.led.set_aqi_level(0)
        self.clock.ms = 20_000
        self.clock.hour = 18
        self.led.tick()
        self.assertEqual(self.pixel.color, (0, 20, 12))


if __name__ == "__main__":
    unittest.main()
