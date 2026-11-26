"""Publish the reviewed Rico release without checking out/staging user changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request
import re

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "rico-sps30-2026-11-12_06"
BRANCH = "C3mini-SEN55"
BASE = ROOT / "deploy" / RELEASE
PACKAGE = BASE / "package"
RECORD = BASE / "publication.json"
PREFIX = "ota/releases/" + RELEASE
EXPECTED_MANIFEST = "1d145267c8a579cc3669832a4dbac5806c7b9a8543e3cb3920cad3dbeea37377"
LATEST_URL = "https://raw.githubusercontent.com/ddaniel88/pengy/refs/heads/" + BRANCH + "/ota/latest/manifest.json"


def git(*args, data=None, env=None):
    result = subprocess.run(["git", *args], cwd=ROOT, input=data,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package():
    data = (PACKAGE / "manifest.json").read_bytes()
    if sha(data) != EXPECTED_MANIFEST:
        raise ValueError("Reviewed manifest differs")
    manifest = json.loads(data)
    if (manifest.get("firmware_version") != RELEASE[len("rico-sps30-"):]
            or len(manifest["files"]) not in (12, 14)
            or manifest["total_size"] != sum(e["size"] for e in manifest["files"])
            or any(not e["path"].endswith(".py") for e in manifest["files"])):
        raise ValueError("Unexpected release contents")
    for entry in manifest["files"]:
        content = (PACKAGE / (entry["path"] + ".ota")).read_bytes()
        if len(content) != entry["size"] or sha(content) != entry["sha256"]:
            raise ValueError("Reviewed artifact differs: " + entry["path"])
    return manifest


def record(value):
    RECORD.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def commit_files(parent, files, message, index_name):
    index = BASE / index_name
    if index.exists():
        raise ValueError("Temporary Git index already exists")
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    try:
        git("read-tree", parent, env=env)
        for path, data in files.items():
            blob = git("hash-object", "-w", "--stdin", data=data).decode().strip()
            git("update-index", "--add", "--cacheinfo", "100644," + blob + "," + path, env=env)
        tree = git("write-tree", env=env).decode().strip()
        return git("commit-tree", tree, "-p", parent, data=(message + "\n").encode()).decode().strip()
    finally:
        if index.exists():
            index.unlink()


def fetch_bytes(url):
    with urllib.request.urlopen(url, timeout=20) as response:
        return response.read()


def assets():
    manifest = package()
    if git("remote", "get-url", "origin").decode().strip() != "https://github.com/ddaniel88/pengy.git":
        raise ValueError("Unexpected repository")
    if git("ls-remote", "origin", "refs/tags/" + RELEASE).strip():
        raise ValueError("Release tag already exists; verify it instead of replacing it")
    git("fetch", "origin", BRANCH)
    parent = git("rev-parse", "FETCH_HEAD").decode().strip()
    previous = git("show", parent + ":ota/latest/manifest.json")
    (BASE / "previous-latest-manifest.json").write_bytes(previous)
    files = {PREFIX + "/" + e["path"] + ".ota":
             (PACKAGE / (e["path"] + ".ota")).read_bytes() for e in manifest["files"]}
    files[PREFIX + "/manifest.json"] = (PACKAGE / "manifest.json").read_bytes()
    files[PREFIX + "/review.json"] = (PACKAGE / "review.json").read_bytes()
    commit = commit_files(parent, files, "Publish reviewed Rico SPS30 OTA assets " + RELEASE,
                          "publication-assets.index")
    value = {"release": RELEASE, "parent": parent, "assets_commit": commit,
             "manifest_sha256": EXPECTED_MANIFEST, "assets_verified": False}
    record(value)
    git("tag", RELEASE, commit)
    git("push", "origin", "refs/tags/" + RELEASE + ":refs/tags/" + RELEASE)
    print("Published immutable release assets", commit, flush=True)


def verify():
    manifest = package()
    value = json.loads(RECORD.read_text(encoding="utf-8"))
    tag_manifest = "https://raw.githubusercontent.com/ddaniel88/pengy/refs/tags/" + RELEASE + "/" + PREFIX + "/manifest.json"
    if sha(fetch_bytes(tag_manifest)) != EXPECTED_MANIFEST:
        raise ValueError("Published manifest differs")
    started = time.monotonic()
    for index, entry in enumerate(manifest["files"], 1):
        data = fetch_bytes(entry["url"])
        if len(data) != entry["size"] or sha(data) != entry["sha256"]:
            raise ValueError("Published artifact differs: " + entry["path"])
        print("Verified public artifact", index, "/", len(manifest["files"]), entry["path"], flush=True)
    value.update(assets_verified=True, verification_unix=time.time(),
                 verification_seconds=round(time.monotonic() - started, 2))
    record(value)
    print("All", len(manifest["files"]), "public file URLs verified", flush=True)


def activate_manifest():
    package()
    value = json.loads(RECORD.read_text(encoding="utf-8"))
    if not value.get("assets_verified"):
        raise ValueError("Verify public assets first")
    current = git("ls-remote", "origin", "refs/heads/" + BRANCH).decode().split()[0]
    if current != value["parent"]:
        raise ValueError("Remote branch changed; rebuild the manifest commit on its new head")
    commit = commit_files(value["assets_commit"],
                          {"ota/latest/manifest.json": (PACKAGE / "manifest.json").read_bytes()},
                          "Point OTA manifest to reviewed Rico diagnostic release " + RELEASE,
                          "publication-manifest.index")
    git("push", "origin", commit + ":refs/heads/" + BRANCH)
    value["manifest_commit"] = commit
    record(value)
    if sha(fetch_bytes(LATEST_URL)) != EXPECTED_MANIFEST:
        raise ValueError("Public latest manifest is not current yet; do not send OTA")
    value.update(latest_verified=True, latest_url=LATEST_URL, latest_verified_unix=time.time())
    record(value)
    print("Public configured manifest verified", commit, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("assets", "verify", "manifest"))
    parser.add_argument("--release", default=RELEASE)
    parser.add_argument("--manifest-sha", default=EXPECTED_MANIFEST)
    args = parser.parse_args()
    if not re.fullmatch(r"rico-sps30-\d{4}-\d{2}-\d{2}_\d{2}", args.release):
        parser.error("Invalid release name")
    if not re.fullmatch(r"[0-9a-f]{64}", args.manifest_sha):
        parser.error("Invalid manifest SHA256")
    RELEASE = args.release
    EXPECTED_MANIFEST = args.manifest_sha
    BASE = ROOT / "deploy" / RELEASE
    PACKAGE = BASE / "package"
    RECORD = BASE / "publication.json"
    PREFIX = "ota/releases/" + RELEASE
    {"assets": assets, "verify": verify, "manifest": activate_manifest}[args.stage]()
