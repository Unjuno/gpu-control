"""Contract tests for the not-yet-deployed RunPod owner runtime."""

import asyncio
import hashlib
import importlib.util
import os
from pathlib import Path
import stat
import sys
import threading
import time
from types import SimpleNamespace

import pytest


_MODULE = Path(__file__).parents[1] / "workloads/runpod-owner/isolated_runner.py"
sys.path.insert(0, str(_MODULE.parent))
_SPEC = importlib.util.spec_from_file_location("runpod_owner_isolated_runner", _MODULE)
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)
_BOOTSTRAP_SPEC = importlib.util.spec_from_file_location(
    "runpod_owner_bootstrap", _MODULE.with_name("owner_bootstrap.py"))
bootstrap = importlib.util.module_from_spec(_BOOTSTRAP_SPEC)
_BOOTSTRAP_SPEC.loader.exec_module(bootstrap)
LOCK = "requirements.lock"
LOCK_TEXT = "example==1.0 --hash=sha256:" + "a" * 64 + "\n"
LOCK_SHA = hashlib.sha256(LOCK_TEXT.encode()).hexdigest()


@pytest.fixture
def workload(tmp_path, monkeypatch):
    source, output, wheels = ((tmp_path / item).resolve() for item in ("source", "output", "wheelhouse"))
    source.mkdir()
    output.mkdir()
    wheels.mkdir()
    source.chmod(0o700)
    output.chmod(0o700)
    wheels.chmod(0o700)
    (source / "train.py").write_text("print('fixture')\n")
    (source / LOCK).write_text(LOCK_TEXT)
    (wheels / "example-1.0-py3-none-any.whl").write_bytes(b"fixture")
    monkeypatch.setattr(runner, "_BOOTSTRAP", _MODULE.with_name("owner_bootstrap.py"))
    original = Path.lstat

    def device_lstat(path):
        if str(path) in {"/dev/nvidia0", "/dev/nvidiactl"}:
            return os.stat_result((stat.S_IFCHR | 0o660, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        if str(path).startswith("/dev/nvidia"):
            raise FileNotFoundError
        return original(path)

    monkeypatch.setattr(Path, "lstat", device_lstat)
    original_list = os.listdir
    monkeypatch.setattr(os, "listdir", lambda path=".": ["nvidia0", "nvidiactl"]
                        if path == "/dev" else original_list(path))
    return source, output, wheels


def test_fixed_command_requires_isolation_and_excludes_control_credentials(workload, monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "must-not-enter-workload")
    source, output, wheels = workload
    command = runner.build_sandbox_command(source, output, wheels, "train.py", ["--steps", "2"], LOCK, LOCK_SHA)
    for flag in ("--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "--clearenv"):
        assert flag in command
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert command[command.index("--ro-bind", command.index("--tmpfs")) + 1 :][:2] == [str(source), "/workspace"]
    assert command[-8:] == ["/usr/bin/python3", "-s", "/bootstrap.py", LOCK, "train.py", "--", "--steps", "2"]
    assert "/wheelhouse" in command
    assert "must-not-enter-workload" not in repr(command)
    assert "/dev/nvidia0" in command and "/dev/nvidiactl" in command
    assert "/dev/nvidia1" not in command and "/dev/kvm" not in command
    assert command[command.index("CUDA_VISIBLE_DEVICES") + 1] == "0"


@pytest.mark.parametrize("nodes,kind,minor,allowed", [
    (["nvidia7"], stat.S_IFCHR, 7, True),
    (["nvidia7", "nvidia0"], stat.S_IFCHR, 7, False),
    (["nvidia7", "nvidia3"], stat.S_IFCHR, 7, False),
    (["nvidia7"], stat.S_IFLNK, 7, False),
    (["nvidia7"], stat.S_IFREG, 7, False),
    (["nvidia7"], stat.S_IFCHR, 2, False),
    (["nvidia07"], stat.S_IFCHR, 7, False),
    (["nvidia255"], stat.S_IFCHR, 255, False),
    ([], stat.S_IFCHR, 7, False),
])
def test_exactly_one_assigned_card_even_when_the_host_minor_is_nonzero(
        workload, monkeypatch, nodes, kind, minor, allowed):
    original_list, original_stat = os.listdir, Path.lstat
    monkeypatch.setattr(os, "listdir", lambda path=".": nodes + ["nvidiactl", "kvm", "nvidia-caps"]
                        if path == "/dev" else original_list(path))

    def device_stat(path):
        if str(path) == "/dev/nvidia7":
            return SimpleNamespace(st_mode=kind | 0o660, st_rdev=os.makedev(195, minor))
        if str(path) == "/dev/nvidia0" and "nvidia0" not in nodes:
            raise FileNotFoundError()
        return original_stat(path)

    monkeypatch.setattr(Path, "lstat", device_stat)
    if not allowed:
        with pytest.raises(ValueError, match="gpu_devices_unavailable"):
            runner.build_sandbox_command(*workload, "train.py", [], LOCK, LOCK_SHA)
        return
    args = runner.build_sandbox_command(*workload, "train.py", [], LOCK, LOCK_SHA)
    assert args.count("/dev/nvidia7") == 2 and "/dev/nvidia0" not in args
    assert "/dev/kvm" not in args and "/dev/nvidia-caps" not in args
    assert args[args.index("CUDA_VISIBLE_DEVICES") + 1] == "0"
    assert "--unshare-all" in args and "--clearenv" in args


def test_sandbox_passes_only_validated_profile_as_one_bootstrap_argument(workload):
    source,output,wheels=workload
    (source/'src'/'model').mkdir(parents=True)
    (source/'src'/'model'/'train.py').write_text('pass')
    profile={'pythonpath':['src'],'entrypoint_module':'model.train'}
    command=runner.build_sandbox_command(source,output,wheels,'src/model/train.py',['{output_dir}'],LOCK,LOCK_SHA,
                                         profile=profile)
    assert command[-3:] == ['{"entrypoint_module":"model.train","pythonpath":["src"]}','--','{output_dir}']
    with pytest.raises(ValueError,match='invalid_execution_profile'):
        runner.build_sandbox_command(source,output,wheels,'src/model/train.py',[],LOCK,LOCK_SHA,
                                     profile={'pythonpath':['../secret']})


@pytest.mark.parametrize("entrypoint", ["../secret.py", "/tmp/file.py", "-m", "dir//file.py", "x.py\x00"])
def test_entrypoint_cannot_escape_or_replace_interpreter(workload, entrypoint):
    with pytest.raises(ValueError, match="invalid_entrypoint"):
        runner.build_sandbox_command(*workload, entrypoint, [], LOCK, LOCK_SHA)


def test_source_symlink_and_nested_output_are_rejected(workload, tmp_path):
    source, output, wheels = workload
    (source / "link.py").symlink_to(tmp_path / "secret.py")
    with pytest.raises(ValueError, match="invalid_entrypoint"):
        runner.build_sandbox_command(source, output, wheels, "link.py", [], LOCK, LOCK_SHA)
    nested = source / "output"
    nested.mkdir()
    nested.chmod(0o700)
    with pytest.raises(ValueError, match="invalid_workload_directory"):
        runner.build_sandbox_command(source, nested, wheels, "train.py", [], LOCK, LOCK_SHA)


def test_source_and_output_must_be_private_to_the_launcher(workload):
    source, output, wheels = workload
    source.chmod(0o755)
    with pytest.raises(ValueError, match="invalid_workload_directory"):
        runner.build_sandbox_command(source, output, wheels, "train.py", [], LOCK, LOCK_SHA)


def test_lock_and_wheelhouse_are_bound_before_launch(workload):
    source, output, wheels = workload
    with pytest.raises(ValueError, match="invalid_dependency_lock"):
        runner.build_sandbox_command(source, output, wheels, "train.py", [], LOCK, "f" * 64)
    (wheels / "unexpected.txt").write_text("invalid")
    with pytest.raises(ValueError, match="invalid_wheelhouse"):
        runner.build_sandbox_command(source, output, wheels, "train.py", [], LOCK, LOCK_SHA)


def test_bootstrap_rejects_unlocked_or_external_dependency_instructions():
    assert bootstrap.valid_lock(LOCK_TEXT) is True
    assert bootstrap.valid_lock("example==1.0\n") is False
    assert bootstrap.valid_lock("--index-url https://example.invalid\n" + LOCK_TEXT) is False
    assert bootstrap.valid_lock(LOCK_TEXT + LOCK_TEXT) is False
    assert bootstrap.valid_lock("# no wheels\n") is False


def test_bootstrap_resolves_output_directory_and_rejects_unbound_checkpoint():
    assert bootstrap.resolve_arguments(['--output','{output_dir}','--steps','3']) == ['--output','/output','--steps','3']
    with pytest.raises(ValueError,match='input_checkpoint_unavailable'):
        bootstrap.resolve_arguments(['--input','{input_checkpoint}'])


def test_bootstrap_resolves_repository_module_without_shadowing(tmp_path):
    workspace=tmp_path/'workspace'; (workspace/'src'/'model').mkdir(parents=True)
    (workspace/'src'/'model'/'__init__.py').write_text('')
    (workspace/'src'/'model'/'train.py').write_text('pass')
    profile={'pythonpath':['src'],'entrypoint_module':'model.train'}
    roots,module=bootstrap.resolve_profile(workspace,'src/model/train.py',profile)
    assert roots==[workspace,workspace/'src'] and module=='model.train'
    (workspace/'model.py').write_text('pass')
    with pytest.raises(ValueError,match='invalid_execution_profile'):
        bootstrap.resolve_profile(workspace,'src/model/train.py',profile)
    with pytest.raises(ValueError,match='invalid_execution_profile'):
        bootstrap.validate_profile('src/model/train.py',{'pythonpath':['../secret']})


def test_bootstrap_profile_rejects_symlinked_pythonpath(tmp_path):
    workspace=tmp_path/'workspace'; workspace.mkdir()
    (workspace/'src').symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError,match='invalid_execution_profile'):
        bootstrap.resolve_profile(workspace,'train.py',{'pythonpath':['src']})


def test_missing_gpu_is_not_reported_as_gpu_execution(tmp_path, monkeypatch):
    source, output, wheels = ((tmp_path / item).resolve() for item in ("source", "output", "wheelhouse"))
    source.mkdir()
    output.mkdir()
    wheels.mkdir()
    source.chmod(0o700)
    output.chmod(0o700)
    wheels.chmod(0o700)
    (source / "train.py").write_text("pass\n")
    (source / LOCK).write_text(LOCK_TEXT)
    (wheels / "example-1.0-py3-none-any.whl").write_bytes(b"fixture")
    monkeypatch.setattr(runner, "_BOOTSTRAP", _MODULE.with_name("owner_bootstrap.py"))
    original = Path.lstat

    def no_devices(path):
        if str(path).startswith("/dev/nvidia"):
            raise FileNotFoundError
        return original(path)

    monkeypatch.setattr(Path, "lstat", no_devices)
    with pytest.raises(ValueError, match="gpu_devices_unavailable"):
        runner.build_sandbox_command(source, output, wheels, "train.py", [], LOCK, LOCK_SHA)


_WAITID_AVAILABLE = all(hasattr(os, name) for name in ("waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT"))


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_output_is_bounded_and_parent_environment_is_not_inherited(workload, monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", "must-not-enter-child")
    command = [sys.executable, "-c", "import os; print(os.getenv('RUNPOD_API_KEY', 'absent')); print('x'*500)"]
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: command)
    result = runner.run_isolated(*workload, "train.py", [], LOCK, LOCK_SHA, 3, output_limit=32)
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
    result = runner.run_isolated(*workload, "train.py", [], LOCK, LOCK_SHA, 1)
    assert result["state"] == "timeout"
    time.sleep(1.2)
    assert not marker.exists()


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_exited_leader_cannot_leave_a_child_running(workload, tmp_path, monkeypatch):
    marker = tmp_path / "escaped-after-exit"
    child = f"import time,pathlib;time.sleep(1);pathlib.Path({str(marker)!r}).touch()"
    parent = f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{child!r}]);time.sleep(0.1)"
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: [sys.executable, "-c", parent])
    result = runner.run_isolated(*workload, "train.py", [], LOCK, LOCK_SHA, 3)
    assert result["state"] == "succeeded"
    time.sleep(1.1)
    assert not marker.exists()


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_cancellation_during_sandbox_setup_never_starts_a_process(workload, monkeypatch):
    cancelled = threading.Event()
    def build(*_args):
        cancelled.set()
        return [sys.executable, "-c", "raise SystemExit(1)"]
    monkeypatch.setattr(runner, "build_sandbox_command", build)
    def unexpected_start(*_args, **_kwargs):
        pytest.fail("a cancelled workload started a process")
    monkeypatch.setattr(runner.subprocess, "Popen", unexpected_start)
    assert runner.run_isolated(*workload, "train.py", [], LOCK, LOCK_SHA, 3,
                               cancelled=cancelled.is_set) == {"state": "cancelled", "gpu_used": None}


@pytest.mark.skipif(not _WAITID_AVAILABLE, reason="requires safe POSIX waitid(WNOWAIT)")
def test_cancellation_stops_child_before_propagating(workload, tmp_path, monkeypatch):
    marker = tmp_path / "escaped-after-cancel"
    child = f"import time,pathlib;time.sleep(1);pathlib.Path({str(marker)!r}).touch()"
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_args: [sys.executable, "-c", child])

    async def exercise():
        task = asyncio.create_task(runner.run_isolated_cancellable(*workload, "train.py", [], LOCK, LOCK_SHA, 3))
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(exercise())
    time.sleep(1)
    assert not marker.exists()


def test_standalone_input_keeps_the_fixed_launcher_and_fails_on_extra_wheels(workload):
    source, output, wheels = workload
    lock = source / bootstrap.GENERATED_LOCK
    lock.parent.mkdir()
    lock.write_bytes(bootstrap.NO_WHEELS)
    sha = hashlib.sha256(lock.read_bytes()).hexdigest()
    empty = source.parent / "empty"
    empty.mkdir(mode=0o700)
    def command(packages, args):
        return runner.build_sandbox_command(source, output, packages, "train.py", args, bootstrap.GENERATED_LOCK, sha)
    assert "--unshare-all" in command(empty, [])
    assert "--clearenv" in command(empty, [])
    with pytest.raises(ValueError, match="invalid_wheelhouse"):
        command(wheels, [])
    with pytest.raises(ValueError, match="invalid_wheelhouse"):
        command(empty, ["--train"])
    with pytest.raises(ValueError, match="invalid_wheelhouse"):
        runner.build_sandbox_command(source, output, empty, "train.py", [], LOCK, LOCK_SHA)
