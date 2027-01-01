"""Offline protocol and kernel math tests. Never report these as GPU usage."""
import ctypes as c
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "workloads/runpod-owner"
sys.path.insert(0, str(ROOT / "workloads/hf-owner"))
sys.path.insert(0, str(WORKER))
import cuda_tensor_broker as cuda
import isolated_runner as runner


@pytest.fixture
def cpu(tmp_path, monkeypatch):
    """Compile the exact math on a test CPU and exercise all shape checks."""
    if not shutil.which("c++"):
        pytest.skip("requires C++ for the offline kernel fixture")
    source = tmp_path / "kernel.cpp"
    source.write_text("""
#include <cmath>
#define __global__
struct Index { unsigned x; };
static Index blockIdx = {0}, blockDim = {256}, threadIdx = {0};
#include "tensor_kernels.cu"
extern "C" void apply(unsigned op, unsigned rows, unsigned cols, unsigned inner,
                      unsigned other, const float *a, const float *b, float *out) {
    unsigned count = (op == 5 || op == 10) ? rows : rows * cols;
    for (unsigned i = 0; i < count + 2; ++i) {
        blockIdx.x = i / 256;
        threadIdx.x = i % 256;
        tensor(op, rows, cols, inner, other, a, b, out);
    }
}
""")
    lib = tmp_path / "kernel.so"
    subprocess.run(["c++", "-std=c++17", "-I", str(WORKER), "-fPIC", "-shared",
                    str(source), "-o", str(lib)], check=True)
    apply = c.CDLL(str(lib)).apply
    apply.restype = None
    apply.argtypes = [c.c_uint]*5 + [c.POINTER(c.c_float)]*3

    class FixtureDevice:
        def compute(self, op, shape, x, y, payload):
            buf = (c.c_float * (shape[0] * shape[1]))()
            if op == 1:
                return type(buf).from_buffer_copy(payload)
            apply(op, *shape, x[0][1], y[0][0] if y else 0, x[1], y[1] if y else None, buf)
            return buf

        def read(self, ptr, n):
            assert len(ptr) == n
            return bytes(ptr)

        def free(self, ptr):
            pass

        def close(self):
            pass

    monkeypatch.setattr(cuda, "Device", FixtureDevice)
    broker = cuda.CudaBroker(time.monotonic() + 15)
    import tensor_client

    def request(op, a, b=0, payload=b""):
        reply = broker.apply(cuda.HEADER.pack(op, a, b) + payload)
        return reply if op in (7, 8) else tensor_client.Tensor(struct.unpack(">I", reply)[0])

    monkeypatch.setattr(tensor_client, "_request", request)
    return broker, tensor_client


def test_exact_owner_script_and_all_rows(cpu, monkeypatch, tmp_path):
    broker, _ = cpu
    monkeypatch.setenv("GPU_CONTROL_CHECKPOINT_DIR", str(tmp_path))
    runpy.run_path(str(ROOT / "examples/owner_mlp_tensor.py"), run_name="__main__")
    assert json.loads((tmp_path / "metrics.json").read_text()) == {
        "rows": 256, "score_sum": 13112, "positive": 166, "minimum": -353, "maximum": 487}
    assert broker.cuda_matmuls == 2 and not broker.tensors and broker.resident == 0


def test_tensor_protocol_math_and_failure_bounds(cpu):
    broker, client = cpu
    x = client.matrix(2, 3, struct.pack("<6f", 1, 2, 3, 4, 5, 6))
    values = lambda t: struct.unpack("<6f", t.read())
    assert values(x.transpose()) == (1, 4, 2, 5, 3, 6)
    assert values(x*x) == (1, 4, 9, 16, 25, 36)
    assert values(x+x) == (2, 4, 6, 8, 10, 12)
    assert values(x.softmax()) == pytest.approx([0.09003057, 0.24472847, 0.66524096]*2, abs=1e-6)
    assert values(x.layer_norm()) == pytest.approx([-1.224736, 0, 1.224736]*2, abs=1e-6)
    assert values(x.gelu())[0] == pytest.approx(0.8413447)
    assert values(x.silu())[0] == pytest.approx(0.7310586)
    with pytest.raises(ValueError, match="incompatible_product"):
        x @ x
    with pytest.raises(ValueError, match="invalid_broadcast"):
        x + x.transpose()
    with pytest.raises(ValueError):
        client.matrix(2, 3, bytes(4))
    x.release()
    with pytest.raises(ValueError):
        x.read()
    assert broker.cuda_matmuls == 0
    broker.count = cuda.MAX_COMMANDS
    with pytest.raises(RuntimeError):
        broker.apply(cuda.HEADER.pack(1, 1, 1)+bytes(4))


def test_kernel_or_sync_error_never_counts_as_a_product(cpu, monkeypatch):
    broker, client = cpu
    x = client.matrix(1, 1, bytes(4))

    def fault(*args):
        raise RuntimeError("device_failure")

    monkeypatch.setattr(broker.device, "compute", fault)
    with pytest.raises(RuntimeError):
        x @ x
    assert broker.cuda_matmuls == 0 and len(broker.tensors) == 1


def test_driver_load_requires_one_visible_device(monkeypatch):
    monkeypatch.setattr(c, "CDLL", lambda path: SimpleNamespace(
        cuInit=lambda _: 0, cuDeviceGetCount=lambda ptr: 0))
    with pytest.raises(RuntimeError, match="expected_one_device"):
        cuda.Device()


def test_missing_driver_never_uses_cpu(monkeypatch):
    def missing(path):
        assert path == "libcuda.so.1"
        raise OSError("unavailable")
    monkeypatch.setattr(c, "CDLL", missing)
    with pytest.raises(OSError):
        cuda.CudaBroker(time.monotonic()+5)


def test_untrusted_stdout_never_creates_a_gpu_receipt(monkeypatch, tmp_path):
    if not hasattr(runner.os, "waitid"):
        pytest.skip("requires Linux waitid")
    command = [sys.executable, "-I", "-S", "-c", "print('tensor_matmuls=9')"]
    monkeypatch.setattr(runner, "build_sandbox_command", lambda *_: command)
    result = runner.run_isolated(tmp_path, tmp_path, tmp_path, "test.py", [], runner.GENERATED_LOCK,
                                 hashlib.sha256(runner.NO_WHEELS).hexdigest(), 2)
    assert "synchronized_cuda_matmuls" not in result and result["gpu_used"] is None
