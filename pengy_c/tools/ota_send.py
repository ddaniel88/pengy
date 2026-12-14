"""Sends an OTA command to a Pengy C++ device and follows it to the end.

Without --send it only checks and shows the plan; nothing is sent.

    python tools/ota_send.py                       # check the release, show the plan
    python tools/ota_send.py --send                # send OTA and follow it
    python tools/ota_send.py --watch 300           # only watch the device's messages
    python tools/ota_send.py --config other.json --device <uid> --send

Before sending it checks that the public manifest (ota.manifest_url with {chip})
matches the local releases/<chip>/manifest.json (version, size, SHA-256) and that the
public .bin has that size and SHA-256. Then it sends {"op":"ota",...} on
<base_topic>/<uid>/cmd (QoS 1, never retained) and follows ota_status and the boot
diag until confirmed, rolled_back, up_to_date, failed, rejected or the timeout.

The token is read from the config and never printed or logged; command topics are
never logged. Exit code 0 = confirmed or up_to_date, 1 = anything else.
Standard Python library only. Guide (Serbian): docs/UPUTSTVO_OTA.md
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import secrets
import socket
import ssl
import struct
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
FINAL_OK = {"confirmed", "up_to_date"}
FINAL_BAD = {"failed", "rejected", "rolled_back"}


def now():
    return datetime.datetime.now().strftime("%H:%M:%S")


def say(text):
    print(f"{now()} {text}", flush=True)


def mqtt_string(value):
    value = value.encode() if isinstance(value, str) else value
    return struct.pack("!H", len(value)) + value


class Mqtt:
    """Minimal MQTT 3.1.1 client: TLS, QoS 1 publish, QoS 0 subscriptions."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.sock = None
        self.packet_id = 0

    def _send(self, header, data):
        length = len(data)
        encoded = bytearray([header])
        while True:
            digit = length % 128
            length //= 128
            encoded.append(digit | (128 if length else 0))
            if not length:
                break
        self.sock.sendall(bytes(encoded) + data)

    def _read(self, n):
        out = b""
        while len(out) < n:
            part = self.sock.recv(n - len(out))
            if not part:
                raise EOFError("broker closed the connection")
            out += part
        return out

    def _receive(self):
        header = self._read(1)[0]
        length, mult = 0, 1
        for _ in range(4):
            digit = self._read(1)[0]
            length += (digit & 127) * mult
            if not digit & 128:
                break
            mult *= 128
        return header, self._read(length)

    def _next_id(self):
        self.packet_id = self.packet_id % 65535 + 1
        return self.packet_id

    def connect(self):
        host = self.cfg["host"]
        port = int(self.cfg.get("port", 8883 if self.cfg.get("tls", True) else 1883))
        sock = socket.create_connection((host, port), 15)
        if self.cfg.get("tls", True):
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        self.sock = sock
        self.sock.settimeout(15)
        flags = 2  # clean session
        payload = mqtt_string("pengy-ota-send-" + secrets.token_hex(4))
        if self.cfg.get("username"):
            flags |= 128
            payload += mqtt_string(self.cfg["username"])
            if self.cfg.get("password"):
                flags |= 64
                payload += mqtt_string(self.cfg["password"])
        self._send(0x10, mqtt_string("MQTT") + bytes([4, flags]) + struct.pack("!H", 60) + payload)
        header, data = self._receive()
        if header != 0x20 or len(data) != 2 or data[1] != 0:
            raise RuntimeError("broker refused the connection (check host, user, password)")

    def subscribe(self, topic):
        pid = self._next_id()
        self._send(0x82, struct.pack("!H", pid) + mqtt_string(topic) + b"\x00")
        while True:
            header, data = self._receive()
            if header == 0x90:
                if data[-1] == 0x80:
                    raise RuntimeError(f"subscription to {topic} refused")
                return

    def publish_qos1(self, topic, text):
        """Publishes without retain and waits for PUBACK. Messages received meanwhile are returned."""
        pid = self._next_id()
        self._send(0x32, mqtt_string(topic) + struct.pack("!H", pid) + text.encode())
        early = []
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            header, data = self._receive()
            if header == 0x40 and data == struct.pack("!H", pid):
                return early
            if header & 0xF0 == 0x30:
                early.append(self._parse_publish(header, data))
        raise RuntimeError("broker did not acknowledge the command (no PUBACK)")

    @staticmethod
    def _parse_publish(header, data):
        n = struct.unpack("!H", data[:2])[0]
        topic = data[2:2 + n].decode("utf-8", "replace")
        offset = 2 + n + (2 if header & 6 else 0)
        raw = data[offset:].decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw  # e.g. status "online" / "offline"
        return {"topic": topic, "retained": bool(header & 1), "payload": payload}

    def messages(self, seconds):
        deadline = time.monotonic() + seconds
        next_ping = time.monotonic() + 20
        self.sock.settimeout(1)
        while time.monotonic() < deadline:
            if time.monotonic() >= next_ping:
                self._send(0xC0, b"")
                next_ping = time.monotonic() + 20
            try:
                header, data = self._receive()
            except socket.timeout:
                continue
            if header & 0xF0 == 0x30:
                yield self._parse_publish(header, data)

    def close(self):
        if self.sock:
            try:
                self._send(0xE0, b"")
            except OSError:
                pass
            self.sock.close()


def fetch(url, limit):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "pengy-ota-send"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{url}: larger than {limit} bytes")
    return data


def check_release(manifest_url, chip, skip_bin):
    """Returns (ok, public manifest or None). Prints what it finds."""
    ok = True
    local_path = ROOT / "releases" / chip / "manifest.json"
    local = json.loads(local_path.read_text(encoding="utf-8")) if local_path.is_file() else None
    try:
        public = json.loads(fetch(manifest_url, 4096))
    except Exception as e:  # noqa: BLE001 - shown to the user as is
        say(f"ERROR public manifest {manifest_url}: {e}")
        say("      (HTTP 404: repository private, wrong URL, or not pushed yet; the device "
            "fetches without a login)")
        return False, None
    say(f"public manifest: version {public.get('version')}, size {public.get('size')}, chip {public.get('chip')}")
    if public.get("device_type") != "pengy-c" or public.get("chip") != chip:
        say(f"ERROR manifest is not for pengy-c / {chip}")
        ok = False
    if local is None:
        say(f"note: no local {local_path.relative_to(ROOT)}, comparison skipped")
    else:
        for key in ("version", "size", "sha256", "url"):
            if local.get(key) != public.get(key):
                say(f"ERROR local and public manifest differ in '{key}' "
                    f"(push not done, or raw.githubusercontent cache: wait a few minutes)")
                ok = False
    if ok and not skip_bin:
        try:
            data = fetch(public["url"], 8 * 1024 * 1024)
        except Exception as e:  # noqa: BLE001
            say(f"ERROR public image {public['url']}: {e}")
            return False, public
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != public["size"] or digest != public["sha256"]:
            say(f"ERROR public image: size {len(data)}, sha256 {digest[:16]}... does not match the manifest")
            ok = False
        else:
            say("public image: size and SHA-256 match the manifest")
    return ok, public


def describe(event):
    topic = event["topic"].rsplit("/", 1)[-1]
    p = event["payload"]
    if topic == "ota_status" and isinstance(p, dict):
        extra = f" ({p['detail']})" if p.get("detail") else ""
        return f"ota_status {p.get('status')}{extra}, fw {p.get('fw')}, request_id {p.get('request_id', '-')}"
    if topic == "diag" and isinstance(p, dict):
        kind = p.get("kind")
        if kind == "boot":
            text = (f"boot diag: fw {p.get('fw')}, {p.get('partition')}, ota_state {p.get('ota_state')}, "
                    f"reset_reason {p.get('reset_reason')}")
            if p.get("ota_last_invalid"):
                text += f", ota_last_invalid {p['ota_last_invalid']}"
            if p.get("crash"):
                text += f", CRASH {json.dumps(p['crash'])}"
            return text
        return f"diag {kind}: fw {p.get('fw')}, uptime {int(p.get('uptime_ms', 0) / 1000)} s"
    if topic == "status":
        return f"status {p}" + (" (retained)" if event["retained"] else "")
    if topic == "minute" and isinstance(p, dict) and not event["retained"]:
        return f"minute ts {p.get('ts')}"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "config" / "device" / "config.json"),
                    help="device config (default: config/device/config.json)")
    ap.add_argument("--device", help="UID; must match device.uid in the config (default: from the config)")
    ap.add_argument("--chip", default="esp32s3", choices=("esp32s3", "esp32"))
    ap.add_argument("--request-id", help="default: ota-<version>-<HHMMSS>")
    ap.add_argument("--timeout", type=int, default=900,
                    help="seconds to follow after sending (default 900: 600 s trial + margin)")
    ap.add_argument("--skip-bin-check", action="store_true", help="do not download the public .bin")
    ap.add_argument("--send", action="store_true", help="really send the OTA command")
    ap.add_argument("--watch", type=int, metavar="SECONDS", help="only watch the device's messages")
    ap.add_argument("--log", help="append every received message (never commands) to this JSONL file")
    args = ap.parse_args()

    config = json.loads(pathlib.Path(args.config).read_text(encoding="utf-8-sig"))
    uid = config["device"]["uid"]
    if args.device and args.device != uid:
        ap.error(f"--device {args.device} differs from device.uid in the config")
    mq = config["mqtt_primary"]
    root = f"{mq['base_topic']}/{uid}"
    token = config.get("security", {}).get("ota_token", "")

    def log(event):
        if args.log and "/cmd" not in event["topic"]:
            with open(args.log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"rx": now(), **event}) + "\n")

    if args.watch:
        client = Mqtt(mq)
        client.connect()
        client.subscribe(root + "/#")
        say(f"watching {root}/# for {args.watch} s")
        try:
            for e in client.messages(args.watch):
                if "/cmd" in e["topic"]:
                    continue  # commands carry the token
                log(e)
                text = describe(e)
                say(text if text else f"{e['topic'].rsplit('/', 1)[-1]} {json.dumps(e['payload'])[:300]}")
        finally:
            client.close()
        return 0

    template = config.get("ota", {}).get("manifest_url", "")
    if not template:
        say("ERROR ota.manifest_url is missing in the config: the device rejects OTA (no_manifest_url)")
        return 1
    if not config.get("security", {}).get("ota_enabled", True) or not token:
        say("ERROR security.ota_enabled is false or ota_token is empty: the device ignores OTA")
        return 1
    manifest_url = template.replace("{chip}", args.chip)
    say(f"device {uid}, topic {root}/cmd, manifest {manifest_url}")

    ok, public = check_release(manifest_url, args.chip, args.skip_bin_check)
    if not ok:
        say("release check failed, nothing sent")
        return 1
    rid = args.request_id or f"ota-{public['version']}-{time.strftime('%H%M%S')}"
    rid = re.sub(r"[^A-Za-z0-9._:-]", "", rid)[:40]
    if not args.send:
        say(f"plan: send OTA (request_id {rid}, retain=false, QoS 1) and follow up to {args.timeout} s")
        say("dry run: nothing sent; add --send to send")
        return 0

    client = Mqtt(mq)
    client.connect()
    for suffix in ("ota_status", "diag", "status", "minute"):
        client.subscribe(f"{root}/{suffix}")
    message = json.dumps({"op": "ota", "token": token, "request_id": rid})
    early = client.publish_qos1(f"{root}/cmd", message)
    say(f"sent OTA, request_id {rid}; following up to {args.timeout} s (trial boot can take ~10 min)")

    result = None
    rebooted = False
    try:
        events = list(early)

        def stream():
            yield from events
            yield from client.messages(args.timeout)

        for e in stream():
            log(e)
            p = e["payload"]
            topic = e["topic"].rsplit("/", 1)[-1]
            if e["retained"] and topic in ("minute", "status"):
                continue
            text = describe(e)
            if text:
                say(text)
            if topic == "ota_status" and isinstance(p, dict):
                if p.get("request_id") not in (rid, None, ""):
                    continue
                status = p.get("status")
                if status == "rebooting":
                    rebooted = True
                if status in FINAL_OK or status in FINAL_BAD:
                    result = status
                    break
            if topic == "diag" and isinstance(p, dict) and p.get("kind") == "boot" and rebooted:
                if p.get("ota_state") == "valid" and p.get("fw") != public["version"]:
                    say(f"boot diag shows the OLD fw {p.get('fw')}: rollback; waiting for rolled_back "
                        "(firmware before 2026-12-14_05 does not send it)")
    finally:
        client.close()

    if result is None:
        say(f"no final status within {args.timeout} s; check the device (ping, boot diag)")
        return 1
    hints = {
        "confirmed": "OK: new version confirmed. Watch the device for at least 10 more minutes.",
        "up_to_date": "nothing to do: the device already runs this version or a newer one.",
        "failed": "OTA failed, the device keeps the old version. See docs/UPUTSTVO_OTA.md, section 6.",
        "rejected": "OTA rejected (no_manifest_url / trial_pending / busy / no_memory). See docs/UPUTSTVO_OTA.md.",
        "rolled_back": "new version did not confirm itself; the old one runs. Decode a crash with the .elf of "
                       "the rejected version (ota_last_invalid). See docs/UPUTSTVO_OTA.md, section 6.",
    }
    say(f"RESULT {result}: {hints[result]}")
    return 0 if result in FINAL_OK else 1


if __name__ == "__main__":
    sys.exit(main())
