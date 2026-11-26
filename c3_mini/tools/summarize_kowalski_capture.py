"""Read-only deployment/capture summary from the explicitly collected MQTT log."""
import json
from pathlib import Path
from decode_sps30_capture import check_report

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "deploy/kowalski-sps30-2026-11-13_01"


def main():
    path = BASE / "kowalski-live.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = []
    for index, line in enumerate(lines):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if index == len(lines)-1:
                continue
            raise
        if not event.get("retained"):
            rows.append(event)
    boots = [r for r in rows if r["payload"].get("kind") == "boot" and r["payload"].get("fw") == "2026-11-13_01"]
    post = [r for r in rows if boots and r["received_unix"] >= boots[0]["received_unix"]]
    minutes = [r for r in post if r["topic"].endswith("/minute")]
    aggs = [r for r in post if r["topic"].endswith("/agg")]
    raw = [r for r in post if r["topic"].endswith("/sps30_raw")]
    checked = [check_report(r["payload"]) for r in raw]
    evidence = []
    for row, result in zip(raw, checked):
        for example, pc in zip(row["payload"]["cycle"]["examples"], result["examples"]):
            if pc.get("crc_ok") and pc.get("decoded") is not None:
                mass = pc["decoded"][:4]
                if any(isinstance(v, (float, int)) and v > 1000 for v in mass):
                    evidence.append({"cycle":result["cycle"],"read":pc["read"],
                                     "received_unix":row["received_unix"],"sensor_unix":example["sensor_unix"],
                                     "mass":mass,"number":pc["decoded"][4:9],"typical_size":pc["decoded"][9],
                                     "ready":example["ready"],"raw_hex":example["raw_hex"],"crc_ok":True,
                                     "device_reason":example["reason"],"comparison_errors":result["errors"]})
    summary = {"new_version_boots":len(boots), "first_boot":boots[0] if boots else None,
               "minutes_after_boot":len(minutes),"aggs_after_boot":len(aggs),"raw_reports":len(raw),
               "independent_comparison_errors":sum(len(r["errors"]) for r in checked),
               "crc_valid_overrange_examples":len(evidence),
               "minute_pm_present":sum(any(k in r["payload"]["data"] for k in ("pm1","pm2_5","pm4","pm10")) for r in minutes),
               "latest_minute":minutes[-1] if minutes else None,"latest_agg":aggs[-1] if aggs else None,
               "latest_totals":raw[-1]["payload"]["totals"] if raw else None,
               "latest_received_unix":rows[-1]["received_unix"] if rows else None}
    (BASE/"deployment-summary.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    (BASE/"kowalski-independent-decoded.json").write_text(json.dumps({"reports":len(checked),"results":checked},indent=2)+"\n",encoding="utf-8")
    (BASE/"overrange-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    compact = {k:v for k,v in summary.items() if k not in ("latest_minute","latest_agg","first_boot")}
    if boots:
        compact["boot_received_unix"] = boots[0]["received_unix"]
        compact["boot_reset_cause"] = boots[0]["payload"].get("reset_cause")
    if evidence:
        compact["first_high_mass"] = evidence[0]["mass"]
        compact["first_high_ready"] = evidence[0]["ready"]["value"]
    print(json.dumps(compact))


if __name__ == "__main__":
    main()
