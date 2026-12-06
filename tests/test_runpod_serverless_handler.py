from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

MODULE_PATH = Path(__file__).parents[1] / "workloads" / "runpod-gpu-canary" / "serverless_handler.py"
SPEC = importlib.util.spec_from_file_location("runpod_serverless_handler", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def valid_input() -> dict:
    run_id = "1" * 32
    return {"input": {"schema_version": 1, "run_id": run_id, "plan_fingerprint": "2" * 64,
        "nonce": "3" * 64, "completion_key_b64": "A" * 43 + "=", "completion_key_id": "4" * 32,
        "source_sha": "5" * 40, "image_digest": "sha256:" + "6" * 64,
        "execution_name": f"gpu-control-{run_id[:12]}"}}


def test_handler_runs_only_the_fixed_workload(monkeypatch: pytest.MonkeyPatch) -> None:
    value = valid_input()
    monkeypatch.setenv("GPU_CONTROL_SOURCE_SHA", value["input"]["source_sha"])
    monkeypatch.setenv("GPU_CONTROL_IMAGE_DIGEST", value["input"]["image_digest"])
    captured = {}
    def fake_run(argv, **kwargs):
        captured.update(argv=argv, kwargs=kwargs)
        return SimpleNamespace(returncode=0, stdout="GPU_CONTROL_RESULT_JSON_V1:a\nGPU_CONTROL_COMPLETION_JSON_V3:b\n")
    monkeypatch.setattr(MODULE.subprocess, "run", fake_run)
    assert MODULE.handler(value)["lines"] == ["GPU_CONTROL_RESULT_JSON_V1:a", "GPU_CONTROL_COMPLETION_JSON_V3:b"]
    assert captured["argv"][0] == "/opt/gpu-control/run-registered-workload"
    assert captured["kwargs"]["timeout"] == 25
    assert "completion_key_b64" not in str(captured["argv"])
    child_env = captured["kwargs"]["env"]
    assert set(child_env) == {
        "PATH", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE",
        "GPU_CONTROL_COMPLETION_KEY_B64", "GPU_CONTROL_COMPLETION_KEY_ID",
        "GPU_CONTROL_IMAGE_DIGEST", "GPU_CONTROL_SOURCE_SHA",
        "GPU_CONTROL_EXECUTION_NAME",
    }
    assert child_env["GPU_CONTROL_COMPLETION_KEY_B64"] == value["input"][
        "completion_key_b64"
    ]
    assert "GPU_CONTROL_PLAN_FINGERPRINT" not in child_env
    assert "GPU_CONTROL_COMPLETION_NONCE" not in child_env


def test_signer_does_not_project_completion_material_into_gpu_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signer_path = MODULE_PATH.with_name("run_registered_workload.py")
    signer_spec = importlib.util.spec_from_file_location(
        "runpod_registered_workload", signer_path
    )
    assert signer_spec is not None and signer_spec.loader is not None
    signer = importlib.util.module_from_spec(signer_spec)
    signer_spec.loader.exec_module(signer)

    monkeypatch.setenv(
        "GPU_CONTROL_COMPLETION_KEY_B64",
        "eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHh4eHg=",
    )
    monkeypatch.setenv("GPU_CONTROL_COMPLETION_KEY_ID", "4" * 32)
    monkeypatch.setenv("GPU_CONTROL_IMAGE_DIGEST", "sha256:" + "6" * 64)
    monkeypatch.setenv("GPU_CONTROL_SOURCE_SHA", "5" * 40)
    monkeypatch.setenv("GPU_CONTROL_EXECUTION_NAME", "gpu-control-111111111111")
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-reach-user-process")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "must-not-reach-user-process")
    monkeypatch.setattr(
        signer.sys,
        "argv",
        [
            "run_registered_workload.py",
            "--plan-fingerprint",
            "2" * 64,
            "--nonce",
            "3" * 64,
        ],
    )
    captured = {}

    def fake_run(argv, **kwargs):
        captured.update(argv=argv, kwargs=kwargs)
        return SimpleNamespace(
            returncode=0,
            stdout='{"gpu_used":true,"device_count":1}',
            stderr="",
        )

    monkeypatch.setattr(signer.subprocess, "run", fake_run)
    assert signer.main() == 0

    child_env = captured["kwargs"]["env"]
    assert set(child_env) == {"PATH", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE"}
    assert "GPU_CONTROL_COMPLETION_KEY_B64" not in child_env
    assert "GPU_CONTROL_COMPLETION_KEY_ID" not in child_env
    assert "GITHUB_TOKEN" not in child_env
    assert "AWS_SECRET_ACCESS_KEY" not in child_env


def test_handler_rejects_unbound_or_extra_input(monkeypatch: pytest.MonkeyPatch) -> None:
    value = valid_input()
    monkeypatch.setenv("GPU_CONTROL_SOURCE_SHA", value["input"]["source_sha"])
    monkeypatch.setenv("GPU_CONTROL_IMAGE_DIGEST", value["input"]["image_digest"])
    value["input"]["extra"] = "command"
    with pytest.raises(ValueError, match="INVALID_REGISTERED_WORKLOAD_INPUT"):
        MODULE.handler(value)
