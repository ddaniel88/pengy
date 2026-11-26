"""Run via mpremote ONLY on the isolated lab board, with lab_expected.json."""
import ujson
import uhashlib
import ubinascii
import os
import sys
import machine


def digest(data):
    return ubinascii.hexlify(uhashlib.sha256(data).digest()).decode()


with open("lab_expected.json") as stream:
    expected = ujson.load(stream)
with open("config.json", "rb") as stream:
    config_bytes = stream.read()
config = ujson.loads(config_bytes)
assert config["device"]["uid"] == "pengy-lab-sps30-00f8"
assert ubinascii.hexlify(machine.unique_id()) == b"1cdbd45c00f8"
assert digest(config_bytes) == expected["config_sha"]
verified = []
for path, sha in expected["hashes"].items():
    with open(path, "rb") as stream:
        data = stream.read()
    assert digest(data) == sha, path
    compile(data, path, "exec")
    verified.append(path)
with open("ota_state.json") as stream:
    state = ujson.load(stream)
assert state["current_version"] == expected["version"]
assert state["state"] == "idle"
assert "ota_transaction.json" not in os.listdir()
print("VERIFIED", ujson.dumps({"version": expected["version"], "files": len(verified),
      "hashes_ok": True, "micropython_compile_ok": True, "config_unchanged": True,
      "transaction_pending": False, "state": state["state"],
      "runtime": str(sys.implementation)}))
