"""Independent SPS30 evidence decoder. No firmware imports or struct.unpack.

Datasheet v2.0, sections 4.3, 6.2, 6.3.1-4:
https://sensirion.com/file/datasheet_sps30
"""
import argparse
import json
import math
from pathlib import Path


def crc_word(word):
    # Polynomial long division, separate from the device's bitwise CRC loop.
    remainder = ((int.from_bytes(word, "big") ^ 0xFF00) << 8)
    for degree in range(23, 7, -1):
        if remainder & (1 << degree):
            remainder ^= 0x131 << (degree - 8)
    return remainder


def ieee754(raw):
    bits = int.from_bytes(raw, "big")
    sign = -1 if bits >> 31 else 1
    exponent = (bits >> 23) & 255
    fraction = bits & 0x7FFFFF
    if exponent == 255:
        return "nan" if fraction else ("-inf" if sign < 0 else "inf")
    return sign * math.ldexp(fraction if not exponent else fraction + (1 << 23),
                            -149 if not exponent else exponent - 150)


def decode(raw):
    crc = [crc_word(raw[i:i+2]) == raw[i+2] for i in range(0, len(raw)-2, 3)]
    if len(raw) != 60:
        return {"length": len(raw), "crc_words": crc, "decoded": None}
    # Remove every third byte globally, then split the 40-byte payload into fields.
    payload = bytes(byte for i, byte in enumerate(raw) if i % 3 != 2)
    values = [ieee754(payload[i:i+4]) if all(crc[i//2:i//2+2]) else None
              for i in range(0, 40, 4)]
    return {"length": 60, "crc_words": crc, "decoded": values}


def equal(a, b):
    if isinstance(a, (float, int)) and isinstance(b, (float, int)):
        # MicroPython JSON prints fewer significant digits than CPython.
        return math.isclose(a, b, rel_tol=2e-7, abs_tol=1e-35)
    return a == b


def check_report(report):
    errors = []
    cycle = report["cycle"]
    examples = []
    if report.get("format") != "float32_be_0x03":
        errors.append("unexpected format")
    for row in cycle["examples"]:
        if row["raw_hex"] is None:
            examples.append({"read": row["read"], "evidence": "no response bytes"})
            continue
        decoded = decode(bytes.fromhex(row["raw_hex"]))
        if decoded["length"] != row["length"] or decoded["crc_words"] != row["crc_words"]:
            errors.append("length/CRC mismatch read " + str(row["read"]))
        crc_ok = decoded["length"] == 60 and all(decoded["crc_words"])
        if crc_ok != row["crc_ok"]:
            errors.append("overall CRC mismatch read " + str(row["read"]))
        device = row["decoded"]
        if (decoded["decoded"] is None) != (device is None) or device is not None and (
                len(device) != 10 or not all(equal(a, b) for a, b in zip(decoded["decoded"], device))):
            errors.append("decode mismatch read " + str(row["read"]))
        if decoded["decoded"] is not None:
            mass = decoded["decoded"][:4]
            bad = any(v is not None and (not isinstance(v, (int, float)) or not 0 <= v <= 1000) for v in mass)
            expected_accept = not bad and all(v is not None for v in mass)
            reason = "pm_invalid_or_range" if bad else ("accepted" if expected_accept else "pm_crc")
            if expected_accept != row["accepted"] or reason != row["reason"]:
                errors.append("PM decision mismatch read " + str(row["read"]))
        ready = row.get("ready") or {}
        if ready.get("raw_hex") is not None:
            raw = bytes.fromhex(ready["raw_hex"])
            ok = len(raw) == 3 and crc_word(raw[:2]) == raw[2]
            if ok != ready["crc_ok"]:
                errors.append("ready CRC mismatch")
            if ok and raw[:2] in (b"\x00\x00", b"\x00\x01") and bool(raw[1]) != ready["value"]:
                errors.append("ready value mismatch")
        examples.append({"read": row["read"], "crc_ok": len(decoded["crc_words"]) == 20 and all(decoded["crc_words"]),
                         "decoded": decoded["decoded"], "reason": row["reason"]})
    trace = cycle["trace"]
    expected = None
    if not cycle["trace_truncated"]:
        accepted = [row["pm"] for row in trace if row["accepted"]]
        if accepted and not cycle["range_rejected"]:
            expected = {}
            for i, key in enumerate(("pm1", "pm2_5", "pm4", "pm10")):
                values = sorted(row[i] for row in accepted)
                if cycle["trim"] and len(values) > 2:
                    values = values[1:-1]
                expected[key] = sum(values) / len(values)
        actual = cycle["result"]
        if (expected is None) != (actual is None) or expected is not None and any(
                not equal(expected[k], actual.get(k)) for k in expected):
            errors.append("cycle arithmetic mismatch")
        if "minute_pm" in cycle:
            if not expected and cycle["minute_pm"] or expected and any(
                    not equal(v, cycle["minute_pm"].get(k)) for k, v in expected.items()):
                errors.append("minute PM mismatch")
    return {"device": report.get("device"), "cycle": cycle["cycle"], "errors": errors,
            "examples": examples, "recomputed_pm": expected,
            "trace_complete": not cycle["trace_truncated"], "synthetic": report.get("synthetic", False)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    results = []
    for line in args.log.read_text(encoding="utf-8-sig").splitlines():
        event = json.loads(line)
        report = event.get("payload", event)
        if report.get("schema") == 1 and "cycle" in report and not event.get("retained"):
            results.append(check_report(report))
    result = {"reports": len(results), "errors": sum(len(row["errors"]) for row in results), "results": results}
    encoded = json.dumps(result, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    if not results or result["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
