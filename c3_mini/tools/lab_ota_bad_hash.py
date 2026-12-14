"""One deliberate bad manifest pin; only the explicitly isolated spare UID."""
import argparse
import json
from pathlib import Path
from rico_mqtt import Client, broker

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--config",type=Path,required=True)
p.add_argument("--send",action="store_true")
a = p.parse_args()
config = json.loads(a.config.read_text())
uid = config["device"]["uid"]
if uid != "pengy-lab-sps30-00f8": p.error("Lab identity required")
if not a.send:
    print("Dry run: lab-bad-hash, expected rejection before file download")
else:
    cfg = broker(config)
    client = Client(cfg)
    try:
        client.connect()
        client.publish(cfg["base_topic"]+"/"+uid+"/cmd/ota",json.dumps({
            "op":"ota","device":uid,"request_id":"lab-bad-hash",
            "token":config["security"]["ota_token"],
            "manifest_url":"http://192.168.100.26:8765/ota-stability/03/manifest.json",
            "manifest_sha256":"0"*64}))
        print("Sent one intentionally wrong pin to the isolated spare")
    finally: client.close()
