from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import zipfile

import pytest

from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime.kaggle_backend import KaggleBackend
from kaggle_backend_test_support import (
    ScriptedRunner,
    SOURCE_SHA,
    command_result,
    kaggle_handle,
    kaggle_settings,
)


@pytest.mark.parametrize(
    ("exit_status", "steps", "valid"),
    [(0, 100, True), (False, 100, False), (0.0, 100, False), (0, 100.0, False)],
)
def test_capture_requires_exact_integer_exit_and_step_fields(
    tmp_path, exit_status, steps, valid,
):
    output = tmp_path / "run-1" / "output-v8" / "gpu-control-output"

    class OutputRunner(ScriptedRunner):
        def __call__(self, argv):
            self.calls.append(tuple(argv))
            response = self.responses.pop(0)
            if tuple(argv[1:3]) == ("kernels", "output"):
                output.mkdir(parents=True)
                raw = {
                    "status": "succeeded", "exit_status": exit_status, "source_sha": SOURCE_SHA,
                    "gpu_name": "Tesla T4", "elapsed_seconds": 12.5,
                    "steps": steps, "first_loss": 4.0, "final_loss": 2.0,
                    "checkpoint_sha256": "47320987f9a49d5b00119b960f247a956773f57543982b8bfcb6da5bb3afd9ef",
                    "evaluation": {"validation_loss": 2.25},
                }
                (output / "result.json").write_text(json.dumps(raw), encoding="utf-8")
                (output / "training-config.json").write_text("{}", encoding="utf-8")
                (output / "evaluation.json").write_text("{}", encoding="utf-8")
                (output / "checkpoint.pt").write_bytes(b"checkpoint")
            return response

    runner = OutputRunner([
        command_result({"status": "complete", "versionNumber": 8}),
        command_result(stdout="finished"),
        command_result(stdout="downloaded"),
    ])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner)

    if not valid:
        with pytest.raises(RuntimeError, match="does not match the registered workload"):
            backend.capture(kaggle_handle())
        return

    observation = backend.capture(kaggle_handle())

    assert observation.state == "succeeded"
    assert observation.result["gpu_used"] is True
    assert observation.result["device"] == "Tesla T4"
    assert observation.result["metrics"] == {
        "steps": 100, "first_loss": 4.0, "final_loss": 2.0,
        "validation_loss": 2.25,
    }
    assert observation.result["checksum"] == "47320987f9a49d5b00119b960f247a956773f57543982b8bfcb6da5bb3afd9ef"
    assert runner.calls[-1] == (
        "kaggle", "kernels", "output", "owner/orbitune-100-step/8",
        "-p", str(tmp_path / "run-1" / "output-v8"), "--force",
    )


def test_capture_publishes_a_deterministic_private_artifact_bundle(tmp_path):
    output = tmp_path / "run-1" / "output-v8" / "gpu-control-output"
    checkpoint_bytes = b"checkpoint"
    artifact_reference = {
        "artifact_repo_id": "owner/private-artifacts",
        "artifact_revision": "a" * 40,
        "artifact_path": "runs/run-1/orbitune-output.zip",
        "artifact_sha256": "b" * 64,
    }

    class RecordingArtifactStore:
        def __init__(self):
            self.calls = []

        def publish(self, path, **kwargs):
            self.calls.append((Path(path), kwargs))
            return artifact_reference

    class OutputRunner(ScriptedRunner):
        def __call__(self, argv):
            self.calls.append(tuple(argv))
            if argv[0] == sys.executable:
                return command_result({"status": "complete", "versionNumber": 8})
            if tuple(argv[1:3]) == ("kernels", "logs"):
                return command_result(stdout="finished")
            if tuple(argv[1:3]) == ("kernels", "output"):
                output.mkdir(parents=True)
                raw = {
                    "status": "succeeded", "exit_status": 0, "source_sha": SOURCE_SHA,
                    "gpu_name": "Tesla T4", "elapsed_seconds": 12.5, "steps": 100,
                    "first_loss": 4.0, "final_loss": 2.0,
                    "checkpoint_sha256": hashlib.sha256(checkpoint_bytes).hexdigest(),
                    "evaluation": {"validation_loss": 2.25},
                }
                (output / "result.json").write_text(json.dumps(raw), encoding="utf-8")
                (output / "training-config.json").write_text("{}", encoding="utf-8")
                (output / "evaluation.json").write_text("{}", encoding="utf-8")
                (output / "checkpoint.pt").write_bytes(checkpoint_bytes)
                return command_result(stdout="downloaded")
            raise AssertionError(f"unexpected Kaggle command: {argv}")

    store = RecordingArtifactStore()
    backend = KaggleBackend(
        kaggle_settings(tmp_path, hf_artifact_repositories=("owner/private-artifacts",)),
        runner=OutputRunner([]), artifact_store=store,
    )

    observation = backend.capture(kaggle_handle())

    assert observation.result["external_artifacts"] == [artifact_reference]
    assert store.calls[0][1] == {
        "repo_id": "owner/private-artifacts",
        "path_in_repo": "runs/run-1/orbitune-output.zip",
        "run_id": "run-1",
        "source_sha": SOURCE_SHA,
    }
    first_bundle = store.calls[0][0].read_bytes()
    backend.capture(kaggle_handle())
    assert store.calls[1][0].read_bytes() == first_bundle
    with zipfile.ZipFile(store.calls[0][0]) as archive:
        assert archive.namelist() == [
            "gpu-control-output/checkpoint.pt",
            "gpu-control-output/evaluation.json",
            "gpu-control-output/result.json",
            "gpu-control-output/training-config.json",
        ]
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist())
        assert archive.read("gpu-control-output/checkpoint.pt") == checkpoint_bytes
