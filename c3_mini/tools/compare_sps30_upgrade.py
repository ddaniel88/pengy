"""Compare the backed-up Rico driver with the current one on identical I2C data.

Host only: does not open a serial port, connect to a broker, or change firmware.
"""

import argparse
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import random
import struct
import sys
import types
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_driver(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frame(driver, value, pm10=None, corrupt_pm10_crc=False):
    values = [value, value, value, value if pm10 is None else pm10] + [10.0] * 6
    encoded = bytearray()
    for item in values:
        raw = struct.pack(">f", item)
        for offset in (0, 2):
            word = raw[offset:offset + 2]
            encoded.extend(word)
            encoded.append(driver._crc8(word))
    if corrupt_pm10_crc:
        encoded[20] ^= 1
    return bytes(encoded)


def measure(driver, frames):
    bus = Mock()
    bus.readfrom.side_effect = frames
    output = io.StringIO()
    with patch.object(driver, "time", types.SimpleNamespace(sleep=lambda seconds: None)):
        with contextlib.redirect_stdout(output):
            result = driver.Sps30Sensor(bus).measure_one_minute(len(frames), 2, True)
    return result


def method_ast(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Sps30Sensor")
    return ast.dump(next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path,
                        default=ROOT / "deploy/rico-2026-11-06/backup/device")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    old_path = args.baseline / "sensors/sps30.py"
    new_path = ROOT / "sensors/sps30.py"
    old = load_driver(old_path, "sps30_before_upgrade")
    new = load_driver(new_path, "sps30_after_upgrade")
    assert old._crc8(b"\xbe\xef") == new._crc8(b"\xbe\xef") == 0x92

    cases = []

    def compare(name, frames):
        before, after = measure(old, frames), measure(new, frames)
        cases.append({"case": name, "before": before, "after": after, "equal": before == after})
        return before, after

    for value in (0, 1.5, 3, 5, 50, 100, 500, 1000):
        before, after = compare("steady_" + str(value), [frame(old, value)] * 10)
        assert before == after and abs(after["pm2_5"] - value) < 0.0001
    for name, values in (("one_short_peak", [2] * 9 + [100]),
                         ("five_high_samples", [2] * 5 + [100] * 5)):
        before, after = compare(name, [frame(old, value) for value in values])
        assert before == after

    before, after = compare("pm10_out_of_range_during_high_samples", [frame(old, 2)] * 5 +
                           [frame(old, 100, pm10=1200)] * 5)
    assert before["pm2_5"] == 51 and after is None

    before, after = compare("pm10_crc_bad_during_high_samples", [frame(old, 2)] * 5 +
                           [frame(old, 100, corrupt_pm10_crc=True)] * 5)
    assert before["pm2_5"] == 51 and after["pm2_5"] == 2

    rng = random.Random(20261109)
    for _ in range(200):
        frames = [frame(old, rng.uniform(0, 1000)) for _ in range(10)]
        assert measure(old, frames) == measure(new, frames)

    unchanged = {}
    for name in ("_start_measurement", "_read_raw_frame", "_parse_10_floats"):
        unchanged[name] = method_ast(old_path, name) == method_ast(new_path, name)
        assert unchanged[name]
    source_files = ("sensors/manager.py", "sensors/factory.py", "sensors/base.py",
                    "boards/board_config_esp32s3_n16r8.py")
    for name in source_files:
        unchanged[name] = (args.baseline / name).read_text(encoding="utf-8") == \
                          (ROOT / name).read_text(encoding="utf-8")

    # Select only measurement settings; never copy configuration credentials.
    settings = {}
    for label, path in (("before", args.baseline / "config.json"),
                        ("package", ROOT / "deploy/rico-2026-11-06/package/config.json")):
        config = json.loads(path.read_text(encoding="utf-8"))
        settings[label] = {"sampling": config.get("sampling"),
                           "board": config.get("device", {}).get("board"),
                           "sensors": config.get("device", {}).get("sensors")}

    versions = {}
    for label, path in (("before", args.baseline / "main.py"), ("current", ROOT / "main.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        versions[label] = next(n.value.value for n in tree.body if isinstance(n, ast.Assign)
                               and any(isinstance(t, ast.Name) and t.id == "FIRMWARE_VERSION"
                                       for t in n.targets))
    report = {"versions": versions,
              "baseline_driver_sha256": hashlib.sha256(old_path.read_bytes()).hexdigest(),
              "current_driver_sha256": hashlib.sha256(new_path.read_bytes()).hexdigest(),
              "unchanged": unchanged, "settings": settings, "cases": cases,
              "random_valid_cycles_equal": 200,
              "limits": "Simulated I2C frames do not establish physical sensor accuracy or fault frequency."}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
