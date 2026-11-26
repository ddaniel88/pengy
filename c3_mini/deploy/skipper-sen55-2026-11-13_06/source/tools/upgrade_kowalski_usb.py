"""Install the reviewed .01 application over USB; preserve device config/runtime.

Default is a local plan. Hardware is accessed only with --apply --port COMx.
No MicroPython flashing, erase, SPS30 commands or config writes.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "deploy/kowalski-sps30-2026-11-13_01"
PACKAGE = BASE / "package"
VERSION = "2026-11-13_01"
MANIFEST_SHA = "a92120a91fb63c65de44a7edf8547c71c8237a8a7c21b645fe0029da72e72246"
PHYSICAL_UID = "9c139eaba9a4"
DEVICE_UID = "pengy-wifi-kowalski-a9a4"
PM_FILTER_SHA = "ab288b057d71b96b00fe3f009d05d5e029346893b5e279f182a43cf13ac0caec"
BOOT_UPDATES = ("update_sensor_community.py", "update_pengy_api.py", "update_setup.py")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(path):
    return (isinstance(path, str) and 0 < len(path) <= 100 and "\\" not in path
            and ":" not in path and all(p not in ("", ".", "..") for p in path.split("/")))


def package():
    raw = (PACKAGE / "manifest.json").read_bytes()
    if sha(raw) != MANIFEST_SHA:
        raise ValueError("Reviewed manifest differs")
    manifest = json.loads(raw)
    if manifest["firmware_version"] != VERSION or len(manifest["files"]) != 15:
        raise ValueError("Unexpected release")
    paths = set()
    for entry in manifest["files"]:
        path = entry["path"]
        if not safe_path(path) or not path.endswith(".py") or path in paths:
            raise ValueError("Invalid/duplicate firmware path")
        paths.add(path)
        data = (PACKAGE / (path + ".ota")).read_bytes()
        if len(data) != entry["size"] or sha(data) != entry["sha256"]:
            raise ValueError("Artifact differs: " + path)
        ast.parse(data, filename=path)
    if manifest["total_size"] != 133872 or sum(e["size"] for e in manifest["files"]) != 133872:
        raise ValueError("Unexpected package size")
    return manifest


def validate_identity(info):
    if info["physical_uid"] != PHYSICAL_UID or info["device_uid"] != DEVICE_UID:
        raise ValueError("Wrong device: no firmware writes allowed")
    if info.get("board") != "esp32s3_n16r8" or info.get("epoch") != 2000:
        raise ValueError("Unexpected board/runtime epoch; inspect before upgrading")


class UsbDevice:
    def __init__(self, port):
        import serial
        from serial.tools import list_ports
        from mpremote.transport_serial import SerialTransport
        native = any(p.device.upper() == port.upper() and p.vid == 0x303A for p in list_ports.comports())
        if native:
            # The native S3 USB console needs normal terminal control lines.
            # DTR/RTS both disabled corrupted its output in this lab check.
            t = SerialTransport(port, 115200)
        else:
            # CH343/UART: avoid toggling external reset/boot control lines.
            t = SerialTransport.__new__(SerialTransport)
            t.in_raw_repl = False
            t.use_raw_paste = True
            t.device_name = port
            t.mounted = False
            t.serial = serial.Serial(None, baudrate=115200, timeout=None, inter_byte_timeout=1)
            t.serial.port = port
            t.serial.dtr = False
            t.serial.rts = False
            t.serial.open()
        self.transport = t
        try:
            t.enter_raw_repl(soft_reset=False)
        except Exception:
            t.close()
            raise

    def close(self):
        self.transport.close()

    def info(self):
        return json.loads(self.transport.exec("""import machine,ubinascii,ujson,time
_usb_config = ujson.loads(open('config.json').read())
print(ujson.dumps({'physical_uid':ubinascii.hexlify(machine.unique_id()).decode(),
 'device_uid':_usb_config['device']['uid'],'board':_usb_config['device'].get('board'),
 'epoch':time.gmtime(0)[0]}))"""))

    def begin(self):
        self.transport.exec("_usb_wdt = machine.WDT(timeout=120000); _usb_wdt.feed()")

    def feed(self):
        self.transport.exec("_usb_wdt.feed()")

    def read(self, path):
        self.feed()
        data = bytes(self.transport.fs_readfile(path, chunk_size=256))
        self.feed()
        return data

    def inventory(self):
        self.transport.exec("""import os,uhashlib
_usb_files = {}
def _usb_walk(path):
 for name in os.listdir(path or '/'):
  full = path+'/'+name if path else name
  st = os.stat(full)
  if st[0] & 0x4000:
   _usb_walk(full)
  else:
   h = uhashlib.sha256()
   with open(full,'rb') as f:
    while True:
     block = f.read(1024)
     if not block: break
     h.update(block)
     _usb_wdt.feed()
   _usb_files[full] = {'size':st[6],'sha256':ubinascii.hexlify(h.digest()).decode()}
_usb_walk('')
_usb_names = sorted(_usb_files)""")
        count = int(self.transport.exec("print(len(_usb_names))"))
        result = {}
        # Native S3 USB console corrupted one large inventory print in the lab.
        # Keep each response small and framed, then validate every backed-up hash.
        for i in range(count):
            raw = self.transport.exec("_usb_wdt.feed(); _usb_key = _usb_names[" + str(i)
                                      + "]; print('USB_FILE ' + ujson.dumps([_usb_key,_usb_files[_usb_key]]))")
            lines = [line[len(b"USB_FILE "):] for line in raw.splitlines() if line.startswith(b"USB_FILE ")]
            if len(lines) != 1:
                raise ValueError("Expected one framed inventory record")
            name, metadata = json.loads(lines[0])
            if name in result:
                raise ValueError("Duplicate inventory record")
            result[name] = metadata
        return result

    def stage(self, path, data):
        self.feed()
        self.transport.fs_writefile(path + ".ota", data, chunk_size=512)
        self.feed()

    def compile_staged(self, path):
        self.transport.exec("_usb_wdt.feed(); compile(open(" + repr(path + ".ota") + ",'rb').read()," + repr(path) + ",'exec')")

    def activate(self, manifest):
        # Execute the SAME reviewed recovery implementation from staged bytes.
        # Its transaction handles all 15 files, including first USB provisioning
        # of boot/recovery. The running app confirms trial health after reboot.
        transaction_manifest = {"firmware_version":manifest["firmware_version"],
                                "files":[{"path":e["path"]} for e in manifest["files"]]}
        code = "_usb_manifest = ujson.loads(" + repr(json.dumps(transaction_manifest)) + ")\n"
        code += "_usb_recovery = {'__name__':'_usb_recovery'}\n"
        code += "exec(compile(open('ota_recovery.py.ota','rb').read(),'ota_recovery.py','exec'),_usb_recovery)\n"
        code += "_usb_recovery['activate'](_usb_manifest, _usb_wdt.feed)\n"
        output, error = self.transport.exec_raw(code, timeout=60)
        if error:
            raise RuntimeError("Device activation failed: " + error.decode(errors="replace"))

    def reset(self):
        self.transport.exec_raw_no_follow("import machine; machine.reset()")


def install(device, manifest, output):
    info = device.info()
    validate_identity(info)
    device.begin()
    inventory = device.inventory()
    if "ota_transaction.json" in inventory:
        raise ValueError("Existing OTA transaction: resolve recovery before a new USB install")
    if any(path in inventory for path in BOOT_UPDATES):
        raise ValueError("Pending boot update file: inspect it before upgrading")
    for path in inventory:
        if not safe_path(path):
            raise ValueError("Unsafe backup path")
    source = device.read("main.py")
    match = re.search(rb'FIRMWARE_VERSION\s*=\s*"([^"]+)"', source)
    old_version = match.group(1).decode() if match else None
    if old_version not in ("2026-11-06_03", VERSION):
        raise ValueError("Unexpected installed version: " + str(old_version))
    if sha(device.read("sensors/pm_validation.py")) != PM_FILTER_SHA:
        raise ValueError("Installed PM policy differs; inspect before upgrade")
    config = device.read("config.json")
    # A fresh complete file backup also preserves old .ota/.bak files and OTA
    # state as evidence of the failed remote attempt. Never log private content.
    output.mkdir(parents=True, exist_ok=False)
    (output / ".gitignore").write_text("*\n", encoding="utf-8")
    print("Identity verified; backing up", len(inventory), "files", flush=True)
    for index, (path, expected) in enumerate(inventory.items(), 1):
        data = device.read(path)
        if len(data) != expected["size"] or sha(data) != expected["sha256"]:
            raise ValueError("Device changed during backup: " + path)
        target = output / "before" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if index % 10 == 0:
            print("Backed up and verified", index, "/", len(inventory), flush=True)
    (output / "before-inventory.json").write_text(json.dumps(inventory, indent=2), encoding="utf-8")
    if device.inventory() != inventory:
        raise ValueError("Device changed after backup")
    print("Fresh backup verified; staging reviewed firmware", flush=True)
    report = {"identity":info,"version_before":old_version,"version_target":VERSION,
              "config_sha256":sha(config),"backed_up_files":len(inventory),
              "staged_verified":False,"activated_verified":False,"runtime_confirmed":False}
    (output / "install.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for entry in manifest["files"]:
        path = entry["path"]
        data = (PACKAGE / (path + ".ota")).read_bytes()
        device.stage(path, data)
        if sha(device.read(path + ".ota")) != entry["sha256"]:
            raise ValueError("Staged hash mismatch: " + path)
        device.compile_staged(path)
        print("Staged and compiled", path, flush=True)
    if device.read("config.json") != config:
        raise ValueError("Config changed before activation")
    report["staged_verified"] = True
    (output / "install.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Activating verified transaction", flush=True)
    activation_started = time.monotonic()
    device.activate(manifest)
    report["activation_seconds"] = round(time.monotonic() - activation_started, 3)
    for entry in manifest["files"]:
        if sha(device.read(entry["path"])) != entry["sha256"]:
            raise ValueError("Activated hash mismatch: " + entry["path"])
    if device.read("config.json") != config:
        raise ValueError("Config changed after activation")
    report.update(activated_verified=True, config_unchanged=True,
                  trial_confirmation="automatic after command subscription, diag publish and 30 seconds")
    (output / "install.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    device.reset()
    print("Firmware activated and hash verified; config unchanged; ESP32 reboot requested.")
    print("Verify new MQTT boot, /minute, /agg and /sps30_raw; runtime success is not yet confirmed.")
    return report


def main():
    global PHYSICAL_UID, DEVICE_UID
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--lab", action="store_true", help="ONLY the approved spare S3, physical UID 1cdbd45c00f8")
    a = p.parse_args()
    if a.lab:
        PHYSICAL_UID, DEVICE_UID = "1cdbd45c00f8", "pengy-lab-sps30-00f8"
    manifest = package()
    if not a.apply:
        print(json.dumps({"dry_run":True,"device_uid":DEVICE_UID,"physical_uid":PHYSICAL_UID,
                          "version":VERSION,"files":len(manifest["files"]),
                          "config_included":False,"erase_or_runtime_flash":False,
                          "fresh_backup":True,"transaction_and_boot_rollback":True}))
        return
    if not a.port:
        p.error("--apply requires the actual Kowalski --port")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output = BASE / "usb-installs" / stamp
    device = UsbDevice(a.port)
    try:
        install(device, manifest, output)
    finally:
        device.close()


if __name__ == "__main__":
    main()
