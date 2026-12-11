"""CPU-only smoke check, run inside the unreleased RunPod candidate image."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import time

import runpod  # noqa: F401  # The pinned provider SDK must import in the image.
import isolated_runner
import serverless_handler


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
