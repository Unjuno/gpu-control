from __future__ import annotations

import json
from pathlib import Path

from gpu_gateway.config import Settings
from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime.kaggle_backend import KaggleCommandResult
from gpu_gateway._provider_runtime.orbitune_workload import staged_bundle_digest


SOURCE_SHA = "a" * 40


class ScriptedRunner:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, argv):
        self.calls.append(tuple(argv))
        if not self.responses:
            raise AssertionError(f"unexpected Kaggle command: {argv}")
        return self.responses.pop(0)


def command_result(payload=None, *, stdout="", returncode=0):
    if payload is not None:
        stdout = json.dumps(payload)
    return KaggleCommandResult(returncode=returncode, stdout=stdout, stderr="")


def registered_kaggle_run(tmp_path: Path):
    stage = tmp_path / "run-1"
    stage.mkdir()
    (stage / "train.py").write_text("print('registered workload')\n", encoding="utf-8")
    (stage / "orbitune").mkdir()
    (stage / "orbitune" / "__init__.py").write_text("", encoding="utf-8")
    image_digest = staged_bundle_digest(stage)
    (stage / "gpu-control-provenance.json").write_text(json.dumps({
        "source_sha": SOURCE_SHA, "image_digest": image_digest,
    }), encoding="utf-8")
    return {
        "id": "run-1",
        "fingerprint": "b" * 64,
        "started_at": 1000,
        "plan": {
            "runtime_seconds": 120,
            "image_digest": image_digest,
            "workload_manifest": {
                "provider": "kaggle",
                "provider_resource_id": "owner/orbitune-100-step",
                "source_sha": SOURCE_SHA,
                "gpu": "NvidiaTeslaT4",
                "image_digest": image_digest,
            },
        },
    }


def kaggle_settings(tmp_path: Path, **overrides):
    return Settings(
        enable_kaggle=True,
        kaggle_api_token="kaggle-token",
        kaggle_username="owner",
        kaggle_staging_root=str(tmp_path),
        **overrides,
    )


def kaggle_handle(*, runtime_seconds=120):
    handle = {
        "provider": "kaggle",
        "owner": "owner",
        "kernel_slug": "orbitune-100-step",
        "version": 8,
        "source_sha": SOURCE_SHA,
        "run_id": "run-1",
        "plan_fingerprint": "b" * 64,
        "image_digest": "sha256:" + "c" * 64,
        "started_at": 1000,
    }
    if runtime_seconds is not None:
        handle["runtime_seconds"] = runtime_seconds
    return handle
