"""Run staged owner code in a fixed native or tensor-only sandbox.

This module is an execution primitive, not an admission or provider adapter.
The caller must authenticate the owner, verify the immutable source/lock,
prepare private per-run directories and bind a current budgeted plan before
calling it. It must also arrange one-job worker replacement and persist outputs.
Never pass a provider credential or a GitHub credential to this process.
"""

from __future__ import annotations

import asyncio
import hashlib
import itertools
import json
import os
import re
import signal
import stat
import subprocess
import threading
import time
from pathlib import Path
from owner_bootstrap import GENERATED_LOCK, NO_WHEELS, validate_profile

_BWRAP = "/usr/bin/bwrap"
_PYTHON = "/usr/bin/python3"
_BOOTSTRAP = Path("/opt/gpu-control/owner_bootstrap.py")
_TENSOR = Path("/opt/gpu-control/runpod_tensor.py")
_TENSOR_PREFIX = [_PYTHON, "-I", "-S", "-B", str(_TENSOR), "serve"]
_UID = 10001
_GPU_CONTROL_NODES = ("nvidiactl", "nvidia-uvm", "nvidia-uvm-tools")
_PATH_PART = re.compile(r"[A-Za-z0-9_.-]+\Z")


def _descendant_start(pid, leader):
    """Read Linux parent chain and process start ticks, ignoring process names."""
    start = None
    for _ in range(32):
        if pid <= 1 or pid == leader:
            return start if pid == leader else None
        fields = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b") ", 1)[1].split()
        if start is None:
            start = int(fields[19])
        pid = int(fields[1])
    return None


def _sample_owner_sm(leader):
    # Supporting evidence only: host and container PID namespaces may differ.
    # Never forward process names, PIDs, or raw provider output.
    try:
        sample = subprocess.run(
            ["/usr/bin/nvidia-smi", "pmon", "-s", "u", "-c", "1"],
            env={"PATH": "/usr/bin:/bin", "LANG": "C"}, cwd="/",
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=2, check=True)
        for line in sample.stdout.splitlines():
            row = line.split()
            if (len(row) >= 5 and row[0] == b"0" and row[1].isdigit() and
                    row[2] == b"C" and row[3].isdigit() and 0 < int(row[3]) <= 100 and
                    _descendant_start(int(row[1]), leader) is not None):
                return True
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return False


def _entrypoint(value: str) -> str:
    if (not isinstance(value, str) or not value.endswith(".py") or len(value) > 240 or
            value.startswith("/") or any(part in ("", ".", "..") or not _PATH_PART.fullmatch(part)
                                          for part in value.split("/"))):
        raise ValueError("invalid_entrypoint")
    return value


def _arguments(values: list[str]) -> list[str]:
    if (not isinstance(values, list) or len(values) > 16 or
            any(not isinstance(value, str) or not value or len(value.encode("utf-8")) > 256 or
                any(ord(char) < 32 or ord(char) == 127 for char in value) for value in values)):
        raise ValueError("invalid_arguments")
    return values


def _private_directory(value: str | os.PathLike) -> Path:
    path = Path(value)
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        raise ValueError("invalid_workload_directory")
    resolved = path.resolve(strict=True)
    if resolved != path:
        raise ValueError("invalid_workload_directory")
    # Bubblewrap maps the launcher's host UID to the workload UID in its user
    # namespace. Chowning these directories to the in-namespace numeric UID on
    # the host would instead make them inaccessible after the mapping.
    info = resolved.stat()
    mode = stat.S_IMODE(info.st_mode)
    if info.st_uid != os.geteuid() or mode & 0o077 or mode & 0o700 != 0o700:
        raise ValueError("invalid_workload_directory")
    return resolved


def _assigned_card():
    """Keep the physical GPU node name. CUDA sees the sole visible card as ordinal 0."""
    try:
        cards = [name for name in os.listdir("/dev") if re.fullmatch(r"nvidia[0-9]+", name)]
        if len(cards) != 1 or not re.fullmatch(r"nvidia(?:0|[1-9][0-9]{0,2})", cards[0]):
            raise ValueError("gpu_devices_unavailable")
        card = Path("/dev") / cards[0]
        minor = int(card.name[6:])
        info = card.lstat()
        if not stat.S_ISCHR(info.st_mode) or minor >= 255:
            raise ValueError("gpu_devices_unavailable")
        # A nonzero host device must match its NVIDIA driver device number.
        # Never rename a card or mount a directory of possible devices.
        if minor and (os.major(info.st_rdev) != 195 or os.minor(info.st_rdev) != minor):
            raise ValueError("gpu_devices_unavailable")
        return card
    except OSError as exc:
        raise ValueError("gpu_devices_unavailable") from exc


def build_sandbox_command(source_dir: str | os.PathLike, output_dir: str | os.PathLike,
                          wheelhouse_dir: str | os.PathLike, entrypoint: str, arguments: list[str],
                          lock_path: str, lock_sha256: str, *, profile=None) -> list[str]:
    """Build a fixed, credential-free launcher; never accept a shell or image.

    Direct device workloads require every namespace. Standalone *_tensor.py
    selects an isolated CPU child and a separate CUDA broker before launch.
    There is no alternate route after any isolation or execution failure.
    The caller creates private source/output directories owned by the launcher
    and ensures no concurrent writer can alter source. It is mounted read-only
    inside the workload namespace.
    """
    source, output, wheels = (_private_directory(source_dir), _private_directory(output_dir),
                              _private_directory(wheelhouse_dir))
    directories = (source, output, wheels)
    if any(a == b or a.is_relative_to(b) or b.is_relative_to(a)
           for index, a in enumerate(directories) for b in directories[index + 1:]):
        raise ValueError("invalid_workload_directory")
    name, args = _entrypoint(entrypoint), _arguments(arguments)
    script = source.joinpath(*name.split("/"))
    try:
        resolved_script = script.resolve(strict=True)
        if (not resolved_script.is_relative_to(source) or resolved_script != script or
                not stat.S_ISREG(script.lstat().st_mode)):
            raise ValueError("invalid_entrypoint")
    except OSError as exc:
        raise ValueError("invalid_entrypoint") from exc
    if (not isinstance(lock_path, str) or not lock_path.endswith(".lock") or len(lock_path) > 240 or
            lock_path.startswith("/") or any(part in ("", ".", "..") or not _PATH_PART.fullmatch(part)
                                             for part in lock_path.split("/")) or
            not isinstance(lock_sha256, str) or re.fullmatch(r"[a-f0-9]{64}", lock_sha256) is None):
        raise ValueError("invalid_dependency_lock")
    lock = source.joinpath(*lock_path.split("/"))
    try:
        if (lock.resolve(strict=True) != lock or not stat.S_ISREG(lock.lstat().st_mode) or
                not 1 <= lock.stat().st_size <= 65536 or hashlib.sha256(lock.read_bytes()).hexdigest() != lock_sha256):
            raise ValueError("invalid_dependency_lock")
    except OSError as exc:
        raise ValueError("invalid_dependency_lock") from exc
    try:
        entries = list(itertools.islice(wheels.iterdir(), 129))
        standalone = lock.read_bytes() == NO_WHEELS
        if standalone and (lock_path != GENERATED_LOCK or args or profile or entries):
            raise ValueError("invalid_wheelhouse")
        if ((not standalone and not entries) or len(entries) > 128 or any(item.is_symlink() or not item.is_file() or
                not item.name.endswith(".whl") or len(item.name) > 255 or
                re.fullmatch(r"[A-Za-z0-9_.+-]+", item.name) is None or item.stat().st_size < 1
                for item in entries) or sum(item.stat().st_size for item in entries) > 4 * 1024**3):
            raise ValueError("invalid_wheelhouse")
    except OSError as exc:
        raise ValueError("invalid_wheelhouse") from exc
    bootstrap = _BOOTSTRAP
    try:
        info = bootstrap.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or
                stat.S_IMODE(info.st_mode) & 0o022):
            raise ValueError("trusted_bootstrap_unavailable")
    except OSError as exc:
        raise ValueError("trusted_bootstrap_unavailable") from exc

    command = [_BWRAP, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
               "--uid", str(_UID), "--gid", str(_UID), "--clearenv",
               "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
               "--setenv", "HOME", "/tmp", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
               "--setenv", "PYTHONUNBUFFERED", "1", "--setenv", "GPU_CONTROL_CHECKPOINT_DIR", "/output",
               "--setenv", "CUDA_VISIBLE_DEVICES", "0",
               "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/bin", "/bin",
               "--ro-bind-try", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64",
               "--dir", "/etc", "--ro-bind-try", "/etc/ld.so.cache", "/etc/ld.so.cache",
               "--dev", "/dev", "--proc", "/proc", "--perms", "1777", "--tmpfs", "/tmp",
               "--ro-bind", str(source), "/workspace", "--ro-bind", str(wheels), "/wheelhouse",
               "--ro-bind", str(bootstrap), "/bootstrap.py", "--bind", str(output), "/output"]
    devices = [_assigned_card()]
    for device in _GPU_CONTROL_NODES:
        path = Path("/dev") / device
        try:
            if stat.S_ISCHR(path.lstat().st_mode):
                devices.append(path)
        except FileNotFoundError:
            continue
    if "nvidiactl" not in {item.name for item in devices}:
        raise ValueError("gpu_devices_unavailable")
    if standalone and name.endswith("_tensor.py"):
        info = _TENSOR.lstat()
        if (os.geteuid() != 0 or info.st_uid != 0 or not stat.S_ISREG(info.st_mode) or
                info.st_mode & 0o022 or script.stat().st_size > 1024**2):
            raise ValueError("trusted_tensor_supervisor_unavailable")
        return [*_TENSOR_PREFIX, str(source), str(output), name]
    for path in devices:
        command.extend(("--dev-bind", str(path), str(path)))
    # The fixed bootstrap installs only hash-verified local wheels inside the
    # isolated network namespace before starting the selected entrypoint.
    if profile is not None:
        validate_profile(name, profile)
    profile_arg = [] if profile is None else [json.dumps(profile, sort_keys=True, separators=(',', ':'))]
    command.extend(("--chdir", "/workspace", "--", _PYTHON, "-s", "/bootstrap.py", lock_path, name, *profile_arg, "--", *args))
    return command


def run_isolated(source_dir: str | os.PathLike, output_dir: str | os.PathLike,
                 wheelhouse_dir: str | os.PathLike, entrypoint: str, arguments: list[str],
                 lock_path: str, lock_sha256: str, runtime_seconds: int, *,
                 cancelled=lambda: False, output_limit: int = 65536, poll_interval: float = 0.05, profile=None) -> dict:
    """Run the fixed sandbox and kill its process group on exit.

    waitid(WNOWAIT) keeps the group leader unreaped until killpg has finished,
    avoiding a PID reuse race when descendants outlive the leader. The enclosing
    native PID namespace is also destroyed when its supervisor is killed.
    The tensor child cannot create tasks or change its process group.
    Provider job termination is a separate observation and is not asserted here.
    """
    if (type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3000 or
            type(output_limit) is not int or not 1 <= output_limit <= 1024 * 1024 or
            not callable(cancelled) or not 0 < poll_interval <= 1):
        raise ValueError("invalid_runtime")
    if os.name != "posix" or not all(hasattr(os, item) for item in ("waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT")):
        raise RuntimeError("safe_process_observation_unavailable")
    command = build_sandbox_command(source_dir, output_dir, wheelhouse_dir, entrypoint, arguments, lock_path, lock_sha256,
                                    **({'profile':profile} if profile is not None else {}))
    tensor = command[:len(_TENSOR_PREFIX)] == _TENSOR_PREFIX
    if tensor:
        command.append(str(runtime_seconds))
    # A cancellation can arrive while sandbox setup is being constructed.
    # Avoid starting a process if it is already known locally. This does not
    # make the external cancellation and process launch atomic.
    if cancelled():
        return {"state": "cancelled", "gpu_used": None}
    # No environment variable from the RunPod worker is inherited, even by
    # bubblewrap itself. The sandbox applies its own fixed --clearenv list.
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    if tensor:
        environment.update(LD_LIBRARY_PATH="/usr/local/nvidia/lib64:/usr/local/nvidia/lib",
                           CUDA_CACHE_DISABLE="1")
    process = subprocess.Popen(command, cwd="/", env=environment, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if tensor else subprocess.STDOUT,
                               start_new_session=True)
    data = bytearray()

    def drain():
        while chunk := process.stdout.read(8192):
            remaining = output_limit + 1 - len(data)
            if remaining > 0:
                data.extend(chunk[:remaining])

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    sampled, stop = threading.Event(), threading.Event()

    def monitor():
        while not stop.wait(0.5):
            if _sample_owner_sm(process.pid):
                if not stop.is_set():
                    sampled.set()
                return

    observer = threading.Thread(target=monitor, daemon=True)
    deadline, reason, killed = time.monotonic() + runtime_seconds, None, False
    try:
        observer.start()
        while True:
            observed = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if observed is not None:
                break
            if cancelled():
                reason = "cancelled"
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                reason = "timeout"
                break
            time.sleep(min(poll_interval, remaining))
    finally:
        stop.set()
        try:
            os.killpg(process.pid, signal.SIGKILL)
            killed = True
        except ProcessLookupError:
            killed = True
        except OSError:
            # A direct kill may stop the leader but is not proof that every
            # descendant is gone; retain cleanup_unknown even if it succeeds.
            try:
                process.kill()
            except OSError:
                pass
        finally:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                killed = False
    reader.join(timeout=1)
    if not killed or reader.is_alive():
        return {"state": "cleanup_unknown", "gpu_used": None}
    if tensor:
        # Only the fixed supervisor writes to this pipe. No logs, stdout or
        # metrics from the owner process may become GPU evidence.
        if reason:
            return {"state": reason, "gpu_used": None}
        observed = re.fullmatch(rb"tensor_matmuls=([1-9][0-9]{0,3})\n", data)
        if process.returncode != 0 or not observed or int(observed[1]) > 2048:
            allowed = (b"tensor_stage", b"tensor_cuda_init", b"tensor_child_launch",
                       b"tensor_protocol", b"tensor_evidence", b"tensor_metrics")
            label = next((v.decode("ascii") for v in allowed if data == v + b"\n"), "tensor_exit")
            return {"state": "failed", "exit_code": 1, "gpu_used": None, "failure_phase": label}
        return {"state": "succeeded", "gpu_used": None, "exit_code": 0, "output": "",
                "output_truncated": False, "synchronized_cuda_matmuls": int(observed[1])}
    return {"state": reason or ("succeeded" if process.returncode == 0 else "failed"),
            "exit_code": process.returncode,
            "output": bytes(data[:output_limit]).decode("utf-8", errors="ignore"),
            **({"worker_gpu_observation": "descendant_sm_sample"} if sampled.is_set() else {}),
            "output_truncated": len(data) > output_limit,
            "gpu_used": None}


async def run_isolated_cancellable(source_dir: str | os.PathLike, output_dir: str | os.PathLike,
                                   wheelhouse_dir: str | os.PathLike, entrypoint: str, arguments: list[str],
                                   lock_path: str, lock_sha256: str, runtime_seconds: int, **kwargs) -> dict:
    """Stop the isolated process group before propagating provider cancellation."""
    stopped = threading.Event()
    task = asyncio.create_task(asyncio.to_thread(run_isolated, source_dir, output_dir, wheelhouse_dir,
        entrypoint, arguments, lock_path, lock_sha256, runtime_seconds, cancelled=stopped.is_set, **kwargs))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        stopped.set()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=7)
        except Exception:
            # The provider must replace the entire one-job worker. Never claim
            # resource cleanup from an unobserved local process exit.
            pass
        raise
