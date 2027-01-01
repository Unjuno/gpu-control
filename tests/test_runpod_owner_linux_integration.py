"""Exercise the real namespace launcher on a disposable Linux CI runner.

The CI-only /dev/nvidia nodes are fake null devices; this does not test CUDA,
RunPod, the provider's isolation, or any GPU execution.
"""

import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import zipfile

import pytest


pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("RUNPOD_NAMESPACE_INTEGRATION") != "1",
    reason="requires a disposable Linux runner with bubblewrap and fake GPU devices",
)

_MODULE = Path(__file__).parents[1] / "workloads/runpod-owner/isolated_runner.py"
sys.path.insert(0, str(_MODULE.parent))
_SPEC = importlib.util.spec_from_file_location("runpod_owner_namespace_integration", _MODULE)
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)


def test_namespace_hides_host_data_and_clears_ambient_credentials(tmp_path, monkeypatch):
    assert os.geteuid() == 0
    source, output, wheels = ((tmp_path / item).resolve() for item in ("source", "output", "wheelhouse"))
    source.mkdir()
    output.mkdir()
    wheels.mkdir()
    hidden = tmp_path / "host-only-secret"
    hidden.write_text("not accessible inside workload")
    script = source / "train.py"
    script.write_text(
        "import json, os, socket, sys, gc_fixture\n"
        "assert gc_fixture.VALUE == 123\n"
        "assert os.getuid() == os.geteuid() == 10001\n"
        "assert 'RUNPOD_API_KEY' not in os.environ\n"
        "assert not os.path.exists(sys.argv[1])\n"
        "assert set(name for _, name in socket.if_nameindex()) == {'lo'}\n"
        "assert os.environ['CUDA_VISIBLE_DEVICES'] == '0'\n"
        "try:\n"
        "  open('/workspace/train.py', 'a').close()\n"
        "except OSError:\n"
        "  pass\n"
        "else:\n"
        "  raise AssertionError('source is writable')\n"
        "with open('/output/marker.json', 'w') as f: json.dump({'sandbox': 'ok'}, f)\n"
        "print('namespace-fixture-ok')\n"
    )
    source.chmod(0o700)
    output.chmod(0o700)
    wheels.chmod(0o700)
    script.chmod(0o600)
    wheel = wheels / "gpu_control_fixture-1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("gc_fixture/__init__.py", "VALUE = 123\n")
        archive.writestr("gpu_control_fixture-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: gpu-control-fixture\nVersion: 1.0\n")
        archive.writestr("gpu_control_fixture-1.0.dist-info/WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        archive.writestr("gpu_control_fixture-1.0.dist-info/RECORD", "gc_fixture/__init__.py,,\ngpu_control_fixture-1.0.dist-info/METADATA,,\ngpu_control_fixture-1.0.dist-info/WHEEL,,\ngpu_control_fixture-1.0.dist-info/RECORD,,\n")
    wheel_hash = hashlib.sha256(wheel.read_bytes()).hexdigest()
    lock = source / "requirements.lock"
    lock.write_text(f"gpu-control-fixture==1.0 --hash=sha256:{wheel_hash}\n")
    lock_sha = hashlib.sha256(lock.read_bytes()).hexdigest()
    monkeypatch.setenv("RUNPOD_API_KEY", "host-only-test-sentinel")
    result = runner.run_isolated(source, output, wheels, "train.py", [str(hidden)], "requirements.lock", lock_sha, 15)
    assert result["state"] == "succeeded", result
    assert result["gpu_used"] is None
    assert "namespace-fixture-ok" in result["output"]
    assert "host-only-test-sentinel" not in result["output"]
    assert (output / "marker.json").read_text() == '{"sandbox": "ok"}'
    # A changed wheel must never reach the user entrypoint, even if its name
    # and the original lock are unchanged.
    (output / "marker.json").unlink()
    wheel.write_bytes(wheel.read_bytes() + b"tampered")
    rejected = runner.run_isolated(source, output, wheels, "train.py", [str(hidden)], "requirements.lock", lock_sha, 15)
    assert rejected["state"] == "failed"
    assert "OWNER_WORKLOAD_BOOTSTRAP_FAILED" in rejected["output"]
    assert not (output / "marker.json").exists()


def test_standalone_evaluation_starts_without_pip_in_the_same_network_namespace_policy(tmp_path, monkeypatch):
    source, output, wheels = [(tmp_path / name).resolve() for name in ("source", "output", "wheelhouse")]
    for path in (source, output, wheels):
        path.mkdir(mode=0o700)
    lock = source / runner.GENERATED_LOCK
    lock.parent.mkdir()
    lock.write_bytes(runner.NO_WHEELS)
    (source / "metrics.py").write_text(
        "import importlib.util, json, os, socket, sys\n"
        "assert sys.flags.no_site and importlib.util.find_spec('pip') is None\n"
        "assert os.getuid() == 10001 and 'RUNPOD_API_KEY' not in os.environ\n"
        "assert set(name for _, name in socket.if_nameindex()) == {'lo'}\n"
        "with open('/output/metrics.json', 'w') as f: json.dump({'score':sum(range(10))}, f)\n")
    monkeypatch.setenv("RUNPOD_API_KEY", "host-only-test-sentinel")
    result = runner.run_isolated(source, output, wheels, "metrics.py", [],
                                 runner.GENERATED_LOCK, hashlib.sha256(lock.read_bytes()).hexdigest(), 15)
    assert result["state"] == "succeeded" and result["gpu_used"] is None, result
    assert (output / "metrics.json").read_text() == '{"score": 45}'
