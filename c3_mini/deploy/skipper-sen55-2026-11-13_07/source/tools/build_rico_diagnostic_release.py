"""Build explicit, config-free OTA releases from final bytes (no deployment)."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FILES = ["ota/ota_state.py", "ota/ota_manager.py", "sensors/sps30_diag.py",
         "sensors/sps30_probe.py", "sensors/sps30_service.py", "sensors/sps30.py",
         "sensors/factory.py", "sensors/manager.py", "maintenance_handler.py",
         "umqtt/simple.py", "net/mqtt_client.py", "main.py"]
FILES.append("sensors/sps30_capture.py")


def build(output, version, base_url, bootstrap=False):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{2}", version):
        raise ValueError("Use YYYY-MM-DD_NN")
    if not base_url.startswith(("http://", "https://")):
        raise ValueError("An explicit HTTP(S) artifact base URL is required")
    output = Path(output).resolve()
    # Each output is immutable. A changed source requires a new output directory.
    output.mkdir(parents=True, exist_ok=False)
    paths = (["ota_recovery.py", "boot.py"] if bootstrap else []) + FILES
    entries = []
    for path in paths:
        data = (ROOT / path).read_bytes()
        if path == "main.py":
            source = data.decode("utf-8")
            source, count = re.subn(r'FIRMWARE_VERSION = "[^"]+"',
                                    'FIRMWARE_VERSION = "' + version + '"', source)
            if count != 1:
                raise ValueError("Missing unique FIRMWARE_VERSION")
            data = source.encode("utf-8")
        ast.parse(data, filename=path)
        target = output / (path + ".ota")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        entries.append({"path": path, "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "url": base_url.rstrip("/") + "/" + path + ".ota"})
    manifest = {"firmware_version": version, "device_type": "pengy-wifi",
                "total_size": sum(entry["size"] for entry in entries), "files": entries}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    summary = {"version": version, "files": len(entries), "bytes": manifest["total_size"],
               "bootstrap": bootstrap, "config_included": False,
               "manifest_sha256": hashlib.sha256((output / "manifest.json").read_bytes()).hexdigest()}
    (output / "review.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--bootstrap", action="store_true",
                        help="ONLY for old Rico updater; includes boot/recovery installation")
    args = parser.parse_args()
    build(args.output, args.version, args.base_url, args.bootstrap)
