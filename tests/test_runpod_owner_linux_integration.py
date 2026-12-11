"""Exercise the real namespace launcher on a disposable Linux CI runner.

The CI-only /dev/nvidia nodes are fake null devices; this does not test CUDA,
RunPod, the provider's isolation, or any GPU execution.
"""

import importlib.util
import os
from pathlib import Path
import sys

import pytest


pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("RUNPOD_NAMESPACE_INTEGRATION") != "1",
    reason="requires a disposable Linux runner with bubblewrap and fake GPU devices",
)

_MODULE = Path(__file__).parents[1] / "workloads/runpod-owner/isolated_runner.py"
_SPEC = importlib.util.spec_from_file_location("runpod_owner_namespace_integration", _MODULE)
runner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runner)


def test_namespace_hides_host_data_and_clears_ambient_credentials(tmp_path, monkeypatch):
    assert os.geteuid() == 0
    source, output = (tmp_path / "source").resolve(), (tmp_path / "output").resolve()
    source.mkdir()
    output.mkdir()
    hidden = tmp_path / "host-only-secret"
    hidden.write_text("not accessible inside workload")
    script = source / "train.py"
    script.write_text(
        "import json, os, socket, sys\n"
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
    script.chmod(0o600)
    monkeypatch.setenv("RUNPOD_API_KEY", "host-only-test-sentinel")
    result = runner.run_isolated(source, output, "train.py", [str(hidden)], 15)
    assert result["state"] == "succeeded", result
    assert result["gpu_used"] is None
    assert "namespace-fixture-ok" in result["output"]
    assert "host-only-test-sentinel" not in result["output"]
    assert (output / "marker.json").read_text() == '{"sandbox": "ok"}'
