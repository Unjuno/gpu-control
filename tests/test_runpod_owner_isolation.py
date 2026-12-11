"""Contract tests for the not-yet-deployed RunPod owner runtime."""

import asyncio
import importlib.util
import os
from pathlib import Path
import stat
import sys
import time

import pytest


_MODULE = Path(__file__).parents[1] / "workloads/runpod-owner/isolated_runner.py"
_SPEC = importlib.util.spec_from_file_location("runpod_owner_isolated_runner", _MODULE)
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)


@pytest.fixture
def workload(tmp_path, monkeypatch):
    source, output = (tmp_path / "source").resolve(), (tmp_path / "output").resolve()
    source.mkdir()
    output.mkdir()
    source.chmod(0o700)
    output.chmod(0o700)
    (source / "train.py").write_text("print('fixture')\n")
    original = Path.lstat

    def device_lstat(path):
        if str(path) in {"/dev/nvidia0", "/dev/nvidiactl"}:
            return os.stat_result((stat.S_IFCHR | 0o660, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        if str(path).startswith("/dev/nvidia"):
            raise FileNotFoundError
        return original(path)

    monkeypatch.setattr(Path, "lstat", device_lstat)
    return source, output


def test_fixed_command_requires_isolation_and_excludes_control_credentials(workload, monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "must-not-enter-workload")
    source, output = workload
    command = runner.build_sandbox_command(source, output, "train.py", ["--steps", "2"])
    for flag in ("--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "--clearenv"):
        assert flag in command
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert command[command.index("--ro-bind", command.index("--tmpfs")) + 1 :][:2] == [str(source), "/workspace"]
    assert command[-5:] == ["/usr/bin/python3", "-s", "/workspace/train.py", "--steps", "2"]
    assert "must-not-enter-workload" not in repr(command)
    assert "/dev/nvidia0" in command and "/dev/nvidiactl" in command
    assert "/dev/nvidia1" not in command and "/dev/kvm" not in command
    assert command[command.index("CUDA_VISIBLE_DEVICES") + 1] == "0"


@pytest.mark.parametrize("entrypoint", ["../secret.py", "/tmp/file.py", "-m", "dir//file.py", "x.py\x00"])
def test_entrypoint_cannot_escape_or_replace_interpreter(workload, entrypoint):
    with pytest.raises(ValueError, match="invalid_entrypoint"):
        runner.build_sandbox_command(*workload, entrypoint, [])


def test_source_symlink_and_nested_output_are_rejected(workload, tmp_path):
    source, output = workload
    (source / "link.py").symlink_to(tmp_path / "secret.py")
    with pytest.raises(ValueError, match="invalid_entrypoint"):
        runner.build_sandbox_command(source, output, "link.py", [])
    nested = source / "output"
    nested.mkdir()
    nested.chmod(0o700)
    with pytest.raises(ValueError, match="invalid_workload_directory"):
        runner.build_sandbox_command(source, nested, "train.py", [])


def test_source_and_output_must_be_private_to_the_launcher(workload):
    source, output = workload
    source.chmod(0o755)
    with pytest.raises(ValueError, match="invalid_workload_directory"):
        runner.build_sandbox_command(source, output, "train.py", [])


def test_missing_gpu_is_not_reported_as_gpu_execution(tmp_path, monkeypatch):
    source, output = (tmp_path / "source").resolve(), (tmp_path / "output").resolve()
    source.mkdir()
    output.mkdir()
    source.chmod(0o700)
    output.chmod(0o700)
    (source / "train.py").write_text("pass\n")
    original = Path.lstat

    def no_devices(path):
        if str(path).startswith("/dev/nvidia"):
            raise FileNotFoundError
        return original(path)

    monkeypatch.setattr(Path, "lstat", no_devices)
    with pytest.raises(ValueError, match="gpu_devices_unavailable"):
        runner.build_sandbox_command(source, output, "train.py", [])


_WAITID_AVAILABLE = all(hasattr(os, name) for name in ("waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT"))


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_output_is_bounded_and_parent_environment_is_not_inherited(workload, monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "must-not-enter-child")
    command = [sys.executable, "-c", "import os; print(os.getenv('RUNPOD_API_KEY', 'absent')); print('x'*500)"]
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: command)
    result = runner.run_isolated(*workload, "train.py", [], 3, output_limit=32)
    assert result["state"] == "succeeded"
    assert result["output"].startswith("absent\n")
    assert result["output_truncated"] is True
    assert result["gpu_used"] is None


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_timeout_kills_entire_process_group(workload, tmp_path, monkeypatch):
    marker = tmp_path / "escaped"
    child = f"import time,pathlib;time.sleep(2);pathlib.Path({str(marker)!r}).touch()"
    parent = f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{child!r}]);time.sleep(60)"
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: [sys.executable, "-c", parent])
    result = runner.run_isolated(*workload, "train.py", [], 1)
    assert result["state"] == "timeout"
    time.sleep(1.2)
    assert not marker.exists()


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_exited_leader_cannot_leave_a_child_running(workload, tmp_path, monkeypatch):
    marker = tmp_path / "escaped-after-exit"
    child = f"import time,pathlib;time.sleep(1);pathlib.Path({str(marker)!r}).touch()"
    parent = f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{child!r}]);time.sleep(0.1)"
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: [sys.executable, "-c", parent])
    result = runner.run_isolated(*workload, "train.py", [], 3)
    assert result["state"] == "succeeded"
    time.sleep(1.1)
    assert not marker.exists()


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_cancellation_stops_child_before_propagating(workload, tmp_path, monkeypatch):
    marker = tmp_path / "escaped-after-cancel"
    child = f"import time,pathlib;time.sleep(1);pathlib.Path({str(marker)!r}).touch()"
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: [sys.executable, "-c", child])

    async def exercise():
        task = asyncio.create_task(runner.run_isolated_cancellable(*workload, "train.py", [], 3))
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(exercise())
    time.sleep(1)
    assert not marker.exists()
