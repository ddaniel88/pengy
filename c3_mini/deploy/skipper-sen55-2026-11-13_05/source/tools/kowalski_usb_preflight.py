"""Read current Kowalski identity/OTA evidence and three SPS30 frames, no reset/clean."""
import argparse
import json
from pathlib import Path
from upgrade_kowalski_usb import UsbDevice, validate_identity

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/"deploy/kowalski-combined-2026-11-13_04"
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--port",required=True)
a = p.parse_args()
BASE.mkdir(parents=True,exist_ok=True)
device = UsbDevice(a.port)
try:
    identity = device.info()
    validate_identity(identity)
    device.begin()
    config = device.read("config.json")
    (BASE/"connected-kowalski.local.json").write_bytes(config)
    inventory = device.inventory()
    state = json.loads(device.read("ota_state.json")) if "ota_state.json" in inventory else None
    main_source = device.read("main.py")
    import re
    version = re.search(rb'FIRMWARE_VERSION\s*=\s*"([^"]+)"',main_source)
    metadata = {"identity":identity,"version":version.group(1).decode() if version else None,
                "ota_state":state,"file_count":len(inventory),
                "ota_transaction_present":"ota_transaction.json" in inventory}
    (BASE/"preflight.json").write_text(json.dumps(metadata,indent=2)+"\n")
    print(json.dumps(metadata),flush=True)
    t = device.transport
    found = json.loads(t.exec("""import sys
_before_mgr = globals().get('sensor_manager')
if _before_mgr is None:
 _before_module = sys.modules.get('main')
 _before_mgr = getattr(_before_module,'sensor_manager',None) if _before_module else None
_before_sensor = next((s for s in _before_mgr.sensors if s.__class__.__name__=='Sps30Sensor'),None) if _before_mgr else None
print(ujson.dumps({'sensor_instance_found':_before_sensor is not None}))"""))
    samples = []
    if found["sensor_instance_found"]:
        for index in range(3):
            raw = t.exec("""from sensors.sps30 import _crc8
_usb_wdt.feed()
_before_ready = None
_before_ready_error = None
try:
 _before_sensor.i2c.writeto(0x69,b'\\x02\\x02')
 _before_ready = bytes(_before_sensor.i2c.readfrom(0x69,3))
except Exception as exc:
 _before_ready_error = exc.__class__.__name__
_before_row = {'ticks_ms':time.ticks_ms(),'sensor_unix':time.time()+946684800,
 'ready_hex':ubinascii.hexlify(_before_ready).decode() if _before_ready is not None else None,
 'ready_error':_before_ready_error}
try:
 _before_raw = bytes(_before_sensor._read_raw_frame())
 _before_row['raw_hex'] = ubinascii.hexlify(_before_raw).decode()
 _before_row['length'] = len(_before_raw)
 _before_row['crc_words'] = [_crc8(_before_raw[i:i+2])==_before_raw[i+2] for i in range(0,len(_before_raw)-2,3)]
 _before_values = _before_sensor._parse_10_floats(_before_raw)
 _before_row['decoded'] = [v if v is None or -float('inf')<v<float('inf') else str(v) for v in _before_values]
except Exception as exc:
 _before_row['read_error'] = exc.__class__.__name__
print(ujson.dumps(_before_row))
_usb_wdt.feed()""")
            row = json.loads(raw)
            samples.append(row)
            (BASE/"pre-update-sps30.json").write_text(json.dumps(samples,indent=2)+"\n")
            print(json.dumps(row),flush=True)
            if index<2:
                t.exec("time.sleep(2);_usb_wdt.feed()")
    print("Pre-update snapshot complete; ESP32 app paused for immediate USB upgrade; no SPS30 START/STOP/RESET/CLEAN sent",flush=True)
finally:
    device.close()
