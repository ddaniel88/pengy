"""Explicit COM15-only Skipper staging/install; never writes the mamut backup."""
import argparse
import json
from pathlib import Path
from upgrade_kowalski_usb import UsbDevice

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'deploy/skipper-sen55-2026-11-13_08'
STAGE = '_skipper_stage'


def info(device):
    result = json.loads(device.transport.exec("""import machine,ubinascii,sys,gc,ujson,os
gc.collect()
print(ujson.dumps({'uid':ubinascii.hexlify(machine.unique_id()).decode(),
'runtime':sys.version,'machine':os.uname().machine,'mem_free':gc.mem_free()}))"""))
    if result['uid'] != '188b0e0408e8' or 'ESP32C3' not in result['machine'] or 'v1.26.1 ' not in result['runtime']:
        raise ValueError('Wrong board/runtime: refusing all writes')
    return result


def mkdirs(device, name):
    code = "import os\n"
    parent = ''
    for part in name.split('/')[:-1]:
        parent = parent+'/'+part if parent else part
        code += 'try:\n os.mkdir('+repr(parent)+')\nexcept OSError:\n pass\n'
    device.transport.exec(code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('preflight','install','status','rollback'))
    args = parser.parse_args()
    payload = json.loads((BASE/'payload.json').read_text())
    device = UsbDevice('COM15')
    try:
        if args.action == 'preflight':
            device.transport.exit_raw_repl()
            device.transport.enter_raw_repl(soft_reset=True)
        identity = info(device)
        print(json.dumps(identity),flush=True)
        device.begin()
        if args.action == 'rollback':
            print(device.transport.exec("import sys;sys.path.insert(0,'/_skipper_stage');import ota_recovery;print('PENDING',ota_recovery.pending());ota_recovery.rollback(ota_recovery.read_json(ota_recovery.JOURNAL)) if ota_recovery.pending() else None").decode())
        elif args.action == 'preflight':
            for entry in payload['files']:
                name = STAGE+'/'+entry['path']
                mkdirs(device,name)
                device.feed()
                device.transport.fs_writefile(name,(BASE/'device'/entry['path']).read_bytes(),chunk_size=512)
            device.transport.fs_writefile(STAGE+'/preflight_app.mpy',(BASE/'preflight_app.mpy').read_bytes(),chunk_size=512)
            result = device.transport.exec("""import sys,gc,ujson
gc.threshold(8192)
sys.path.insert(0,'/_skipper_stage')
import preflight_app
gc.collect()
print('CORE_FREE',gc.mem_free())
_sk_sensors=preflight_app.create_sensors({'board':'c3_lolin','uid':'pengy-wifi-skipper-08e8','sensors':['sen55']})
print('SENSORS',[s.__class__.__name__ for s in _sk_sensors])
_usb_wdt.feed()
print('SAMPLE',ujson.dumps(_sk_sensors[0].measure_one_minute(2,1,False)))
_usb_wdt.feed()
gc.collect()
print('SENSOR_FREE',gc.mem_free())
print('UNUSED_LOADED',[s for s in ('sensors.sps30','sensors.sds011','sensors.bme280','sensors.sps30_service','uploader.sensor_community','ota.ota_manager') if s in sys.modules])""")
            (BASE/'preflight.txt').write_bytes(result)
            print(result.decode(),flush=True)
        elif args.action == 'install':
            if not (BASE/'preflight.txt').exists(): raise ValueError('Run preflight first')
            # Import the staged, bytecode-compatible recovery before activation.
            device.transport.exec("import sys;sys.path.insert(0,'/_skipper_stage');import ota_recovery")
            if bool(int(device.transport.exec("print(int(ota_recovery.pending()))"))):
                raise ValueError('Existing transaction must be resolved first')
            entries = []
            aliases = []
            for entry in payload['files']:
                name = entry['path']
                mkdirs(device,name)
                device.feed()
                device.transport.exec("with open("+repr(STAGE+'/'+name)+",'rb') as _s,open("+repr(name+'.ota')+",'wb') as _d:\n while True:\n  _b=_s.read(512)\n  if not _b: break\n  _d.write(_b)\n  _usb_wdt.feed()")
                entries.append({'path':name})
                # Journal old .py aliases too, so a failed trial restores them.
                if name.endswith('.mpy'):
                    alias = name[:-4]+'.py'
                    if device.transport.fs_exists(alias):
                        device.transport.fs_writefile(alias+'.ota',b'# Bytecode replaces this module.\n')
                        entries.append({'path':alias})
                        aliases.append(alias)
            config = json.loads((BASE/'skipper.local.json').read_text())
            assert config['device']['uid']=='pengy-wifi-skipper-08e8'
            assert config['device']['sensors']==['sen55']
            assert config['mqtt_primary']['enabled'] and not config['mqtt_secondary']['enabled']
            assert not config['external']['sensor_community']['enabled']
            assert 'hivemq' in config['mqtt_primary']['host'].lower()
            device.transport.fs_writefile('config.json.ota',json.dumps(config).encode(),chunk_size=512)
            entries.append({'path':'config.json'})
            # New UID starts a new queue; the original queue is in the untouched backup.
            device.transport.fs_writefile('offline_buffer.jsonl.ota',b'')
            entries.append({'path':'offline_buffer.jsonl'})
            manifest = {'firmware_version':payload['version'],'files':entries}
            code = '_sk_manifest=ujson.loads('+repr(json.dumps(manifest))+')\nota_recovery.activate(_sk_manifest,_usb_wdt.feed)\n'
            code += 'for _alias in '+repr(aliases)+':\n os.remove(_alias)\n'
            code += "try:\n os.remove('skipper-compile.tmp')\nexcept OSError:\n pass\n"
            code += "os.sync()\nprint('ACTIVATED',len(_sk_manifest['files']))"
            output,error = device.transport.exec_raw(code,timeout=60)
            if error: raise RuntimeError(error.decode())
            print(output.decode(),flush=True)
            (BASE/'install.json').write_text(json.dumps({'identity':identity,'version':payload['version'],
                'uid':config['device']['uid'],'files':len(entries),'source_aliases_journaled':aliases,
                'activated':True,'runtime_confirmed':False},indent=2)+'\n')
            device.reset()
        else:
            print(device.transport.exec("gc.collect();print(ujson.dumps({'free':gc.mem_free(),'files':os.listdir('/'),'state':ujson.load(open('ota_state.json'))}))").decode())
    finally:
        device.close()


if __name__=='__main__': main()
