from __future__ import annotations

import ast
import hashlib
import io
from pathlib import Path
import sys
import tarfile

import pytest
from gpu_control.hex import LOWERCASE_HEX_32_PATTERN

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))
import backup_generation


def test_backup_generation_uses_the_shared_run_id_syntax_owner():
    assert backup_generation._RUN_ID.pattern == LOWERCASE_HEX_32_PATTERN
    source = Path(backup_generation.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    duplicate_patterns = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and "[0-9a-f]{32}" in node.value
    ]
    assert duplicate_patterns == []


@pytest.mark.parametrize("run_id", ["A" * 32, "a" * 31, "a" * 33, "g" * 32])
def test_backup_generation_rejects_invalid_run_id_syntax(tmp_path, run_id):
    records = [{"owner": "owner", "run_id": run_id, "artifacts": []}]
    with pytest.raises(ValueError, match="database artifact manifest identity is invalid"):
        backup_generation._verify_live_artifact_files(tmp_path, records, now=100)


def test_backup_verifies_live_artifact_files_against_database_manifest(tmp_path):
    owner, run_id, artifact_id, content = "owner", "a" * 32, "result.bin", b"verified result"
    scope = hashlib.sha256((owner + "\0" + run_id).encode()).hexdigest()
    filename = hashlib.sha256(artifact_id.encode()).hexdigest() + ".blob"
    root = tmp_path / "artifacts"
    directory = root / scope
    directory.mkdir(parents=True)
    (directory / filename).write_bytes(content)
    records = [{"owner": owner, "run_id": run_id, "artifacts": [{
        "artifact_id": artifact_id,
        "sha256": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content), "expires_at": 200,
    }]}]

    assert backup_generation._verify_live_artifact_files(root, records, now=100) == 1
    assert backup_generation._verify_live_artifact_files(root, records, now=200) == 0
    (directory / filename).write_bytes(b"corrupted result")
    with pytest.raises(ValueError, match="size does not match"):
        backup_generation._verify_live_artifact_files(root, records, now=100)


def test_backup_verifies_archived_artifact_bytes_against_database_manifest(tmp_path):
    owner, run_id, artifact_id, content = "owner", "c" * 32, "metrics.json", b"{\"ok\":true}"
    scope = hashlib.sha256((owner + "\0" + run_id).encode()).hexdigest()
    filename = hashlib.sha256(artifact_id.encode()).hexdigest() + ".blob"
    archive_path = tmp_path / "artifacts.tar"
    with tarfile.open(archive_path, "w") as archive:
        info = tarfile.TarInfo(f"./{scope}/{filename}")
        info.size = len(content)
        archive.addfile(info, io.BytesIO(content))
    records = [{"owner": owner, "run_id": run_id, "artifacts": [{
        "artifact_id": artifact_id,
        "sha256": hashlib.sha256(content).hexdigest(),
        "size_bytes": len(content), "expires_at": None,
    }]}]

    assert backup_generation._verify_artifact_archive_manifests(archive_path, records, now=100) == 1
    records[0]["artifacts"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digest does not match"):
        backup_generation._verify_artifact_archive_manifests(archive_path, records, now=100)
    records[0]["artifacts"][0]["sha256"] = hashlib.sha256(content).hexdigest()
    records[0]["artifacts"][0]["expires_at"] = 100
    assert backup_generation._verify_artifact_archive_manifests(archive_path, records, now=100) == 0


@pytest.mark.parametrize("member_name", ["../outside", "/absolute/path", "scope/nested/escape"])
def test_artifact_archive_rejects_unsafe_member_paths(tmp_path, member_name):
    archive = tmp_path / "unsafe.tar"
    with tarfile.open(archive, "w") as target:
        entry = tarfile.TarInfo(member_name)
        entry.size = 1
        target.addfile(entry, io.BytesIO(b"x"))

    with pytest.raises(ValueError, match="unsafe artifact archive member"):
        backup_generation._validate_artifact_archive(archive)


@pytest.mark.parametrize("member_type", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE])
def test_artifact_archive_rejects_non_regular_members(tmp_path, member_type):
    archive = tmp_path / "unsafe.tar"
    with tarfile.open(archive, "w") as target:
        entry = tarfile.TarInfo("./" + "a" * 64 + "/" + "b" * 64 + ".blob")
        entry.type = member_type
        entry.linkname = "../../outside"
        target.addfile(entry)

    with pytest.raises(ValueError, match="unsafe artifact archive member"):
        backup_generation._validate_artifact_archive(archive)
