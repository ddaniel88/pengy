"""Prepare a private C3/SEN55 release without touching the original backup."""
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'deploy/skipper-sen55-2026-11-13_05'
SOURCE = BASE / 'source'


def replace(path, old, new):
    text = path.read_text(encoding='utf-8')
    if text.count(old) != 1:
        raise ValueError('Expected one patch anchor in ' + str(path))
    path.write_text(text.replace(old, new), encoding='utf-8')


def main():
    BASE.mkdir(exist_ok=False)
    (BASE / '.gitignore').write_text('*\n')
    shutil.copytree(ROOT / 'deploy/ota-stability-2026-11-13/source', SOURCE,
                    ignore=shutil.ignore_patterns('deploy', '__pycache__'))
    config = json.loads((ROOT / 'deploy/kowalski-combined-2026-11-13_04/connected-kowalski.local.json').read_text(encoding='utf-8-sig'))
    config['device'].update(board='c3_lolin', uid='pengy-wifi-skipper-08e8',
                            name='Skipper', sensors=['sen55'],
                            streams=['pm1_0', 'pm2_5', 'pm4_0', 'pm10', 'temperature',
                                     'humidity', 'voc_index', 'nox_index'])
    config['device'].pop('sps30_diagnostics', None)
    config['mqtt_primary']['enabled'] = True
    config['mqtt_secondary']['enabled'] = False
    config['external']['sensor_community']['enabled'] = False
    config['external']['pengy_api']['enabled'] = False
    # Keep only the authenticated HiveMQ configuration; no public broker fallback.
    config['mqtt_secondary'] = {'enabled': False}
    config.pop('mqtt', None)
    (BASE / 'skipper.local.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')

    app = SOURCE / 'main.py'
    replace(app, 'FIRMWARE_VERSION = "2026-11-13_04"', 'FIRMWARE_VERSION = "2026-11-13_05"')
    replace(app, 'from ota import ota_manager\n', '')
    replace(app, 'from sensors.sps30_service import Sps30Service\n', '')
    replace(app, 'from uploader.sensor_community import SensorCommunityUploader\n\ntry:\n    from uploader.sensor_community import get_last_sc\nexcept ImportError:\n    get_last_sc = None', 'get_last_sc = None')
    replace(app, '    global config, device_meta, sensor_manager\n', '    global config, device_meta, sensor_manager, get_last_sc\n')
    replace(app, '    sc_uploader = SensorCommunityUploader(config, device_meta) if sc_enabled else None',
            '    sc_uploader = None\n    if sc_enabled:\n        from uploader.sensor_community import SensorCommunityUploader, get_last_sc\n        sc_uploader = SensorCommunityUploader(config, device_meta)')
    replace(app, '    sps30_service = Sps30Service()',
            '    sps30_service = None\n    if any(s.__class__.__name__ == "Sps30Sensor" for s in sensors):\n        from sensors.sps30_service import Sps30Service\n        sps30_service = Sps30Service()')
    replace(app, '        ok = ota_manager.start_update(', '        from ota import ota_manager\n        ok = ota_manager.start_update(')
    replace(app, '            sps30_service.tick(sensor_manager, request, trim_extremes)',
            '            if sps30_service:\n                sps30_service.tick(sensor_manager, request, trim_extremes)')
    replace(app, '            if sps30_service.report_due() and ota_slot:', '            if sps30_service and sps30_service.report_due() and ota_slot:')
    replace(app, '                if sps30_service.busy():', '                if sps30_service and sps30_service.busy():')

    factory = SOURCE / 'sensors/factory.py'
    for module, name in (('sen55', 'Sen55Sensor'), ('sps30', 'Sps30Sensor'), ('bme280', 'Bme280Sensor'), ('sds011', 'SDS011Sensor')):
        replace(factory, 'from sensors.' + module + ' import ' + name + '\n', '')
    replace(factory, 'def _sps30(i2c, device_cfg):\n', 'def _sps30(i2c, device_cfg):\n    from sensors.sps30 import Sps30Sensor\n')
    replace(factory, '                if name == "sen55":\n', '                if name == "sen55":\n                    from sensors.sen55 import Sen55Sensor\n')
    replace(factory, '                elif name == "bme280":\n', '                elif name == "bme280":\n                    from sensors.bme280 import Bme280Sensor\n')
    replace(factory, '                elif name == "sds011":\n', '                elif name == "sds011":\n                    from sensors.sds011 import SDS011Sensor\n')
    replace(factory, '            try:\n                sensors.append(Sen55Sensor(i2c))', '            try:\n                from sensors.sen55 import Sen55Sensor\n                sensors.append(Sen55Sensor(i2c))')
    replace(factory, '            try:\n                sensors.append(Bme280Sensor(i2c))', '            try:\n                from sensors.bme280 import Bme280Sensor\n                sensors.append(Bme280Sensor(i2c))')
    external = SOURCE / 'uploader/external_manager.py'
    replace(external, 'from uploader.sensor_community import SensorCommunityUploader\n', '')
    replace(external, '        if include_sc and sc_cfg.get("enabled", False):\n',
            '        if include_sc and sc_cfg.get("enabled", False):\n            from uploader.sensor_community import SensorCommunityUploader\n')
    replace(SOURCE / 'led_status.py', 'PIN = 48 # C3 - pin 7; S3 - pin 48', 'PIN = 7 # Skipper: LOLIN C3 Mini RGB LED')
    print('Prepared', BASE)
    print('UID pengy-wifi-skipper-08e8; SEN55 only; HiveMQ only; SC disabled')


if __name__ == '__main__':
    main()
