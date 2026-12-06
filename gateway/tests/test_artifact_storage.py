import hashlib
import os
from dataclasses import replace
from types import SimpleNamespace

import pytest

from gpu_gateway.artifacts import ArtifactStore, inspect_artifact_storage
from gpu_gateway.artifact_identity import artifact_blob_name
from gpu_gateway.worker_artifact_lifecycle import WorkerArtifactLifecycle
from dedicated_filesystem_test_support import (
    create_artifact_probe_directory,
    fake_dedicated_artifact_filesystem,
)


def test_artifact_storage_probe_fails_closed_on_missing_or_symlink_root(tmp_path, monkeypatch):
    assert inspect_artifact_storage("")["reason"] == "not_configured"
    missing = inspect_artifact_storage(str(tmp_path / "missing"))
    assert missing["available"] is False
    assert missing["reason"] == "not_directory"
    root = tmp_path / "private"
    root.mkdir()
    create_artifact_probe_directory(root)
    fake_dedicated_artifact_filesystem(monkeypatch, root)
    original_write = os.write

    def write_after_unlink(fd, data):
        assert list((root / ".gpu-control-probes").iterdir()) == []
        return original_write(fd, data)

    monkeypatch.setattr("gpu_gateway.artifacts.os.write", write_after_unlink)
    available = inspect_artifact_storage(str(root))
    assert available["configured"] is True
    assert available["available"] is True
    assert type(available["free_bytes"]) is int and available["free_bytes"] > 0
    assert list((root / ".gpu-control-probes").iterdir()) == []
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    assert inspect_artifact_storage(str(alias))["reason"] == "symlink"


def test_artifact_storage_probe_fails_closed_when_write_probe_fails(tmp_path, monkeypatch):
    root = tmp_path / "private"
    root.mkdir()
    create_artifact_probe_directory(root)
    fake_dedicated_artifact_filesystem(monkeypatch, root)
    original_open = os.open

    def reject_probe(path, flags, *args, **kwargs):
        if isinstance(path, str) and path.startswith(".gpu-control-write-probe-"):
            raise OSError("read-only artifact filesystem")
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr("gpu_gateway.artifacts.os.open", reject_probe)
    result = inspect_artifact_storage(str(root))
    assert result["configured"] is True
    assert result["available"] is False
    assert result["reason"] == "write_probe_failed"
    assert list((root / ".gpu-control-probes").iterdir()) == []


def test_artifact_storage_probe_fails_closed_when_statvfs_raises(tmp_path, monkeypatch):
    root = tmp_path / "private"
    root.mkdir()
    create_artifact_probe_directory(root)
    fake_dedicated_artifact_filesystem(monkeypatch, root)

    def unavailable(_path):
        raise OSError("simulated capacity query failure")

    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", unavailable)
    result = inspect_artifact_storage(str(root))
    assert result == {"configured": True, "available": False,
                      "free_bytes": None, "reason": "unavailable"}


def test_artifact_storage_probe_enforces_configured_minimum_free_bytes(tmp_path, monkeypatch):
    root = tmp_path / "private"
    root.mkdir()
    create_artifact_probe_directory(root)
    fake_dedicated_artifact_filesystem(monkeypatch, root)
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", lambda _: SimpleNamespace(
        f_bavail=8, f_frsize=1024 * 1024))
    result = inspect_artifact_storage(str(root), 9 * 1024 * 1024)
    assert result == {"configured": True, "available": False,
                      "free_bytes": 8 * 1024 * 1024,
                      "minimum_free_bytes": 9 * 1024 * 1024,
                      "reason": "below_minimum_free_bytes"}


def test_artifact_storage_probe_requires_separate_filesystem_when_floor_is_configured(tmp_path):
    root = tmp_path / "private"
    root.mkdir()
    result = inspect_artifact_storage(str(root), 1024)
    assert result == {"configured": True, "available": False, "free_bytes": None,
                      "minimum_free_bytes": 1024,
                      "reason": "not_dedicated_filesystem"}


def test_artifact_storage_probe_requires_separate_filesystem_without_capacity_floor(tmp_path):
    root = tmp_path / "private"
    root.mkdir()
    create_artifact_probe_directory(root)
    result = inspect_artifact_storage(str(root), 0)
    assert result == {"configured": True, "available": False, "free_bytes": None,
                      "minimum_free_bytes": 0,
                      "reason": "not_dedicated_filesystem"}


def test_artifact_store_writes_private_content_addressed_blob_and_verifies_chunks(tmp_path):
    store = ArtifactStore(str(tmp_path / "private"))
    data = bytes(range(256)) * 400
    metadata = store.put("owner", "a" * 32, "model-summary.bin", data,
                         media_type="application/octet-stream", expires_at=9999999999)

    chunks = [store.get("owner", "a" * 32, "model-summary.bin", offset=offset, length=24000,
                        expected_sha256=metadata["sha256"], expected_size=metadata["size_bytes"])
              for offset in range(0, len(data), 24000)]
    assert b"".join(chunks) == data
    assert metadata["sha256"] == hashlib.sha256(data).hexdigest()
    stored = list((tmp_path / "private").rglob("*.blob"))
    assert len(stored) == 1
    assert stored[0].stat().st_mode & 0o777 == 0o640
    assert stored[0].parent.stat().st_mode & 0o7777 == 0o2750
    assert (tmp_path / "private").stat().st_mode & 0o7777 == 0o2750
    assert store.put("owner", "a" * 32, "model-summary.bin", data,
                     media_type="application/octet-stream", expires_at=9999999999) == metadata
    with pytest.raises(ValueError, match="different content"):
        store.put("owner", "a" * 32, "model-summary.bin", b"replacement",
                  media_type="application/octet-stream", expires_at=9999999999)


def test_artifact_pruning_removes_expired_and_old_orphans_but_preserves_active_and_recent(tmp_path):
    store = ArtifactStore(str(tmp_path / "artifacts"))
    now = 100_000
    expired = store.put("owner", "a" * 32, "expired.bin", b"expired",
                        media_type="application/octet-stream", expires_at=now - 1)
    active = store.put("owner", "b" * 32, "active.bin", b"active",
                       media_type="application/octet-stream", expires_at=now - 1)
    old_orphan = store.put("owner", "c" * 32, "orphan.bin", b"orphan",
                           media_type="application/octet-stream", expires_at=None)
    recent_orphan = store.put("owner", "d" * 32, "recent.bin", b"recent",
                              media_type="application/octet-stream", expires_at=None)
    paths = {
        run_id: store._directory("owner", run_id, create=False) / artifact_blob_name(artifact_id)
        for run_id, artifact_id in (("a" * 32, "expired.bin"), ("b" * 32, "active.bin"),
                                    ("c" * 32, "orphan.bin"), ("d" * 32, "recent.bin"))
    }
    os.utime(paths["c" * 32], (now - 90_000, now - 90_000))
    rows = [
        {"id": "a" * 32, "owner": "owner", "state": "succeeded", "result": {"artifacts": [expired]}},
        {"id": "b" * 32, "owner": "owner", "state": "running", "result": None},
        {"id": "c" * 32, "owner": "owner", "state": "failed", "result": {"artifacts": []}},
        {"id": "d" * 32, "owner": "owner", "state": "succeeded", "result": {"artifacts": []}},
    ]

    result = store.prune(rows, now=now)
    assert result == {"expired_files": 1, "orphan_files": 1, "bytes_removed": len(b"expired") + len(b"orphan")}
    assert not paths["a" * 32].exists()
    assert paths["b" * 32].exists()
    assert not paths["c" * 32].exists()
    assert paths["d" * 32].exists()


def test_worker_artifact_lifecycle_prunes_only_when_due(system, tmp_path, monkeypatch):
    calls = []

    def prune(_store, rows, *, now):
        calls.append((rows, now))
        return {"expired_files": 0, "orphan_files": 0, "bytes_removed": 0}

    monkeypatch.setattr(ArtifactStore, "prune", prune)
    settings = replace(system.settings, artifact_dir=str(tmp_path / "artifacts"))
    lifecycle = WorkerArtifactLifecycle(system.store, settings, system.clock)

    lifecycle.prune_due(3599)
    assert calls == []
    lifecycle.prune_due(3600)
    assert len(calls) == 1
    lifecycle.prune_due(5000)
    assert len(calls) == 1
    lifecycle.prune_due(7200)
    assert [now for _rows, now in calls] == [3600, 7200]
