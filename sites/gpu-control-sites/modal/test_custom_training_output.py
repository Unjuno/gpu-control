"""Small offline filesystem checks for the fixed Modal output publisher."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import pytest

import custom_sandbox_entrypoint as supervisor
from custom_training_output import MAX_BYTES, protect_volume, publish_snapshot, scratch_over_limit


def record(data):
    return {"sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}


@pytest.fixture
def dirs(tmp_path):
    root, scratch = tmp_path / "published", tmp_path / "disposable"
    root.mkdir(mode=0o711)
    (root / ".gpu-control-run").touch()
    scratch.mkdir()
    return root, scratch


def test_publishes_only_verified_files_and_never_overwrites(dirs):
    root, scratch = dirs
    (scratch / "checkpoint.pt").write_bytes(b"weights")
    (scratch / "metrics.json").write_bytes(b"{}")
    (scratch / "unrequested").write_bytes(b"ignore")
    (scratch / "artifacts").mkdir()
    (scratch / "artifacts" / "summary").write_bytes(b"data")
    result = {"checkpoint": record(b"weights"), "metrics": record(b"{}"),
              "artifacts": [{"path": "artifacts/summary", **record(b"data")}]}
    assert not scratch_over_limit(scratch)
    publish_snapshot(scratch, root, result)
    assert (root / "checkpoint/checkpoint.pt").read_bytes() == b"weights"
    assert (root / "checkpoint/metrics.json").read_bytes() == b"{}"
    assert (root / "checkpoint/artifacts/summary").read_bytes() == b"data"
    assert not (root / "checkpoint/unrequested").exists()
    with pytest.raises(ValueError, match="output_exists"):
        publish_snapshot(scratch, root, result)


@pytest.mark.parametrize("kind", ["bytes", "files", "dirs", "file_link", "dir_link", "hard_link", "fifo"])
def test_sparse_overflow_and_inode_limits_never_reach_the_mount(dirs, kind):
    root, scratch = dirs
    file = scratch / "checkpoint.pt"
    if kind == "bytes":
        with file.open("wb") as out:
            out.truncate(MAX_BYTES)
        (scratch / "metrics.json").write_bytes(b"x")
    elif kind == "files":
        for i in range(17):
            (scratch / str(i)).touch()
    elif kind == "dirs":
        for i in range(65):
            (scratch / str(i)).mkdir()
    elif kind == "hard_link":
        file.touch()
        os.link(file, scratch / "copy")
    elif kind == "fifo":
        os.mkfifo(file)
    else:
        file.symlink_to(root if kind == "dir_link" else root / ".gpu-control-run")
    assert scratch_over_limit(scratch)
    assert [p.name for p in root.iterdir()] == [".gpu-control-run"]


@pytest.mark.parametrize("kind", ["digest", "symlink", "parent", "length", "total", "traversal"])
def test_copy_enforces_bounds_again_even_after_a_clean_scan(dirs, kind):
    root, scratch = dirs
    (scratch / "checkpoint.pt").write_bytes(b"ok")
    (scratch / "artifacts").mkdir()
    (scratch / "artifacts/value").write_bytes(b"data")
    entry = {"path": "artifacts/value", **record(b"data")}
    result = {"checkpoint": record(b"ok"), "artifacts": [entry]}
    assert not scratch_over_limit(scratch)
    if kind == "digest":
        (scratch / "artifacts/value").write_bytes(b"oops")
    elif kind == "length":
        entry["size_bytes"] += 1
    elif kind == "total":
        result["checkpoint"]["size_bytes"] = MAX_BYTES
    elif kind == "traversal":
        entry["path"] = "artifacts/../../outside"
    elif kind == "symlink":
        (scratch / "artifacts/value").unlink()
        (scratch / "artifacts/value").symlink_to(scratch / "checkpoint.pt")
    elif kind == "parent":
        (scratch / "artifacts").rename(scratch / "hidden")
        (scratch / "artifacts").symlink_to(scratch / "hidden")
    with pytest.raises((OSError, ValueError)):
        publish_snapshot(scratch, root, result)
    assert [p.name for p in root.iterdir()] == [".gpu-control-run"]


@pytest.mark.parametrize("excess", [False, True])
def test_supervisor_directs_every_workload_to_disposable_local_storage(dirs, monkeypatch, excess):
    root, _ = dirs
    protected, paths = [], []
    monkeypatch.setattr(supervisor, "protect_volume", protected.append)
    for key in ("RUN_ID", "COMMIT", "ENTRYPOINT", "MANIFEST_SHA256", "DEPENDENCIES_LOCK",
                "LOCK_SHA256", "GPU_PROFILE", "WHEELHOUSE"):
        monkeypatch.setenv("GPU_CONTROL_" + key, key)

    def fake(repository, commit, entrypoint, runtime, path, **kwargs):
        assert protected == [root] and runtime == 75
        assert not path.is_relative_to(root)
        paths.append(path)
        path.mkdir()
        (path / "checkpoint.pt").write_bytes(b"weights")
        if excess:
            for index in range(16):
                (path / str(index)).touch()
        assert kwargs["cancelled"]() is excess
        assert not (root / "checkpoint").exists()
        return {"state": "succeeded", "checkpoint": record(b"weights")}

    monkeypatch.setattr(supervisor, "run_custom_training", fake)
    result = supervisor.run_isolated(root, 120)
    assert not paths[0].exists()
    if excess:
        assert result["failure_code"] == "TRAINING_OUTPUT_INVALID"
        assert not (root / "checkpoint").exists()
    else:
        assert (root / "checkpoint/checkpoint.pt").read_bytes() == b"weights"


def test_volume_refuses_permission_mismatch(dirs):
    root, _ = dirs
    root.chmod(0o777)
    with pytest.raises(ValueError):
        protect_volume(root)


@pytest.mark.skipif(os.geteuid() != 0, reason="requires a disposable Linux root test container")
def test_actual_child_uid_cannot_access_protected_mount(tmp_path):
    import tempfile
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        parent = Path(directory)
        parent.chmod(0o711)
        root = parent / "output"
        root.mkdir(mode=0o711)
        (root / ".gpu-control-run").touch()
        protect_volume(root)
        child = subprocess.run([sys.executable, "-I", "-S", "-c",
            "import os,sys;sys.exit(int(os.access(sys.argv[1],os.W_OK|os.X_OK) or os.access(sys.argv[1],os.X_OK)))",
            str(root)], user=10001, group=10001, extra_groups=(), timeout=5, check=False)
        assert child.returncode == 0
