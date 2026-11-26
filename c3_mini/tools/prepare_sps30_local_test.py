"""Create an isolated S3 lab install; never edits source/production config."""
import argparse
import json
from pathlib import Path
import secrets
import shutil

ROOT = Path(__file__).resolve().parents[1]


def prepare(output, config_path, wifi_path, manifest_url, firmware_root=ROOT, main_override=None):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    for name in ("boards", "net", "ota", "sensors", "umqtt", "uploader"):
        for source in (firmware_root / name).glob("*.py"):
            target = output / name / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    for source in firmware_root.glob("*.py"):
        shutil.copyfile(source, output / source.name)
    for name in ("admin_setup.html", "wifi_login.html"):
        shutil.copyfile(firmware_root / name, output / name)
    if main_override:
        shutil.copyfile(main_override, output / "main.py")
    with open(config_path, encoding="utf-8-sig") as stream:
        config = json.load(stream)
    if wifi_path:
        with open(wifi_path, encoding="utf-8-sig") as stream:
            wifi = json.load(stream)
        config["wifi"] = {key: wifi[key] for key in ("ssid", "password")}
    config["device"].update(uid="pengy-lab-sps30-00f8", name="SPS30 OTA lab",
                            board="esp32s3_n16r8", sensors=["sps30"])
    # Keep the broker-authorized base path; the separate UID isolates lab topics.
    config["mqtt_primary"]["retain"] = False
    config["mqtt_primary"]["allow_ota_commands"] = True
    config["mqtt_secondary"]["enabled"] = False
    for entry in config.get("external", {}).values():
        if isinstance(entry, dict):
            entry["enabled"] = False
    config["security"]["ota_token"] = secrets.token_hex(24)
    config["ota"] = {"manifest_url": manifest_url}
    config["recovery"]["periodic_diag_s"] = 30
    config["sampling"]["samples_per_min"] = 10
    (output / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print("Prepared isolated S3 lab config and firmware; credentials omitted from output")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    p.add_argument("--config", default=str(ROOT / "config.json"))
    p.add_argument("--wifi-config")
    p.add_argument("--manifest-url", required=True)
    p.add_argument("--firmware-root", type=Path, default=ROOT)
    p.add_argument("--main-override", type=Path)
    a = p.parse_args()
    prepare(a.output, a.config, a.wifi_config, a.manifest_url, a.firmware_root, a.main_override)
