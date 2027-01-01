"""Run a verified, staged entrypoint with a dedicated tensor broker on Linux.

Only call in an externally resource-limited, disposable evaluation worker.
Source must already be checked and privately staged without links or secrets.
The parent never loads the repository or deserializes a checkpoint.
"""
import os
import selectors
import struct
import subprocess
import sys
import time
from pathlib import Path

from tensor_broker import HEADER, MAX_VALUES, TensorBroker

_CHILD = """
import json, math, os, pathlib, struct, sys, zlib
base, source, scratch, entry, *args = sys.argv[1:]
sys.path.insert(0,base)
from child_policy import restrict_child
import socket, tensor_client
sys.path.remove(base)
restrict_child(source,scratch)
sys.path.insert(0,source)
inputs=pathlib.Path(source)/'.hf-runtime'
if inputs.is_dir():
    sys.path.extend(str(w) for w in sorted(inputs.glob('*.whl')))
    if (inputs/'checkpoint.pt').is_file():
        os.environ['GPU_CONTROL_INPUT_CHECKPOINT']=str(inputs/'checkpoint.pt')
os.environ['GPU_CONTROL_CHECKPOINT_DIR']=scratch
sys.argv=[entry,*args]
sys.dont_write_bytecode=True
namespace={'__name__':'__main__','__file__':entry}
with open(entry,'rb') as f:
    code=compile(f.read(),entry,'exec')
exec(code,namespace)
"""


def _transfer(pipe, deadline, *, data=None, size=None, allow_eof=False):
    reading = data is None
    buf = bytearray(size) if reading else data
    view = memoryview(buf)
    with selectors.DefaultSelector() as poll:
        poll.register(pipe, selectors.EVENT_READ if reading else selectors.EVENT_WRITE)
        while view:
            left = deadline - time.monotonic()
            if left <= 0 or not poll.select(left):
                raise TimeoutError('evaluation_expired')
            if reading:
                chunk = os.read(pipe.fileno(), min(len(view), 65536))
                if not chunk:
                    if allow_eof and len(view) == size:
                        return None
                    raise EOFError('truncated_request')
                view[:len(chunk)] = chunk
                view = view[len(chunk):]
            else:
                view = view[os.write(pipe.fileno(), view[:4096]):]
    return bytes(buf) if reading else None


def _serve(child, broker):
    try:
        for stream in (child.stdin, child.stdout):
            os.set_blocking(stream.fileno(), False)
        while True:
            header = _transfer(child.stdout, broker.deadline, size=4, allow_eof=True)
            if header is None:
                break
            size, = struct.unpack('>I', header)
            if not HEADER.size <= size <= HEADER.size + 4 * MAX_VALUES:
                raise ValueError('invalid_frame')
            result = broker.apply(_transfer(child.stdout, broker.deadline, size=size))
            _transfer(child.stdin, broker.deadline, data=struct.pack('>I', len(result)) + result)
        rc = child.wait(timeout=max(0, broker.deadline - time.monotonic()))
        if rc or time.monotonic() >= broker.deadline:
            raise RuntimeError('evaluation_failed')
        return {'commands': broker.count, 'synchronized_cuda_matmuls': broker.cuda_matmuls}
    finally:
        broker.close()
        if child.poll() is None:
            child.kill()
        child.wait()
        child.stdin.close()
        child.stdout.close()


def _launch(broker, source, scratch, entrypoint, arguments):
    try:
        root = Path(source).resolve(strict=True)
        work = Path(scratch).resolve(strict=True)
        if (not isinstance(entrypoint, str) or not entrypoint.endswith('.py') or
                Path(entrypoint).is_absolute() or '..' in Path(entrypoint).parts or
                not isinstance(arguments, list) or not all(isinstance(v, str) for v in arguments)):
            raise ValueError('invalid_entrypoint')
        entry = root / entrypoint
        if not entry.is_file() or entry.resolve(strict=True) != entry or entry.stat().st_size > 1024**2:
            raise ValueError('invalid_entrypoint')
        if time.monotonic() >= broker.deadline:
            raise TimeoutError('evaluation_expired')
        child = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-c', _CHILD,
                                  str(Path(__file__).resolve().parent), str(root), str(work), str(entry), *arguments],
                                 cwd=work, env={}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, close_fds=True, bufsize=0)
    except Exception:
        broker.close()
        raise
    return _serve(child, broker)


def evaluate(source, scratch, entrypoint, arguments, *, deadline):
    result = _launch(TensorBroker(deadline=deadline), source, scratch, entrypoint, arguments)
    if result['synchronized_cuda_matmuls'] < 1:
        raise RuntimeError('gpu_operation_unverified')
    return result
