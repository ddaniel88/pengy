"""Freeze the tested .04 source and reviewed recovery into a config-free USB kit."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from build_rico_diagnostic_release import build

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "kowalski-combined-2026-11-13_04"
VERSION = "2026-11-13_04"


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Unexpected installer template: " + old)
    return source.replace(old,new)


def prepare(output):
    output = Path(output).resolve()
    output.mkdir(parents=True,exist_ok=False)
    (output/".gitignore").write_text("*\n",encoding="utf-8")
    manifest = build(output/"package",VERSION,"https://example.invalid/usb-only/"+RELEASE,bootstrap=True)
    digest = hashlib.sha256((output/"package/manifest.json").read_bytes()).hexdigest()
    total = manifest["total_size"]
    installer = (ROOT/"tools/upgrade_kowalski_usb.py").read_text(encoding="utf-8")
    installer = replace_once(installer,"Install the reviewed .01 application","Install the combined SPS30/OTA .04 application")
    installer = replace_once(installer,'BASE = ROOT / "deploy/kowalski-sps30-2026-11-13_01"',
                             'BASE = ROOT / "deploy/'+RELEASE+'"')
    installer = replace_once(installer,'VERSION = "2026-11-13_01"','VERSION = "'+VERSION+'"')
    installer = replace_once(installer,'MANIFEST_SHA = "a92120a91fb63c65de44a7edf8547c71c8237a8a7c21b645fe0029da72e72246"',
                             'MANIFEST_SHA = "'+digest+'"')
    installer = replace_once(installer,'if old_version not in ("2026-11-06_03", VERSION):',
                             'if old_version not in ("2026-11-06_03", "2026-11-13_01", VERSION):')
    if installer.count("133872") != 2:
        raise ValueError("Unexpected installer size checks")
    installer = installer.replace("133872",str(total))
    ast.parse(installer,filename="upgrade_kowalski_usb.py")
    kit = output/"usb-kit"
    (kit/"tools").mkdir(parents=True)
    (kit/"tools/upgrade_kowalski_usb.py").write_text(installer,encoding="utf-8",newline="")
    shutil.copytree(output/"package",kit/"deploy"/RELEASE/"package")
    for name in ("rico_mqtt.py","decode_sps30_capture.py","ota_request.py","kowalski_combined.py","kowalski_usb_preflight.py"):
        shutil.copyfile(ROOT/"tools"/name,kit/"tools"/name)
    review = {"version":VERSION,"release":RELEASE,"files":len(manifest["files"]),"bytes":total,
              "manifest_sha256":digest,"usb_only":True,"config_included":False,
              "installer_sha256":hashlib.sha256((kit/"tools/upgrade_kowalski_usb.py").read_bytes()).hexdigest(),
              "source":"codex/ota-stability, tested .04 runtime plus unchanged boot/recovery"}
    (kit/"combined-usb-kit.json").write_text(json.dumps(review,indent=2)+"\n",encoding="utf-8")
    (kit/"requirements.txt").write_text("mpremote==1.27.0\npyserial==3.5\n",encoding="utf-8")
    (output/"review.json").write_text(json.dumps(review,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(review))
    return review


def finalize(output):
    output = Path(output).resolve()
    kit = output/"usb-kit"
    review = json.loads((output/"review.json").read_text())
    manifest = json.loads((output/"package/manifest.json").read_text())
    if hashlib.sha256((output/"package/manifest.json").read_bytes()).hexdigest()!=review["manifest_sha256"]:
        raise ValueError("Frozen combined manifest changed")
    names = ("upgrade_kowalski_usb.py","rico_mqtt.py","decode_sps30_capture.py", "ota_request.py",
             "kowalski_combined.py","kowalski_usb_preflight.py")
    for name in names[1:]:
        shutil.copyfile(ROOT/"tools"/name,kit/"tools"/name)
    if hashlib.sha256((kit/"tools/upgrade_kowalski_usb.py").read_bytes()).hexdigest()!=review["installer_sha256"]:
        raise ValueError("Frozen installer changed")
    (kit/"docs").mkdir(exist_ok=True)
    shutil.copyfile(ROOT/"docs/KOWALSKI_COMBINED_USB_2026-11-13.md",kit/"docs/KOWALSKI_COMBINED_USB_2026-11-13.md")
    (kit/"README.md").write_text('# Kowalski — objedinjeni USB firmware 2026-11-13_04\n\n'
        '[Postupak](docs/KOWALSKI_COMBINED_USB_2026-11-13.md)\n\n'
        'Plan: `python tools/kowalski_combined.py plan`\n\n'
        'Upgrade: `python -u tools/kowalski_combined.py upgrade --port COMx`\n\n'
        'Config, pristupni podaci, backup-i i logovi nisu uključeni.\n',encoding='utf-8')
    package_root = kit/"deploy"/RELEASE/"package"
    allowed = [kit/"README.md",kit/"requirements.txt",kit/"combined-usb-kit.json",
               kit/"docs/KOWALSKI_COMBINED_USB_2026-11-13.md"]
    allowed += [kit/"tools"/name for name in names]
    allowed += [package_root/"manifest.json",package_root/"review.json"]
    for entry in manifest["files"]:
        path = package_root/(entry["path"]+".ota")
        data = path.read_bytes()
        if len(data)!=entry["size"] or hashlib.sha256(data).hexdigest()!=entry["sha256"]:
            raise ValueError("Frozen kit artifact differs")
        allowed.append(path)
    # Do not recursively zip the live kit: it may contain private USB backups.
    archive = output/(RELEASE+"-usb-kit.zip")
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for path in allowed:
            if not path.resolve().is_relative_to(kit.resolve()) or path.suffix in (".log",".jsonl",".bin") or path.name=="config.json":
                raise ValueError("Private/unexpected archive path")
            z.writestr(path.relative_to(kit).as_posix(),path.read_bytes())
    review.update(zip_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                  zip_bytes=archive.stat().st_size,archive_files=len(allowed),private_backups_excluded=True)
    (output/"usb-kit-review.json").write_text(json.dumps(review,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(review))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True)
    p.add_argument("--finalize-only",action="store_true")
    a = p.parse_args()
    if a.finalize_only: finalize(a.output)
    else:
        prepare(a.output)
        finalize(a.output)
