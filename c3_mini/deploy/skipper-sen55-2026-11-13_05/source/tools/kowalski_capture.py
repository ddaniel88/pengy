"""Kowalski capture CLI; refuse OTA unless the public bytes match reviewed release."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import urllib.request
from rico_mqtt import Client, broker

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "deploy/kowalski-sps30-2026-11-13_01"
UID = "pengy-wifi-kowalski-a9a4"
MANIFEST_SHA = "a92120a91fb63c65de44a7edf8547c71c8237a8a7c21b645fe0029da72e72246"


def manifest_url(config):
    ota = config.get("ota", {})
    direct = (ota.get("manifest_url") or "").strip()
    if direct:
        return direct
    channel = str(ota.get("channel", "latest")).strip().lower()
    key = "beta_manifest_url" if channel == "beta" else "latest_manifest_url"
    return ota.get(key) or "https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/C3mini-SEN55/ota/latest/manifest.json"


def get(url, limit):
    with urllib.request.urlopen(url, timeout=20) as response:
        return response.read(limit + 1)


def verify_public(config):
    raw = get(manifest_url(config), 65536)
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA:
        raise ValueError("Configured public manifest is not the reviewed Kowalski package; no OTA command sent")
    manifest = json.loads(raw)
    for entry in manifest["files"]:
        data = get(entry["url"], entry["size"])
        if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("Public artifact differs: " + entry["path"])
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("ota", "watch"))
    p.add_argument("--config", type=Path, default=BASE/"kowalski.local.json")
    p.add_argument("--seconds", type=int, default=3600)
    p.add_argument("--log", type=Path, default=BASE/"kowalski-live.jsonl")
    p.add_argument("--send", action="store_true")
    args = p.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    if config["device"]["uid"] != UID:
        p.error("Config does not belong to Kowalski")
    cfg = broker(config)
    if args.action == "watch":
        command = [sys.executable, "-u", str(ROOT/"tools/rico_mqtt.py"), "--config", str(args.config),
                   "--device", UID, "--action", "watch", "--seconds", str(args.seconds), "--log", str(args.log)]
        if args.send:
            command.append("--send")
        raise SystemExit(subprocess.call(command, cwd=ROOT))
    if not args.send:
        print(json.dumps({"dry_run":True, "device":UID,"retain":False,"qos":1,
                          "manifest_url":manifest_url(config),"required_manifest_sha256":MANIFEST_SHA,
                          "public_hash_check_required_before_send":True}))
        return
    try:
        manifest = verify_public(config)
    except Exception as exc:
        p.exit(1, str(exc) + "\n")
    client = Client(cfg)
    try:
        client.connect()
        client.publish(cfg["base_topic"]+"/"+UID+"/cmd",
                       json.dumps({"op":"ota","token":config["security"]["ota_token"]}))
        print("Sent one Kowalski OTA command after verifying public", manifest["firmware_version"], "retain=False")
    finally:
        client.close()


if __name__ == "__main__":
    main()
