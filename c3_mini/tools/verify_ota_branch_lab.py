"""Read back branch artifacts only on the isolated S3; resume normal boot."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
from mpremote.transport_serial import SerialTransport

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--package",type=Path,required=True)
p.add_argument("--config",type=Path,required=True)
p.add_argument("--output",type=Path,required=True)
a = p.parse_args()
manifest = json.loads((a.package/"manifest.json").read_text())
expected_config = a.config.read_bytes()
assert json.loads(expected_config)["device"]["uid"] == "pengy-lab-sps30-00f8"
with closing(SerialTransport("COM12",115200)) as t:
    t.enter_raw_repl(soft_reset=False)
    identity = json.loads(t.exec("import machine,ubinascii,ujson,os;print(ujson.dumps([ubinascii.hexlify(machine.unique_id()).decode(),ujson.load(open('config.json'))['device']['uid']]))"))
    assert identity == ["1cdbd45c00f8","pengy-lab-sps30-00f8"]
    t.exec("_verify_wdt=machine.WDT(timeout=120000);_verify_wdt.feed()")
    for entry in manifest["files"]:
        t.exec("_verify_wdt.feed()")
        raw = bytes(t.fs_readfile(entry["path"]))
        assert len(raw)==entry["size"] and hashlib.sha256(raw).hexdigest()==entry["sha256"],entry["path"]
        t.exec("compile(open("+repr(entry["path"])+",'rb').read(),"+repr(entry["path"])+",'exec')")
    actual_config = bytes(t.fs_readfile("config.json"))
    assert actual_config==expected_config
    state = json.loads(t.fs_readfile("ota_state.json"))
    assert state["state"]=="idle" and state["current_version"]==manifest["firmware_version"]
    assert json.loads(t.exec("print(ujson.dumps('ota_transaction.json' not in os.listdir()))"))
    result = {"identity":identity,"files":len(manifest["files"]),"hashes_ok":True,
              "micropython_compile_ok":True,"config_unchanged":True,"transaction_pending":False,
              "version":state["current_version"],"request_id":state.get("request_id")}
    a.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result),flush=True)
    t.exec_raw_no_follow("import machine;machine.reset()")
