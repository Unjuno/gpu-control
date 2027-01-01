"""One disposable, credential-free tensor evaluation and its restricted child.

The parent owns CUDA. Only framed, bounded tensor operations cross the two
pipes. The child gets a private filesystem, no devices, capabilities, process
creation, network or arbitrary file creation. Never retry using native Python.
"""
import ctypes as c
import errno
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

# The launcher uses -I -S. Only the fixed image directory is trusted.
_BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(_BASE))
from tensor_worker import _serve, _transfer
from cuda_tensor_broker import CudaBroker

_UID = 10001


def _stage(source, jail):
    # Staging already verified the bundle hash. Recheck every entry before
    # copying into a fresh root with no links to any worker files.
    workspace, output = jail / "workspace", jail / "output"
    workspace.mkdir()
    output.mkdir()
    total = files = 0
    for item in source.rglob("*"):
        dest = workspace / item.relative_to(source)
        info = item.lstat()
        if stat.S_ISDIR(info.st_mode):
            dest.mkdir()
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            total += info.st_size
            files += 1
            if files > 10000 or total > 64 * 1024**2:
                raise ValueError("invalid_source")
            with item.open("rb") as src, dest.open("xb") as dst:
                dst.write(src.read())
            dest.chmod(0o444)
        else:
            raise ValueError("invalid_source")
    slot = output / "metrics.json"
    slot.touch(mode=0o600, exist_ok=False)
    os.chown(slot, _UID, _UID)
    for directory, _, _ in os.walk(jail, topdown=False):
        Path(directory).chmod(0o555)
    return slot


def _child(jail, entrypoint):
    # Preload trusted standard-library modules before closing the filesystem.
    import array, collections, itertools, json, math, random, resource, statistics, struct, zlib  # noqa: F401
    import socket, tensor_client  # noqa: F401
    from child_policy import _limit_resources, _syscalls
    libc = c.CDLL(None, use_errno=True)
    seccomp = c.CDLL("libseccomp.so.2")
    if (sys.platform != "linux" or os.uname().machine != "x86_64" or os.geteuid() != 0 or
            os.listdir("/proc/self/task") != [str(os.getpid())] or
            not all(stat.S_ISFIFO(os.fstat(i).st_mode) for i in (0, 1)) or
            not stat.S_ISCHR(os.fstat(2).st_mode)):
        raise RuntimeError("invalid_launch_context")
    if libc.prctl(38, 1, 0, 0, 0):  # no_new_privs
        raise RuntimeError("child_privileges")
    _limit_resources()
    resource.setrlimit(resource.RLIMIT_FSIZE, (8192, 8192))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    for name in os.listdir("/proc/self/fd"):
        if int(name) > 2:
            try:
                os.close(int(name))
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
    os.chroot(jail)
    os.chdir("/workspace")
    os.setgroups([])
    os.setresgid(_UID, _UID, _UID)
    os.setresuid(_UID, _UID, _UID)
    if (os.getresuid() != (_UID,) * 3 or os.getresgid() != (_UID,) * 3 or os.getgroups() or
            libc.prctl(4, 0, 0, 0, 0) or libc.prctl(39, 0, 0, 0, 0) != 1):
        raise RuntimeError("child_privileges")
    os.environ.clear()
    os.environ["GPU_CONTROL_CHECKPOINT_DIR"] = "/output"
    os.umask(0o077)
    entry = Path("/workspace") / entrypoint
    sys.path[:] = [str(entry.parent), "/workspace"]
    sys.argv = [str(entry)]
    _syscalls(seccomp)
    if os.write(1, b"GC01") != 4:
        raise RuntimeError("broker_unavailable")
    # Neither the entrypoint nor repository imports are opened before this point.
    with entry.open("rb") as stream:
        code = compile(stream.read(), str(entry), "exec")
    exec(code, {"__name__": "__main__", "__file__": str(entry)})


def _launch(jail, entrypoint, deadline):
    child = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(_BASE / "runpod_tensor.py"),
                              "child", str(jail), entrypoint],
                             cwd="/", env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, close_fds=True, bufsize=0)
    try:
        if _transfer(child.stdout, min(deadline, time.monotonic() + 8), size=4) != b"GC01":
            raise RuntimeError("sandbox_init_failed")
        return child
    except Exception:
        child.kill()
        child.wait()
        child.stdin.close()
        child.stdout.close()
        raise


def evaluate(source, output, entrypoint, seconds):
    deadline = time.monotonic() + seconds
    phase = "tensor_stage"
    try:
        if (os.geteuid() != 0 or not 1 <= seconds <= 3000 or not entrypoint.endswith("_tensor.py")
                or Path(entrypoint).is_absolute() or ".." in Path(entrypoint).parts
                or (source / entrypoint).resolve(strict=True) != source / entrypoint
                or not (source / entrypoint).is_file() or (source / entrypoint).stat().st_size > 1024**2
                or any(output.iterdir())):
            raise ValueError("invalid_evaluation")
        with tempfile.TemporaryDirectory(dir=source.parent) as outer:
            jail = Path(outer) / "root"
            jail.mkdir()
            slot = _stage(source, jail)
            phase = "tensor_cuda_init"
            broker = CudaBroker(deadline)
            phase = "tensor_child_launch"
            try:
                child = _launch(jail, entrypoint, deadline)
            except Exception:
                broker.close()
                raise
            phase = "tensor_protocol"
            result = _serve(child, broker)
            phase = "tensor_evidence"
            count = result["synchronized_cuda_matmuls"]
            if not 1 <= count <= 2048 or time.monotonic() >= deadline:
                raise ValueError("gpu_operation_unverified")
            phase = "tensor_metrics"
            info = slot.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 1 <= info.st_size <= 8192
                    or info.st_uid != _UID):
                raise ValueError("invalid_metrics")
            with (output / "metrics.json").open("xb") as target:
                target.write(slot.read_bytes())
        # This stdout is exclusive to the trusted supervisor. Child stdout
        # terminates at the binary request parser, not this pipe.
        print(f"tensor_matmuls={count}", flush=True)
        return 0
    except Exception:
        print(phase, flush=True)
        return 1


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "child":
        _child(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 6 and sys.argv[1] == "serve":
        raise SystemExit(evaluate(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], int(sys.argv[5])))
    else:
        raise SystemExit(2)
