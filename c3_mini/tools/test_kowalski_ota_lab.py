"""Guarded COM12 lab setup/verification. Never permits a production UID."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from contextlib import closing
from mpremote.transport_serial import SerialTransport

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "deploy/kowalski-sps30-2026-11-13_01"
EXPECTED_UID = "1cdbd45c00f8"


def digest(data): return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("legacy", "verify", "simulate", "resume", "state"))
    args = p.parse_args()
    BASE.mkdir(exist_ok=True, parents=True)
    with closing(SerialTransport("COM12", 115200)) as transport:
        transport.enter_raw_repl(soft_reset=False)
        identity = json.loads(transport.exec("import machine,ubinascii,ujson; print(ujson.dumps([ubinascii.hexlify(machine.unique_id()).decode(),ujson.load(open('config.json'))['device']['uid']]))"))
        assert identity == [EXPECTED_UID, "pengy-lab-sps30-00f8"], "Wrong lab board"
        config = bytes(transport.fs_readfile("config.json"))
        if args.action == "state":
            result = transport.exec("""import os,uhashlib
_lab_journal = ujson.load(open('ota_transaction.json')) if 'ota_transaction.json' in os.listdir() else None
_lab_state = ujson.load(open('ota_state.json'))
print(ujson.dumps({'journal':_lab_journal,'state':_lab_state,
 'staged':[(p,os.stat(p+'.ota')[6]) for p in ['boot.py','ota_recovery.py','main.py','sensors/sps30_capture.py'] if (p+'.ota').split('/')[-1] in os.listdir(p.rsplit('/',1)[0] if '/' in p else '/')]}))""")
            (BASE/"lab-usb-state.json").write_bytes(result)
            print(result.decode())
        elif args.action == "legacy":
            before = BASE / "lab-before"
            before.mkdir(exist_ok=False)
            (before / "config.json").write_bytes(config)
            # Same .03 files as Kowalski, but retain the isolated lab config verbatim.
            legacy = ROOT / "deploy/rico-2026-11-06/package"
            files = [p for p in legacy.rglob("*") if p.is_file() and p.suffix in (".py", ".html")]
            for path in files:
                name = path.relative_to(legacy).as_posix()
                data = (ROOT/"deploy/rico-2026-11-06/fix-03/main.py").read_bytes() if name == "main.py" else path.read_bytes()
                try:
                    old = bytes(transport.fs_readfile(name))
                    target = before/name; target.parent.mkdir(exist_ok=True, parents=True); target.write_bytes(old)
                except OSError:
                    pass
                transport.fs_writefile(name, data, chunk_size=512)
                assert bytes(transport.fs_readfile(name)) == data, name
                transport.exec("compile(open(" + repr(name) + ",'rb').read()," + repr(name) + ",'exec')") if name.endswith(".py") else None
            assert bytes(transport.fs_readfile("config.json")) == config
            (BASE/"lab-legacy.json").write_text(json.dumps({"identity":identity,"files":len(files),"config_sha":digest(config)}), encoding="utf-8")
            print("LAB_LEGACY_03_INSTALLED config unchanged", flush=True)
        elif args.action == "verify":
            transport.exec("_lab_verify_wdt = machine.WDT(timeout=120000); _lab_verify_wdt.feed()")
            manifest = json.loads((BASE/"package/manifest.json").read_text())
            for entry in manifest["files"]:
                transport.exec("_lab_verify_wdt.feed()")
                data = bytes(transport.fs_readfile(entry["path"]))
                assert digest(data) == entry["sha256"], entry["path"]
                transport.exec("compile(open(" + repr(entry["path"]) + ",'rb').read()," + repr(entry["path"]) + ",'exec')")
            old = (BASE/"lab-before/config.json").read_bytes()
            assert config == old, "Lab config changed"
            state = json.loads(transport.fs_readfile("ota_state.json"))
            assert state["current_version"] == manifest["firmware_version"] and state["state"] == "idle", state
            assert json.loads(transport.exec("import os; print(ujson.dumps('ota_transaction.json' not in os.listdir()))")), "Trial not yet confirmed"
            result = {"files":len(manifest["files"]),"hashes":"passed","micropython_compile":"passed",
                      "config_unchanged":True,"version":state["current_version"],"transaction_pending":False}
            (BASE/"lab-verification.json").write_text(json.dumps(result,indent=2), encoding="utf-8")
            print(json.dumps(result))
        elif args.action == "simulate":
            result = transport.exec((ROOT/"tools/check_kowalski_capture_target.py").read_bytes()).decode()
            (BASE/"lab-simulated.log").write_text(result,encoding="utf-8")
            rows = [line[len("CAPTURE_JSON "):] for line in result.splitlines() if line.startswith("CAPTURE_JSON ")]
            assert "SIMULATED_KOWALSKI_CAPTURE_OK" in result and len(rows) == 4
            (BASE/"lab-simulated.jsonl").write_text("\n".join(rows)+"\n",encoding="utf-8")
            print("LAB_SIMULATION_OK four synthetic reports")
        if args.action in ("legacy", "resume"):
            transport.exec_raw_no_follow("import machine; machine.reset()")


if __name__ == "__main__":
    main()
