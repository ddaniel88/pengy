"""Publish the exact reviewed Kowalski release without changing the worktree/index."""
import argparse
import json
import time
import publish_rico_ota as common

common.RELEASE = "kowalski-sps30-2026-11-13_01"
common.BASE = common.ROOT / "deploy" / common.RELEASE
common.PACKAGE = common.BASE / "package"
common.RECORD = common.BASE / "publication.json"
common.PREFIX = "ota/releases/" + common.RELEASE
common.EXPECTED_MANIFEST = "a92120a91fb63c65de44a7edf8547c71c8237a8a7c21b645fe0029da72e72246"
RELEASE_URL = "https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/" + common.RELEASE + "/" + common.PREFIX + "/manifest.json"


def package():
    raw = (common.PACKAGE / "manifest.json").read_bytes()
    if common.sha(raw) != common.EXPECTED_MANIFEST:
        raise ValueError("Reviewed manifest differs")
    m = json.loads(raw)
    if m["firmware_version"] != "2026-11-13_01" or len(m["files"]) != 15:
        raise ValueError("Unexpected release")
    assert m["total_size"] == sum(e["size"] for e in m["files"]) == 133872
    for entry in m["files"]:
        path = entry["path"]
        if not path.endswith(".py") or ".." in path or path.startswith("/"):
            raise ValueError("Unexpected release path")
        raw = (common.PACKAGE / (path + ".ota")).read_bytes()
        if len(raw) != entry["size"] or common.sha(raw) != entry["sha256"]:
            raise ValueError("Artifact differs: " + path)
    return m


common.package = package


def assets():
    m = package()
    if common.git("remote", "get-url", "origin").decode().strip() != "https://github.com/ddaniel88/pengy.git":
        raise ValueError("Wrong repository")
    if common.git("ls-remote", "origin", "refs/heads/" + common.RELEASE).strip():
        raise ValueError("Release branch exists; verify rather than replace")
    common.git("fetch", "origin", common.BRANCH)
    parent = common.git("rev-parse", "FETCH_HEAD").decode().strip()
    previous = common.git("show", parent + ":ota/latest/manifest.json")
    (common.BASE / "previous-latest-manifest.json").write_bytes(previous)
    files = {common.PREFIX + "/" + e["path"] + ".ota":
             (common.PACKAGE / (e["path"] + ".ota")).read_bytes() for e in m["files"]}
    for name in ("manifest.json", "review.json"):
        files[common.PREFIX + "/" + name] = (common.PACKAGE / name).read_bytes()
    commit = common.commit_files(parent, files, "Publish reviewed Kowalski SPS30 capture OTA assets",
                                 "publication-assets.index")
    common.record({"release":common.RELEASE,"parent":parent,"assets_commit":commit,
                   "manifest_sha256":common.EXPECTED_MANIFEST,"assets_verified":False})
    common.git("push", "origin", commit + ":refs/heads/" + common.RELEASE)
    print("Published exact release assets", commit, flush=True)


def verify_assets():
    m = package()
    record = json.loads(common.RECORD.read_text())
    if common.sha(common.fetch_bytes(RELEASE_URL)) != common.EXPECTED_MANIFEST:
        raise ValueError("Public release manifest differs")
    for e in m["files"]:
        data = common.fetch_bytes(e["url"])
        if len(data) != e["size"] or common.sha(data) != e["sha256"]:
            raise ValueError("Public artifact differs: " + e["path"])
        print("Verified public", e["path"], flush=True)
    record.update(assets_verified=True, verification_unix=time.time())
    common.record(record)


def verify_latest():
    record = json.loads(common.RECORD.read_text())
    if common.sha(common.fetch_bytes(common.LATEST_URL)) != common.EXPECTED_MANIFEST:
        raise ValueError("Public configured latest has not updated; do not send OTA")
    record.update(latest_verified=True, latest_verified_unix=time.time())
    common.record(record)
    print("Configured public latest verified", flush=True)


def restore_latest():
    record = json.loads(common.RECORD.read_text())
    common.git("fetch", "origin", common.BRANCH)
    parent = common.git("rev-parse", "FETCH_HEAD").decode().strip()
    current = common.git("show", parent + ":ota/latest/manifest.json")
    previous = (common.BASE / "previous-latest-manifest.json").read_bytes()
    if current == previous:
        print("Shared latest already restored")
        return
    if common.sha(current) != common.EXPECTED_MANIFEST:
        raise ValueError("Latest changed independently; refusing to overwrite")
    commit = common.commit_files(parent, {"ota/latest/manifest.json":previous},
                                 "Restore shared OTA manifest after Kowalski delivery",
                                 "publication-restore.index")
    common.git("push", "origin", commit + ":refs/heads/" + common.BRANCH)
    record.update(restored_latest_commit=commit, restored_latest_unix=time.time(),
                  restored_manifest_sha256=common.sha(previous))
    common.record(record)
    print("Restored shared latest; reviewed Kowalski release remains available", commit)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("assets","verify","manifest","verify-latest","restore"))
    a = p.parse_args()
    {"assets":assets,"verify":verify_assets,"manifest":common.activate_manifest,
     "verify-latest":verify_latest,"restore":restore_latest}[a.stage]()
