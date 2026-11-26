"""Build matching MicroPython bytecode for the isolated C3/SEN55 profile."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'deploy/skipper-sen55-2026-11-13_08'
SOURCE = BASE/'source'
DEVICE = BASE/'device'
COMPILER = ROOT/'deploy/skipper-sen55-2026-11-13_05/tooling/mpy_cross/mpy-cross.exe'
VERSION = '2026-11-13_08'


def compile_file(source, target, name):
    target.parent.mkdir(parents=True, exist_ok=True)
    ast.parse(source.read_text(encoding='utf-8-sig'), filename=name)
    subprocess.run([str(COMPILER), '-s', name, '-o', str(target), str(source)], check=True)


def main():
    DEVICE.mkdir(exist_ok=True)
    paths = [p for p in SOURCE.glob('*.py') if p.name in (
        'main.py','boot.py','ota_recovery.py','maintenance_handler.py','offline_buffer.py',
        'aqi_utils.py','pengy_diag.py','led_status.py','setup.py')]
    for directory in ('boards','net','ota','sensors','uploader','umqtt'):
        paths.extend((SOURCE/directory).glob('*.py'))
    entries = []
    for path in sorted(paths):
        rel = path.relative_to(SOURCE)
        if rel.as_posix() == 'boot.py':
            target = DEVICE/rel
            shutil.copyfile(path,target)
        else:
            rel = Path('skipper_app.mpy') if rel.as_posix() == 'main.py' else rel.with_suffix('.mpy')
            target = DEVICE/rel
            compile_file(path,target, path.relative_to(SOURCE).as_posix())
        entries.append(rel.as_posix())
    wrapper = '# Skipper: C3 bytecode and early collection preserve TLS allocation space.\nFIRMWARE_VERSION = '+repr(VERSION)+'\nimport gc\ngc.threshold(8192)\nimport skipper_app\n'
    (DEVICE/'main.py').write_text(wrapper,encoding='utf-8')
    entries.append('main.py')
    for path in SOURCE.glob('*.html'):
        shutil.copyfile(path,DEVICE/path.name)
        entries.append(path.name)
    # Import-only application for pre-install RAM/sensor checks; not installed.
    code = (SOURCE/'main.py').read_text(encoding='utf-8')
    (BASE/'preflight_app.py').write_text(code.rsplit('\ntry:\n    main()',1)[0],encoding='utf-8')
    compile_file(BASE/'preflight_app.py', BASE/'preflight_app.mpy', 'preflight_app.py')
    files = []
    for name in entries:
        data = (DEVICE/name).read_bytes()
        files.append({'path':name,'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    (BASE/'payload.json').write_text(json.dumps({'version':VERSION,'physical_uid':'188b0e0408e8',
        'device_uid':'pengy-wifi-skipper-08e8','firmware_profile':'c3-sen55-mpy-v1',
        'compiler':'MicroPython 1.26.1','files':files},indent=2)+'\n')
    print('Compiled',len(files),'files;',sum(x['size'] for x in files),'bytes')


if __name__ == '__main__': main()
