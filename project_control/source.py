"""Validate and stage only registered immutable GitHub source files."""

import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

from project_control.errors import require
from project_control.github_api import api


def fetch_sources(request, policy, dest, get=api):
    entry = policy["workloads"][request["workload"]]
    repo, sha = request["repository"], request["sha"]
    metadata = get(f"/repos/{repo}")
    require(metadata.get("id") == entry["repository_id"] and metadata.get("owner", {}).get("id") == policy["owner_id"], "source_repository_changed")
    require(metadata.get("private") is False, "private_sources_not_published")
    require(get(f"/repos/{repo}/commits/{sha}").get("sha") == sha, "source_commit_mismatch")
    require(entry.get("profile") in {"orbitune-vocab-v1", "python-script-v1"}, "unregistered_profile")
    require(".execution.json" not in entry["files"], "reserved_source_path")
    if entry["profile"] == "python-script-v1":
        require(entry.get("entrypoint") in entry["files"], "entrypoint_must_be_registered")
        require(isinstance(entry.get("args", []), list) and all(isinstance(a, str) and "\0" not in a for a in entry.get("args", [])), "invalid_registered_args")
    blobs = {}
    for name in entry["files"]:
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_./-]+", name) and not name.startswith("/") and ".." not in PurePosixPath(name).parts, "invalid_registered_path")
        info = get(f"/repos/{repo}/contents/{name}?ref={sha}")
        require(info.get("type") == "file" and info.get("encoding") == "base64" and "target" not in info, "regular_file_required")
        raw = base64.b64decode("".join(info["content"].split()), validate=True)
        require(len(raw) <= 131072, "source_file_too_large")
        # GitHub's Contents API exposes Git blob object IDs using SHA-1. This
        # reproduces Git's object ID for source-integrity matching; it is not a
        # signature, credential derivation, or security token.
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw,
                            usedforsecurity=False).hexdigest()
        require(blob == info.get("sha"), "source_blob_mismatch")
        target = Path(dest) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        require(not target.exists() and not target.is_symlink(), "source_must_be_fresh")
        target.write_bytes(raw)
        target.chmod(0o644)
        blobs[name] = blob
    (Path(dest) / ".execution.json").write_text(json.dumps(entry, allow_nan=False))
    return blobs
