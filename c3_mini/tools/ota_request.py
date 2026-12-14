"""Dry-run first: request an exact per-device OTA manifest with a pinned hash."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import urllib.request
from rico_mqtt import Client, broker


def fetch(url, maximum):
    with urllib.request.urlopen(url, timeout=20) as response:
        return response.read(maximum+1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--device",required=True)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--manifest-url",required=True)
    p.add_argument("--request-id",default=None)
    p.add_argument("--send",action="store_true")
    a = p.parse_args()
    config = json.loads(a.config.read_text(encoding="utf-8-sig"))
    if config["device"]["uid"] != a.device:
        p.error("Device identity differs from config")
    security = config.get("security",{})
    if not security.get("ota_enabled",True) or not security.get("ota_token"):
        p.error("Configured OTA must be enabled and have a token")
    schemes = ("https://",) if security.get("require_secure_ota") else ("https://","http://")
    if not a.manifest_url.startswith(schemes) or len(a.manifest_url)>512:
        p.error("Manifest URL conflicts with configured transport policy")
    request_id = a.request_id or "ota-"+secrets.token_hex(8)
    if not 1 <= len(request_id) <= 48 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in request_id):
        p.error("Invalid request ID")
    raw = a.manifest.read_bytes()
    if len(raw)>32768:
        p.error("Manifest exceeds device bound")
    manifest = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    cfg = broker(config)
    summary = {"dry_run":not a.send,"device":a.device,"request_id":request_id,
               "version":manifest["firmware_version"],"manifest_sha256":digest,
               "files":len(manifest["files"]),"retain":False,"qos":1}
    print(json.dumps(summary),flush=True)
    if not a.send:
        return
    if hashlib.sha256(fetch(a.manifest_url,32768)).hexdigest()!=digest:
        p.error("Remote manifest differs; command not sent")
    for entry in manifest["files"]:
        url = entry["url"]
        if not url.startswith(("http://","https://")):
            url = manifest["base_url"].rstrip("/")+"/"+url
        data = fetch(url,entry["size"])
        if len(data)!=entry["size"] or hashlib.sha256(data).hexdigest()!=entry["sha256"]:
            p.error("Remote artifact differs; command not sent")
    client = Client(cfg)
    try:
        client.connect()
        client.publish(cfg["base_topic"]+"/"+a.device+"/cmd/ota",json.dumps({
            "op":"ota","device":a.device,"request_id":request_id,
            "token":security["ota_token"],"manifest_url":a.manifest_url,"manifest_sha256":digest}))
        print("Broker acknowledged command; wait for matching /ota_status and new boot",flush=True)
    finally:
        client.close()


if __name__ == "__main__": main()
