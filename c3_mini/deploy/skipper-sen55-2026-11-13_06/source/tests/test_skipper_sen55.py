"""SEN55 protocol, fresh-data policy and C3 deployment regressions."""
import ast
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class Sen55Tests(unittest.TestCase):
    def setUp(self):
        self.clock = types.SimpleNamespace(sleep=Mock(), sleep_ms=Mock())
        spec = importlib.util.spec_from_file_location('sen55_test', ROOT/'sensors/sen55.py')
        self.s = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'time': self.clock}):
            spec.loader.exec_module(self.s)

    def frame(self, words=(10, 25, 40, 100, 4500, 4200, 1230, 0)):
        raw = bytearray()
        for word in words:
            pair = (word & 65535).to_bytes(2, 'big')
            raw.extend(pair + bytes([self.s._crc8(pair)]))
        return bytes(raw)

    def test_distinct_fields_scales_signed_temperature_and_missing(self):
        values = self.s._parse_values(self.frame((10,25,40,100,4500,-1200,1230,65535)))
        self.assertEqual([values[k] for k in self.s.PM_FIELDS], [1,2.5,4,10])
        self.assertEqual(values['humidity'], 45)
        self.assertEqual(values['temperature'], -6)
        self.assertEqual(values['voc_index'], 123)
        self.assertIsNone(values['nox_index'])
        self.assertIsNone(self.s._parse_values(self.frame()[:-1]))

    def test_ready_delay_crc_and_short_response(self):
        bus = Mock()
        bus.readfrom.return_value = bytes.fromhex('0001b0')
        self.assertTrue(self.s._data_ready(bus))
        self.clock.sleep_ms.assert_called_with(20)
        for bad in (b'\x00', bytes.fromhex('000100'), bytes.fromhex('000081')):
            bus.readfrom.return_value = bad
            self.assertFalse(self.s._data_ready(bus))

    def measure(self, frames, sensor=None):
        sensor = sensor or self.s.Sen55Sensor(Mock())
        with patch.object(self.s, '_data_ready', return_value=True), patch.object(
                self.s, '_read_raw', side_effect=frames):
            return sensor, sensor.measure_one_minute(len(frames), 0, True)

    def test_pm_crc_rejects_whole_group_but_preserves_meteo(self):
        raw = bytearray(self.frame()); raw[5] ^= 1
        _, result = self.measure([bytes(raw)])
        self.assertFalse(any(k in result for k in self.s.PM_FIELDS))
        self.assertEqual(result['humidity'],45)

    def test_single_overrange_cannot_be_hidden_by_trim(self):
        _, result = self.measure([self.frame(), self.frame((10,12000,40,100,4500,4200,1230,0)), self.frame()])
        self.assertFalse(any(k in result for k in self.s.PM_FIELDS))
        self.assertEqual(result['temperature'],21)

    def test_no_stale_fallback_and_continuous_measurement(self):
        with patch.object(self.s, '_start_measurement') as start:
            sensor, good = self.measure([self.frame()])
            _, bad = self.measure([b''],sensor)
            start.assert_called_once()
            self.assertEqual(good['pm2_5'],2.5)
            self.assertIsNone(bad)
            self.assertFalse(hasattr(sensor,'_last_good'))

    def test_zero_and_1000_are_inclusive(self):
        _, result = self.measure([self.frame((0,10000,0,10000,4500,4200,1230,0))])
        self.assertEqual([result[k] for k in self.s.PM_FIELDS],[0,1000,0,1000])

    def test_factory_does_not_import_unused_sensor_drivers(self):
        tree = ast.parse((ROOT/'sensors/factory.py').read_text(encoding='utf-8-sig'))
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and n.module.startswith('sensors.') for n in tree.body))


class CompiledOtaTests(unittest.TestCase):
    def setUp(self):
        import test_ota_recovery as old
        self.fixture = old.OtaDownloadTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.manager = self.fixture.manager

    def test_compiled_payload_allowed_but_boot_aliases_protected(self):
        manifest = self.fixture.manifest()
        entry = dict(manifest['files'][0], path='skipper_app.mpy')
        manifest['files'].append(entry)
        manifest['total_size'] += entry['size']
        self.manager._validate_manifest(manifest)
        for forbidden in ('boot.mpy','ota_recovery.mpy'):
            entry['path'] = forbidden
            with self.assertRaises(ValueError): self.manager._validate_manifest(manifest)

    def test_other_profile_never_downloads_files(self):
        manifest = self.fixture.manifest()
        with patch.object(self.manager,'_download_manifest_http',return_value=manifest), patch.object(
                self.manager,'_do_update_with_manifest') as update:
            self.assertFalse(self.manager.start_update({'ota':{'required_profile':'c3-sen55-mpy-v1'}}))
            update.assert_not_called()
            self.assertEqual(self.manager.ota_state.load_state()['last_error'],'firmware_profile_mismatch')

    def test_matching_compiled_profile_can_reach_existing_updater(self):
        manifest = self.fixture.manifest()
        manifest['firmware_profile'] = 'c3-sen55-mpy-v1'
        manifest['files'].append(dict(manifest['files'][0],path='skipper_app.mpy'))
        with patch.object(self.manager,'_download_manifest_http',return_value=manifest), patch.object(
                self.manager,'_do_update_with_manifest',return_value=True) as update:
            self.assertTrue(self.manager.start_update({'ota':{'required_profile':'c3-sen55-mpy-v1'}}))
            update.assert_called_once_with(manifest)


if __name__ == '__main__': unittest.main()
