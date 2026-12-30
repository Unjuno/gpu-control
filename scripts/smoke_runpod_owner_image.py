"""CPU-only smoke check, run inside the unreleased RunPod candidate image."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import time
from unittest.mock import patch

import runpod  # noqa: F401  # The pinned provider SDK must import in the image.
import isolated_runner
import serverless_handler
import runpod_tensor
from cuda_tensor_broker import CudaBroker


assert sys.version_info[:2] == (3, 12)
bootstrap = Path("/opt/gpu-control/owner_bootstrap.py")
assert bootstrap.is_file() and not bootstrap.is_symlink()
assert bootstrap.stat().st_uid == os.geteuid()
assert stat.S_IMODE(bootstrap.stat().st_mode) & 0o022 == 0
assert isolated_runner._BOOTSTRAP == bootstrap
assert Path("/usr/bin/bwrap").is_file()

image = "sha256:" + "a" * 64
os.environ["GPU_CONTROL_IMAGE_DIGEST"] = image
plan = {
    "schema_version": 1, "run_id": "b" * 32, "owner_binding_sha256": "c" * 64,
    "repository": "Unjuno/example", "commit": "d" * 40, "source_sha256": "e" * 64,
    "manifest_sha256": "f" * 64, "dependencies_lock": "requirements.lock", "lock_sha256": "1" * 64,
    "wheelhouse_sha256": "2" * 64, "entrypoint": "train.py", "arguments": [],
    "outputs": ["metrics.json", "checkpoint/model.bin"], "gpu": "T4", "runtime_seconds": 60,
    "max_cost_microusd": 100000, "image_digest": image, "expires_at": int(time.time()) + 60,
}
fingerprint = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"),
    ensure_ascii=False).encode()).hexdigest()
job = {"input": {"plan": plan, "plan_fingerprint": fingerprint, "source_base64": "", "wheelhouse_base64": ""}}
result = asyncio.run(serverless_handler.OwnerWorker().handler(job))
assert result == {"state": "blocked", "reason": "RUNPOD_EXECUTION_CLAIM_UNAVAILABLE"}
print("RunPod candidate image imports and refuses an unconfigured execution; GPU not tested.")


class FixtureDevice:
    """CPU-only double for a single 1x1 product with a known result."""
    def compute(self, op, shape, x, y, payload):
        assert shape == (1, 1)
        if op == 1:
            return struct.unpack("<f", payload)[0]
        assert op == 2 and not payload
        return x[1] * y[1]

    def read(self, address, n):
        assert n == 1
        return struct.pack("<f", address)

    def close(self):
        pass


for arch in ("75", "86", "89"):
    assert Path(f"/opt/gpu-control/kernels/sm_{arch}.cubin").read_bytes().startswith(b"\x7fELF")

# Exercise the real uid drop, filesystem, syscall policy and framed pipes in
# an ordinary CPU-only container. No privileged flags, devices or real keys.
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    src, jail = root / "source", root / "jail"
    src.mkdir()
    jail.mkdir()
    (root / "private").write_text("fixture")
    (src / "sibling.py").write_text("K = 3")
    entry = "image_tensor.py"
    (src / entry).write_text("""
import json, os, socket, struct, sys
from pathlib import Path
from tensor_client import matrix
from sibling import K
assert os.getuid() == os.geteuid() == os.getgid() == 10001
assert sys.flags.isolated and sys.flags.no_site
assert set(os.environ) == {"GPU_CONTROL_CHECKPOINT_DIR"}
assert set(os.listdir('/')) == {"output", "workspace"}
assert not os.path.exists('/proc') and not os.path.exists('/dev')
for operation in (socket.socket, lambda: os.setsid(), lambda: os.open(__file__, os.O_WRONLY),
                  lambda: open('/output/extra', 'w'), lambda: os.setuid(0)):
    try:
        operation()
    except OSError:
        pass
    else:
        raise AssertionError("child boundary missing")
x = matrix(1, 1, struct.pack('<f', K))
score = struct.unpack('<f', (x @ x).read())[0]
Path('/output/metrics.json').write_text(json.dumps({'score': score}))
""")
    slot = runpod_tensor._stage(src, jail)
    with patch("cuda_tensor_broker.Device", FixtureDevice):
        broker = CudaBroker(time.monotonic() + 10)
        child = runpod_tensor._launch(jail, entry, broker.deadline)
        receipt = runpod_tensor._serve(child, broker)
    assert receipt == {"commands": 3, "synchronized_cuda_matmuls": 1}
    assert json.loads(slot.read_text()) == {"score": 9.0}
    assert (root / "private").read_text() == "fixture"
    assert child.returncode == 0
print("Tensor child isolation and protocol passed with a CPU fixture. No GPU allocation.")
