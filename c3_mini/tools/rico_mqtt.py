"""Small MQTT 3.1.1 CLI. Dry-run by default; credentials stay in local config."""
import argparse
import json
import secrets
import socket
import ssl
import struct
import time


def string(value):
    value = value.encode() if isinstance(value, str) else value
    return struct.pack("!H", len(value)) + value


class Client:
    def __init__(self, cfg):
        self.cfg = cfg
        self.sock = None

    def send(self, header, data):
        length = len(data)
        encoded = bytearray([header])
        while True:
            digit = length % 128
            length //= 128
            encoded.append(digit | (128 if length else 0))
            if not length:
                break
        self.sock.sendall(bytes(encoded) + data)

    def read_exact(self, length):
        result = b""
        while len(result) < length:
            part = self.sock.recv(length - len(result))
            if not part:
                raise EOFError("MQTT connection closed")
            result += part
        return result

    def receive(self):
        header = self.read_exact(1)[0]
        length = 0
        multiplier = 1
        for _ in range(4):
            digit = self.read_exact(1)[0]
            length += (digit & 127) * multiplier
            if not digit & 128:
                break
            multiplier *= 128
        if length > 131072:
            raise ValueError("MQTT packet too large")
        return header, self.read_exact(length)

    def connect(self):
        cfg = self.cfg
        host = cfg.get("server") or cfg.get("host") or cfg.get("broker")
        sock = socket.create_connection((host, int(cfg.get("port", 8883 if cfg.get("tls") else 1883))), 15)
        if cfg.get("tls"):
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        self.sock = sock
        self.sock.settimeout(10)
        flags = 2
        payload = string("pengy-investigator-" + secrets.token_hex(6))
        user = cfg.get("user") or cfg.get("username")
        password = cfg.get("password")
        if user:
            flags |= 128
            payload += string(user)
            if password:
                flags |= 64
                payload += string(password)
        self.send(0x10, string("MQTT") + bytes([4, flags]) + struct.pack("!H", 60) + payload)
        header, data = self.receive()
        if header != 0x20 or len(data) != 2 or data[1] != 0:
            raise RuntimeError("MQTT connect rejected")

    def publish(self, topic, data):
        # Wait for PUBACK before closing TLS; commands are never retained.
        self.send(0x32, string(topic) + b"\x00\x02" + data.encode())
        header, response = self.receive()
        if header != 0x40 or response != b"\x00\x02":
            raise RuntimeError("MQTT command was not acknowledged")

    def subscribe(self, topic):
        self.send(0x82, b"\x00\x01" + string(topic) + b"\x00")
        header, data = self.receive()
        if header != 0x90 or data[-1] == 128:
            raise RuntimeError("MQTT subscription rejected")

    def messages(self, seconds):
        deadline = time.monotonic() + seconds
        next_ping = time.monotonic() + 20
        self.sock.settimeout(1)
        while time.monotonic() < deadline:
            if time.monotonic() >= next_ping:
                self.send(0xC0, b"")
                next_ping = time.monotonic() + 20
            try:
                header, data = self.receive()
            except socket.timeout:
                continue
            if header & 0xF0 != 0x30:
                continue
            length = struct.unpack("!H", data[:2])[0]
            topic = data[2:2+length].decode()
            offset = 2 + length
            if header & 6:
                offset += 2
            yield {"received_unix": time.time(), "retained": bool(header & 1),
                   "topic": topic, "payload": json.loads(data[offset:])}

    def close(self):
        if self.sock:
            try:
                self.send(0xE0, b"")
            finally:
                self.sock.close()


def broker(config):
    sec = config.get("security", {})
    for name in ("mqtt_primary", "mqtt_secondary"):
        cfg = config.get(name, {})
        if (cfg.get("enabled") and cfg.get("allow_ota_commands")
                and (not sec.get("require_secure_ota") or cfg.get("tls"))):
            return cfg
    raise ValueError("No configured command broker")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    p.add_argument("--device", required=True, help="Must match config device.uid")
    p.add_argument("--action", choices=("ota", "observe", "restart", "reset", "clean", "cancel", "watch"), required=True)
    p.add_argument("--test-id", default="rico-20261112")
    p.add_argument("--seq", type=int)
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--send", action="store_true")
    p.add_argument("--log", help="Optional JSONL file for explicitly flushed watch events")
    args = p.parse_args()
    with open(args.config, encoding="utf-8-sig") as stream:
        config = json.load(stream)
    if config["device"]["uid"] != args.device:
        p.error("Device identity differs from config")
    cfg = broker(config)
    root = cfg["base_topic"] + "/" + args.device
    message = {"op": "ota", "token": config["security"]["ota_token"]}
    if args.action not in ("ota", "watch"):
        if args.seq is None:
            p.error("Diagnostics require a strictly increasing --seq")
        message.update(op="sps30_diag", action=args.action, test_id=args.test_id, seq=args.seq)
    if not args.send:
        print(json.dumps({"device": args.device, "action": args.action,
                          "topic": root + ("/#" if args.action == "watch" else "/cmd"),
                          "retain": False, "qos": 1, "dry_run": True}))
    else:
        client = Client(cfg)
        try:
            client.connect()
            if args.action == "watch":
                client.subscribe(root + "/#")
                print("Watching", root + "/#", flush=True)
                for event in client.messages(args.seconds):
                    # Command messages contain tokens and must never enter logs.
                    if "/cmd" not in event["topic"]:
                        line = json.dumps(event)
                        if args.log:
                            with open(args.log, "a", encoding="utf-8") as stream:
                                stream.write(line + "\n")
                        print(line, flush=True)
            else:
                client.publish(root + "/cmd", json.dumps(message))
                print("Sent", args.action, "to", args.device, "retain=False")
        finally:
            client.close()
