"""Run an owner-specified argv inside an already isolated workload container.

This module is not a sandbox. The caller must supply an isolated container,
staged immutable source and appropriate filesystem/network/credential policy.
"""
import os
import re
import signal
import stat
import subprocess
import threading
import time
from pathlib import Path

_KAGGLE_CUDA_LIBRARY_PATHS = frozenset({
    '/usr/local/nvidia/lib', '/usr/local/nvidia/lib64', '/usr/local/cuda/lib64',
    '/usr/local/cuda/compat', '/usr/lib/x86_64-linux-gnu',
})
_CUDA_DEVICE = re.compile(r'(?:[0-9]+|GPU-[A-Fa-f0-9-]{8,64}|MIG-(?:GPU-)?[A-Fa-f0-9/-]{8,96})\Z')


def kaggle_cuda_environment(parent):
    """Copy only trusted provider GPU routing, never arbitrary parent secrets."""
    result = {}
    visible = parent.get('CUDA_VISIBLE_DEVICES')
    if visible is not None:
        if not isinstance(visible, str) or len(visible) > 1024:
            raise ValueError('invalid_provider_gpu_environment')
        if visible not in ('', '-1') and (not all(_CUDA_DEVICE.fullmatch(item) for item in visible.split(',')) or
                                           len(visible.split(',')) > 16):
            raise ValueError('invalid_provider_gpu_environment')
        result['CUDA_VISIBLE_DEVICES'] = visible
    library_path = parent.get('LD_LIBRARY_PATH', '')
    if not isinstance(library_path, str) or len(library_path) > 4096:
        raise ValueError('invalid_provider_gpu_environment')
    selected = list(dict.fromkeys(path for path in library_path.split(':') if path in _KAGGLE_CUDA_LIBRARY_PATHS))
    if selected:
        result['LD_LIBRARY_PATH'] = ':'.join(selected)
    return result


def _positive_process_sm(raw, pid):
    # nvidia-smi pmon -s u: gpu, pid, type, sm%, memory%, ...
    # A device allocation or memory usage alone is not compute.
    for line in raw.splitlines():
        fields = line.split()
        if (len(fields) >= 5 and fields[0].isdigit() and fields[1] == str(pid).encode()
                and fields[2] in (b'C', b'C+G') and re.fullmatch(rb'[0-9]{1,3}', fields[3])
                and 0 < int(fields[3]) <= 100):
            return True
    return False


def _observe_kaggle_sm(process, stop, seen):
    # Best-effort telemetry only. The workload shares the environment, so
    # this is never an independent attestation or a billing/cleanup signal.
    while not stop.is_set() and process.poll() is None:
        try:
            result = subprocess.run(['/usr/bin/nvidia-smi', 'pmon', '-s', 'u', '-c', '1'],
                cwd='/', env={'LC_ALL': 'C'}, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
        except (OSError, subprocess.SubprocessError):
            return
        if result.returncode:
            return
        if _positive_process_sm(result.stdout, process.pid) and process.poll() is None:
            seen.set()
            return
        stop.wait(0.25)


def run_command(command, source_dir, runtime_seconds, *, cancelled=lambda: False,
                output_limit=65536, poll_interval=0.1, checkpoint_dir=None,
                drop_privileges=False, on_poll=None, input_checkpoint=None, source_pythonpath=None,
                provider_gpu_env=None):
    if (not isinstance(command, list) or not 1 <= len(command) <= 64
            or any(not isinstance(arg, str) or not arg or '\x00' in arg
                   or len(arg) > 4096 for arg in command)):
        raise ValueError("invalid_command")
    if (type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 86400
            or type(output_limit) is not int or not 1 <= output_limit <= 1048576):
        raise ValueError("invalid_limits")
    cwd = Path(source_dir).resolve(strict=True)
    if not cwd.is_dir():
        raise ValueError("invalid_source_directory")
    # No inherited provider credentials or arbitrary ambient environment.
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp",
           "LOGNAME": "gpu-control", "PYTHONUNBUFFERED": "1"}
    if provider_gpu_env is not None:
        if not isinstance(provider_gpu_env, dict) or provider_gpu_env != kaggle_cuda_environment(provider_gpu_env):
            raise ValueError('invalid_provider_gpu_environment')
        env.update(provider_gpu_env)
    if source_pythonpath is not None:
        if not isinstance(source_pythonpath,list) or not 1 <= len(source_pythonpath) <= 4:
            raise ValueError('invalid_pythonpath')
        resolved_paths=[]
        for value in source_pythonpath:
            path=Path(value)
            if (not path.is_absolute() or path.is_symlink() or not path.is_dir() or
                    not path.resolve(strict=True).is_relative_to(cwd)):
                raise ValueError('invalid_pythonpath')
            resolved_paths.append(str(path.resolve(strict=True)))
        env['PYTHONPATH']=os.pathsep.join(resolved_paths)
    if checkpoint_dir is not None:
        checkpoint_path = Path(checkpoint_dir).resolve(strict=True)
        if not checkpoint_path.is_dir():
            raise ValueError("invalid_checkpoint_directory")
        env["GPU_CONTROL_CHECKPOINT_DIR"] = os.fspath(checkpoint_path)
    if input_checkpoint is not None:
        # Caller supplies a private, already checksum-verified input; this
        # path is distinct from the writable output/checkpoint directory.
        path = Path(input_checkpoint)
        if not path.is_absolute():
            raise ValueError("invalid_input_checkpoint")
        try:
            info = path.lstat()
        except OSError as exc:
            raise ValueError("invalid_input_checkpoint") from exc
        if not stat.S_ISREG(info.st_mode) or info.st_size < 1:
            raise ValueError("invalid_input_checkpoint")
        resolved = path.resolve(strict=True)
        if checkpoint_dir is not None and resolved.is_relative_to(checkpoint_path):
            raise ValueError("invalid_input_checkpoint")
        env["GPU_CONTROL_INPUT_CHECKPOINT"] = os.fspath(resolved)
    privilege_args = {}
    if drop_privileges:
        if os.name != "posix" or os.geteuid() != 0:
            raise ValueError("cannot_drop_workload_privileges")
        privilege_args = {"user": 10001, "group": 10001, "extra_groups": ()}
    with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          start_new_session=True, **privilege_args) as process:
        data = bytearray()
        def drain():
            while chunk := process.stdout.read(8192):
                remaining = output_limit + 1 - len(data)
                if remaining > 0:
                    data.extend(chunk[:remaining])
        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        deadline = time.monotonic() + runtime_seconds
        reason = None
        gpu_activity_seen = False
        stop, seen = threading.Event(), threading.Event()
        monitor = None
        try:
            if provider_gpu_env is not None:
                observer = threading.Thread(target=_observe_kaggle_sm, args=(process, stop, seen), daemon=True)
                try:
                    observer.start()
                    monitor = observer
                except RuntimeError:
                    pass
            while process.poll() is None:
                if cancelled():
                    reason = "cancelled"
                    break
                if time.monotonic() >= deadline:
                    reason = "timeout"
                    break
                if on_poll is not None:
                    try:
                        gpu_activity_seen = bool(on_poll()) or gpu_activity_seen
                    except Exception:
                        # Instrumentation errors never manufacture GPU evidence.
                        pass
                time.sleep(min(poll_interval, max(0, deadline - time.monotonic())))
        finally:
            stop.set()
            # Terminate the process group even when the leader exits: children
            # must not outlive the job and keep writing artifacts or consuming CPU.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        if monitor is not None:
            monitor.join(timeout=2.1)
            gpu_activity_seen = gpu_activity_seen or seen.is_set()
        reader.join(timeout=1)
    return {"state": reason or ("succeeded" if process.returncode == 0 else "failed"),
            "exit_code": process.returncode,
            # Ignore an incomplete trailing UTF-8 sequence at the byte cap.
            # Replacement characters can encode to more bytes than the slice,
            # violating the result-size contract in downstream persistence.
            "output": bytes(data[:output_limit]).decode("utf-8", errors="ignore"),
            "output_truncated": len(data) > output_limit,
            "gpu_activity_seen": gpu_activity_seen}
