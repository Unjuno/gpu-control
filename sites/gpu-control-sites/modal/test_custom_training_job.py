import hashlib
import json
import os
import subprocess
import sys

import pytest

import custom_training_job
from custom_training_job import checkpoint_manifest, metrics_manifest, run_custom_training
from test_custom_training_source import git, make_repo


def test_pinned_source_runs_and_returns_checkpoint_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(custom_training_job, "probe_gpu", lambda profile, **kwargs: {
        "name": "NVIDIA L4", "capability": [8, 9], "cuda": "12.8"})
    monkeypatch.setattr(custom_training_job, "install_locked_dependencies",
                        lambda *_args, **_kwargs: sys.executable)
    monkeypatch.setattr(custom_training_job, "gpu_activity_probe", lambda: True)
    repo, _ = make_repo(tmp_path)
    (repo / "train.py").write_text(
        "import os, pathlib\n"
        "(pathlib.Path(os.environ['GPU_CONTROL_CHECKPOINT_DIR']) / 'checkpoint.pt').write_bytes(b'weights')\n"
        "(pathlib.Path(os.environ['GPU_CONTROL_CHECKPOINT_DIR']) / 'metrics.json').write_text('{\\\"loss\\\":1.25,\\\"step\\\":10}')\n"
    )
    git(repo, "add", "train.py")
    (repo / ".gpu-control").mkdir()
    (repo / ".gpu-control" / "experiment.json").write_text(json.dumps({"entrypoint": "train.py",
        "outputs": ["checkpoints", "metrics.json"]}))
    (repo / "requirements.lock").write_text("torch==2.0.0\n")
    git(repo, "add", ".gpu-control/experiment.json", "requirements.lock")
    git(repo, "commit", "-m", "training")
    sha = git(repo, "rev-parse", "HEAD")
    (repo / "train.py").write_text("raise Exception('dirty worktree')")
    result = run_custom_training(repo, sha, "train.py", 5, tmp_path / "checkpoints",
        expected_manifest_sha256=hashlib.sha256((repo / ".gpu-control/experiment.json").read_bytes()).hexdigest(),
        dependencies_lock="requirements.lock",
        expected_lock_sha256=hashlib.sha256((repo / "requirements.lock").read_bytes()).hexdigest(),
        run_id="a" * 32, gpu_profile="L4", drop_privileges=False)
    assert result["state"] == "succeeded" and result["source_sha"] == sha
    assert result["run_id"] == "a" * 32 and result["gpu_used"] is True
    assert result["checkpoint"] == {"filename": "checkpoint.pt", "size_bytes": 7,
                                    "sha256": hashlib.sha256(b"weights").hexdigest()}
    assert result["metrics"]["values"] == {"loss": 1.25, "step": 10}
    assert result["metrics"]["sha256"] == hashlib.sha256(b'{"loss":1.25,"step":10}').hexdigest()
    assert result["gpu"]["name"]


def test_training_command_preserves_venv_interpreter_path(tmp_path, monkeypatch):
    repo, _ = make_repo(tmp_path)
    (repo / "train.py").write_text("print('unused by the intercepted runner')\n")
    (repo / ".gpu-control").mkdir()
    (repo / ".gpu-control" / "experiment.json").write_text(json.dumps({"entrypoint": "train.py",
        "outputs": ["checkpoints", "metrics.json"]}))
    (repo / "requirements.lock").write_text("torch==2.0.0\n")
    git(repo, "add", "train.py", ".gpu-control/experiment.json", "requirements.lock")
    git(repo, "commit", "-m", "venv interpreter regression")
    sha = git(repo, "rev-parse", "HEAD")
    manifest_digest = hashlib.sha256((repo / ".gpu-control/experiment.json").read_bytes()).hexdigest()
    lock_digest = hashlib.sha256((repo / "requirements.lock").read_bytes()).hexdigest()
    venv_python = tmp_path / "runtime" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.symlink_to(sys.executable)
    seen = {}

    monkeypatch.setattr(custom_training_job, "probe_gpu", lambda *_args, **_kwargs: {
        "name": "NVIDIA L4", "capability": [8, 9], "cuda": "12.8"})
    monkeypatch.setattr(custom_training_job, "install_locked_dependencies",
                        lambda *_args, **_kwargs: venv_python)
    monkeypatch.setattr(custom_training_job, "gpu_activity_probe", lambda: True)

    def run(command, _source, _runtime, **kwargs):
        seen["command"] = command
        seen["runtime"] = _runtime
        output = kwargs["checkpoint_dir"]
        (output / "checkpoint.pt").write_bytes(b"weights")
        (output / "metrics.json").write_text('{"loss":1.0}')
        return {"state": "succeeded", "exit_code": 0, "output": "", "output_truncated": False,
                "gpu_activity_seen": True}

    monkeypatch.setattr(custom_training_job, "run_command", run)
    result = run_custom_training(repo, sha, "train.py", 5, tmp_path / "outputs",
        expected_manifest_sha256=manifest_digest, dependencies_lock="requirements.lock",
        expected_lock_sha256=lock_digest, run_id="b" * 32, gpu_profile="L4", drop_privileges=False)

    assert result["state"] == "succeeded"
    assert seen["command"][0] == str(venv_python)
    assert 1 <= seen["runtime"] < 5
    assert seen["command"][0] != os.path.realpath(venv_python)
    def timed_out(_command, _source, _runtime, **kwargs):
        (kwargs["checkpoint_dir"] / "checkpoint.pt").write_bytes(b"partial")
        return {"state": "timeout", "exit_code": -9, "output": "", "output_truncated": False,
                "gpu_activity_seen": True}
    monkeypatch.setattr(custom_training_job, "run_command", timed_out)
    timed = run_custom_training(repo, sha, "train.py", 5, tmp_path / "timed-outputs",
        expected_manifest_sha256=manifest_digest, dependencies_lock="requirements.lock",
        expected_lock_sha256=lock_digest, run_id="c" * 32, gpu_profile="L4", drop_privileges=False)
    assert timed["state"] == "failed" and timed["failure_code"] == "TRAINING_RUNTIME_LIMIT"
    assert timed["checkpoint"]["sha256"] == hashlib.sha256(b"partial").hexdigest()


def test_dependency_timeout_does_not_start_training(tmp_path, monkeypatch):
    repo, _ = make_repo(tmp_path)
    (repo / ".gpu-control").mkdir()
    manifest = repo / ".gpu-control" / "experiment.json"
    manifest.write_text(json.dumps({"entrypoint": "train.py", "outputs": ["checkpoints", "metrics.json"]}))
    lock = repo / "requirements.lock"
    lock.write_text("torch==2.0.0\n")
    git(repo, "add", ".gpu-control/experiment.json", "requirements.lock")
    git(repo, "commit", "-m", "deadline fixture")
    commit = git(repo, "rev-parse", "HEAD")
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("pip", 1)
    monkeypatch.setattr(custom_training_job, "install_locked_dependencies", timeout)
    monkeypatch.setattr(custom_training_job, "run_command", lambda *_args, **_kwargs: pytest.fail("training started"))
    result = run_custom_training(repo, commit, "train.py", 5, tmp_path / "out",
        expected_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),
        dependencies_lock="requirements.lock", expected_lock_sha256=hashlib.sha256(lock.read_bytes()).hexdigest(),
        run_id="a" * 32, gpu_profile="L4", drop_privileges=False)
    assert result["state"] == "failed" and result["failure_code"] == "TRAINING_RUNTIME_LIMIT"
    assert result["gpu_used"] is False


def test_checkpoint_symlink_is_not_followed(tmp_path):
    os.symlink("/etc/passwd", tmp_path / "checkpoint.pt")
    with pytest.raises(OSError):
        checkpoint_manifest(tmp_path)


def test_metrics_symlink_and_non_json_are_not_accepted(tmp_path):
    os.symlink("/etc/passwd", tmp_path / "metrics.json")
    with pytest.raises(OSError):
        metrics_manifest(tmp_path)
    (tmp_path / "metrics.json").unlink()
    (tmp_path / "metrics.json").write_text("[]")
    with pytest.raises(ValueError, match="invalid_metrics"):
        metrics_manifest(tmp_path)


@pytest.mark.parametrize("payload", ['{"loss":NaN}', '{"loss":1,"loss":2}', '{"../secret":1}'])
def test_metrics_reject_nonfinite_duplicate_or_unsafe_values(tmp_path, payload):
    (tmp_path / "metrics.json").write_text(payload)
    with pytest.raises(ValueError, match="invalid_metrics"):
        metrics_manifest(tmp_path)


def test_existing_checkpoint_directory_is_rejected(tmp_path):
    repo, sha = make_repo(tmp_path)
    with pytest.raises(FileExistsError):
        run_custom_training(repo, sha, "train.py", 5, tmp_path,
            expected_manifest_sha256="a" * 64, dependencies_lock="requirements.lock",
            expected_lock_sha256="b" * 64, run_id="a" * 32,
            gpu_profile="L4", drop_privileges=False)
