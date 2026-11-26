"""Commit only the isolated OTA source snapshot to a local branch; no checkout/push."""
import argparse
import json
from pathlib import Path
import publish_rico_ota as gittools

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "deploy/ota-stability-2026-11-13"
SOURCE = BASE / "source"
BRANCH = "refs/heads/codex/ota-stability"
gittools.BASE = BASE


def source_files():
    result = {}
    for path in SOURCE.rglob("*"):
        rel = path.relative_to(SOURCE)
        if not path.is_file() or any(part in ("deploy", "__pycache__") for part in rel.parts):
            continue
        if path.suffix not in (".py", ".md", ".json"):
            continue
        result["c3_mini/" + rel.as_posix()] = path.read_bytes()
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("baseline", "changes"))
    p.add_argument("--message")
    a = p.parse_args()
    files = source_files()
    if a.stage == "baseline":
        if gittools.git("branch", "--list", "codex/ota-stability").strip():
            raise ValueError("Branch already exists")
        parent = gittools.git("rev-parse", "HEAD").decode().strip()
        message = "Snapshot verified Pengy diagnostic firmware for isolated OTA work"
    else:
        parent = gittools.git("rev-parse", BRANCH).decode().strip()
        message = a.message or "Add OTA command receipts and pinned per-device manifest selection"
    commit = gittools.commit_files(parent, files, message, "ota-branch.index")
    gittools.git("update-ref", BRANCH, commit, parent if a.stage == "changes" else "0" * 40)
    record = BASE / (a.stage + "-commit.json")
    record.write_text(json.dumps({"branch":BRANCH,"parent":parent,"commit":commit,
                                  "source":str(SOURCE),"files":len(files)},indent=2)+"\n")
    print(record.read_text())


if __name__ == "__main__":
    main()
