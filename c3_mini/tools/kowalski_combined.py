"""Plan, install and collect the frozen combined Kowalski .04 USB release."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
NAME = "kowalski-combined-2026-11-13_04"
PORTABLE = (ROOT/"combined-usb-kit.json").exists()
KIT = ROOT if PORTABLE else ROOT/"deploy"/NAME/"usb-kit"
RELEASE = ROOT/"deploy"/NAME


def latest_config(lab):
    expected = "pengy-lab-sps30-00f8" if lab else "pengy-wifi-kowalski-a9a4"
    backup_root = KIT/"deploy"/NAME/"usb-installs"
    paths = sorted(backup_root.glob("*/before/config.json"),reverse=True)
    paths.append(RELEASE/"connected-kowalski.local.json")
    paths.append(ROOT/"deploy/kowalski-sps30-2026-11-13_01"/("lab-before/config.json" if lab else "kowalski.local.json"))
    for path in paths:
        if path.exists() and json.loads(path.read_text(encoding="utf-8-sig"))["device"]["uid"]==expected:
            return path
    raise ValueError("Use --config with the device's actual private config; none is bundled")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("plan","upgrade","watch","decode"),nargs="?",default="plan")
    p.add_argument("--port")
    p.add_argument("--lab",action="store_true",help="Only the approved isolated spare; never use for Kowalski")
    p.add_argument("--config",type=Path)
    p.add_argument("--seconds",type=int,default=1200)
    p.add_argument("--log",type=Path)
    a = p.parse_args()
    if not (KIT/"combined-usb-kit.json").exists():
        p.error("Frozen combined USB kit not found")
    log = a.log.resolve() if a.log else RELEASE/("lab-live.jsonl" if a.lab else "kowalski-live.jsonl")
    if a.action in ("plan","upgrade"):
        cmd = [sys.executable,"-u",str(KIT/"tools/upgrade_kowalski_usb.py")]
        if a.lab: cmd.append("--lab")
        if a.action=="upgrade":
            if not a.port: p.error("upgrade requires the actual --port")
            cmd += ["--port",a.port,"--apply"]
    elif a.action=="watch":
        config = (a.config or latest_config(a.lab)).resolve()
        uid = "pengy-lab-sps30-00f8" if a.lab else "pengy-wifi-kowalski-a9a4"
        log.parent.mkdir(parents=True,exist_ok=True)
        cmd = [sys.executable,"-u",str(KIT/"tools/rico_mqtt.py"),"--config",str(config),
               "--device",uid,"--action","watch","--seconds",str(a.seconds),"--send","--log",str(log)]
    else:
        cmd = [sys.executable,"-B",str(KIT/"tools/decode_sps30_capture.py"),str(log),
               "--output",str(log.with_name(log.stem+"-decoded.json"))]
    raise SystemExit(subprocess.call(cmd,cwd=KIT))


if __name__ == "__main__": main()
