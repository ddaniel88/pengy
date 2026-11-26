"""Send a diagnostic request followed by OTA to an explicitly isolated lab UID."""
import argparse
import json
from rico_mqtt import Client, broker

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--config", required=True)
p.add_argument("--seq", type=int, required=True)
a = p.parse_args()
with open(a.config, encoding="utf-8") as stream:
    config = json.load(stream)
uid = config["device"]["uid"]
if uid != "pengy-lab-sps30-00f8":
    p.error("This test only permits the isolated spare S3")
cfg = broker(config)
topic = cfg["base_topic"] + "/" + uid + "/cmd"
token = config["security"]["ota_token"]
client = Client(cfg)
try:
    client.connect()
    client.publish(topic, json.dumps({"op": "sps30_diag", "action": "observe",
                                    "test_id": "lab-ota-interleave", "seq": a.seq, "token": token}))
    client.publish(topic, json.dumps({"op": "ota", "token": token}))
    print("Lab observe and OTA requests acknowledged by broker; inspect serial ordering")
finally:
    client.close()
