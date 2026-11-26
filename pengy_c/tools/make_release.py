"""Creates an OTA release from the built firmware.

Reads the version and chip from build-<target>/pengy_c.bin (from the header of
the image itself, not from the file name), then creates:

    releases/<chip>/pengy_c-<chip>-<version>.bin
    releases/<chip>/manifest.json

Example:
    python tools/make_release.py build-esp32s3 \
        --base-url https://raw.githubusercontent.com/USER/REPO/BRANCH/pengy_c/releases

The device's config.json contains:
    "ota": {"manifest_url": "<base-url>/{chip}/manifest.json"}

Standard Python library only.
"""
import argparse
import hashlib
import json
import pathlib
import shutil
import struct
import sys

IMAGE_MAGIC = 0xE9
APP_DESC_MAGIC = 0xABCD5432
CHIPS = {0: "esp32", 2: "esp32s2", 5: "esp32c3", 9: "esp32s3"}


def read_image_info(data: bytes):
    """Returns (chip, version) from an ESP-IDF application image."""
    if len(data) < 256 or data[0] != IMAGE_MAGIC:
        raise ValueError("not an ESP-IDF app image")
    chip_id = struct.unpack_from("<H", data, 12)[0]
    chip = CHIPS.get(chip_id)
    if chip is None:
        raise ValueError(f"unknown chip id {chip_id}")
    # esp_app_desc_t is at the start of the first segment: 24 B image header + 8 B segment header
    magic = struct.unpack_from("<I", data, 32)[0]
    if magic != APP_DESC_MAGIC:
        raise ValueError("app descriptor not found")
    version = data[48:80].split(b"\0", 1)[0].decode("ascii")
    return chip, version


def valid_version(v: str) -> bool:
    return (len(v) == 13 and v[4] == "-" and v[7] == "-" and v[10] == "_"
            and (v[:4] + v[5:7] + v[8:10] + v[11:]).isdigit())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("build_dir", help="e.g. build-esp32s3")
    parser.add_argument("--base-url", required=True, help="public URL of the releases folder (without /<chip>)")
    parser.add_argument("--out", default="releases", help="output folder (default: releases)")
    args = parser.parse_args()

    root = pathlib.Path(__file__).resolve().parent.parent
    bin_path = (root / args.build_dir / "pengy_c.bin")
    if not bin_path.is_file():
        print(f"{bin_path} not found; build first", file=sys.stderr)
        return 1
    data = bin_path.read_bytes()
    chip, version = read_image_info(data)
    if not valid_version(version):
        print(f"version '{version}' is not of the form YYYY-MM-DD_NN (PROJECT_VER in CMakeLists.txt)", file=sys.stderr)
        return 1
    if not args.base_url.startswith("https://"):
        print("--base-url must start with https://", file=sys.stderr)
        return 1

    out_dir = root / args.out / chip
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"pengy_c-{chip}-{version}.bin"
    shutil.copyfile(bin_path, out_dir / name)

    manifest = {
        "device_type": "pengy-c",
        "chip": chip,
        "version": version,
        "url": f"{args.base_url.rstrip('/')}/{chip}/{name}",
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    print(f"\nwritten: {out_dir / name}\n         {out_dir / 'manifest.json'}")
    print("Publish both files (git add -f for the .bin), then send the OTA command.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
