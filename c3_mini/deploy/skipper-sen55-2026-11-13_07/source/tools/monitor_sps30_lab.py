"""Bounded serial capture for the explicitly isolated test board only."""
import argparse
import json
from pathlib import Path
import time
import serial
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--port", required=True)
p.add_argument("--config", required=True)
p.add_argument("--seconds", type=int, default=240)
p.add_argument("--log", required=True)
p.add_argument("--reset", action="store_true")
a = p.parse_args()
config = json.loads(Path(a.config).read_text(encoding="utf-8"))
if not config["device"]["uid"].startswith("pengy-lab-"):
    p.error("This tool requires a lab identity")
private = []
for section in ("wifi", "security", "mqtt_primary", "mqtt_secondary"):
    for key, value in config.get(section, {}).items():
        if ("password" in key or "token" in key or "pin" in key) and isinstance(value, str) and value:
            private.append(value)

def redact(text):
    for value in private:
        text = text.replace(value, "[REDACTED]")
    return text

deadline = time.monotonic() + a.seconds
with serial.Serial(a.port, 115200, timeout=0.5) as port, open(a.log, "a", encoding="utf-8") as log:
    if a.reset:
        port.write(b"\x03\x03\x02")
        time.sleep(0.2)
        port.write(b"\x04")
    pending = b""
    while time.monotonic() < deadline:
        try:
            data = port.read(port.in_waiting or 1)
        except serial.SerialException:
            port.close()
            print("[LAB] USB disconnected during reset; reconnecting", flush=True)
            while time.monotonic() < deadline:
                try:
                    port.open()
                    break
                except serial.SerialException:
                    time.sleep(0.5)
            continue
        if not data:
            continue
        pending += data
        while b"\n" in pending:
            line, pending = pending.split(b"\n", 1)
            line = redact(line.decode("utf-8", errors="replace").rstrip())
            log.write(line + "\n")
            log.flush()
            print(line, flush=True)
