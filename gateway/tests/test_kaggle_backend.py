from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

import pytest

from gpu_gateway.config import Settings
from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime import kaggle_backend, orbitune_workload
from gpu_gateway._provider_runtime.kaggle_backend import (
    KaggleBackend, KaggleCommandResult, KaggleQuotaError,
)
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


def result(payload=None, *, stdout="", returncode=0):
    if payload is not None:
        stdout = json.dumps(payload)
    return KaggleCommandResult(returncode=returncode, stdout=stdout, stderr="")


def run(tmp_path: Path):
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


def settings(tmp_path: Path, **overrides):
    return Settings(
        enable_kaggle=True,
        kaggle_api_token="kaggle-token",
        kaggle_username="owner",
        kaggle_staging_root=str(tmp_path),
        **overrides,
    )


def test_prepare_is_offline_and_binds_owned_kernel_and_source(tmp_path):
    runner = ScriptedRunner([])
    backend = KaggleBackend(settings(tmp_path), runner=runner)

    prepared = backend.prepare(run(tmp_path))

    assert runner.calls == []
    assert prepared["kernel"] == "owner/orbitune-100-step"
    assert prepared["source_sha"] == SOURCE_SHA
    metadata = json.loads((tmp_path / "run-1" / "kernel-metadata.json").read_text())
    assert metadata["id"] == "owner/orbitune-100-step"
    assert metadata["enable_gpu"] is True
    assert metadata["machine_shape"] == "NvidiaTeslaT4"
    assert "accelerator" not in metadata


def test_prepare_recomputes_staged_bundle_digest_and_rejects_tampering(tmp_path):
    submitted = run(tmp_path)
    (tmp_path / "run-1" / "train.py").write_text("print('tampered')\n", encoding="utf-8")
    backend = KaggleBackend(settings(tmp_path), runner=ScriptedRunner([]))

    with pytest.raises(ValueError, match="image digest"):
        backend.prepare(submitted)


def test_reconciliation_metadata_projection_covers_security_controls():
    approved = {
        "id": "owner/orbitune-100-step", "title": "orbitune-100-step",
        "code_file": "train.py", "language": "python", "kernel_type": "script",
        "machine_shape": "NvidiaTeslaT4", "is_private": True,
        "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "docker_image": "", "dataset_sources": [],
        "competition_sources": [], "kernel_sources": [], "model_sources": [],
    }
    remote = approved | {"is_private": "true", "enable_gpu": "true",
                         "enable_internet": "true"}

    approved_projection = KaggleBackend._metadata_projection(approved)
    remote_projection = KaggleBackend._metadata_projection(remote)

    assert approved_projection["enable_internet"] is False
    assert remote_projection["enable_internet"] is True
    assert remote_projection != approved_projection

    with pytest.raises(RuntimeError, match="custom image"):
        KaggleBackend._metadata_projection(approved | {"docker_image": "custom:latest"})


def test_start_checks_quota_and_persists_exact_new_version(tmp_path):
    runner = ScriptedRunner([
        result([{"resource": "GPU", "remaining": "1.00h"}]),
        result({"versionNumber": 7, "status": "complete"}),
        result(stdout="Kernel version 8 successfully pushed"),
        result({"versionNumber": 8, "status": "running"}),
    ])
    backend = KaggleBackend(settings(tmp_path), runner=runner)

    submitted = run(tmp_path)
    handle = backend.start(submitted)

    assert handle == {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "orbitune-100-step",
        "version": 8, "source_sha": SOURCE_SHA, "run_id": "run-1",
        "plan_fingerprint": "b" * 64, "image_digest": submitted["plan"]["image_digest"],
        "started_at": 1000, "runtime_seconds": 120,
    }
    bridge = str(Path(kaggle_backend.__file__).with_name("kaggle_bridge.py").resolve())
    assert runner.calls == [
        ("kaggle", "quota", "--format", "json"),
        (sys.executable, bridge, "latest", "owner/orbitune-100-step"),
        ("kaggle", "kernels", "push", "-p", str(tmp_path / "run-1"),
         "--accelerator", "NvidiaTeslaT4", "--timeout", "120"),
        (sys.executable, bridge, "status", "owner/orbitune-100-step/8"),
    ]


@pytest.mark.parametrize("quota", [None, 0, 119])
def test_start_fails_closed_when_gpu_quota_is_unknown_or_insufficient(tmp_path, quota):
    payload = {"gpu": {}} if quota is None else {"gpu": {"remainingSeconds": quota}}
    runner = ScriptedRunner([result(payload)])
    backend = KaggleBackend(settings(tmp_path), runner=runner)

    with pytest.raises(KaggleQuotaError):
        backend.start(run(tmp_path))

    assert all(call[1:3] != ("kernels", "push") for call in runner.calls)


def test_ambiguous_push_is_not_retried_and_reconcile_discovers_version(tmp_path):
    class ReconcileRunner(ScriptedRunner):
        def __call__(self, argv):
            self.calls.append(tuple(argv))
            response = self.responses.pop(0)
            if tuple(argv[1:3]) == ("kernels", "pull"):
                target = Path(argv[argv.index("-p") + 1])
                source = tmp_path / "run-1"
                shutil.copytree(source / "orbitune", target / "orbitune")
                shutil.copyfile(source / "train.py", target / "train.py")
                shutil.copyfile(source / "gpu-control-provenance.json",
                                target / "gpu-control-provenance.json")
                shutil.copyfile(source / "kernel-metadata.json",
                                target / "kernel-metadata.json")
            return response

    runner = ReconcileRunner([
        result([{"resource": "GPU", "remaining": "1.00h"}]),
        result({"versionNumber": 7, "status": "complete"}),
        result(stdout="connection closed", returncode=1),
        result({"versionNumber": 8, "status": "running"}),
        result(stdout="downloaded"),
    ])
    backend = KaggleBackend(settings(tmp_path), runner=runner)
    submitted = run(tmp_path)

    with pytest.raises(RuntimeError, match="outcome unknown"):
        backend.start(submitted)
    handle = backend.reconcile(submitted)

    assert handle["version"] == 8
    assert sum(call[1:3] == ("kernels", "push") for call in runner.calls) == 1
    assert sum(call[1:3] == ("kernels", "pull") for call in runner.calls) == 1


@pytest.mark.parametrize("runtime", [None, True, 0, 3601, "120"])
def test_start_rejects_invalid_runtime_before_provider_call(tmp_path, runtime):
    runner = ScriptedRunner([])
    backend = KaggleBackend(settings(tmp_path), runner=runner)
    submitted = run(tmp_path)
    submitted["plan"]["runtime_seconds"] = runtime

    with pytest.raises(ValueError, match="runtime limit"):
        backend.start(submitted)

    assert runner.calls == []


def test_logs_are_bounded_and_cancel_is_not_advertised(tmp_path):
    runner = ScriptedRunner([result(stdout="x" * 100)])
    backend = KaggleBackend(settings(tmp_path), runner=runner, max_output_bytes=16)
    handle = {"provider": "kaggle", "owner": "owner", "kernel_slug": "k", "version": 3,
              "source_sha": SOURCE_SHA}

    logs, truncated = backend.logs(handle)

    assert logs == "x" * 16
    assert truncated is True
    assert backend.capabilities()["cancellation_supported"] is False
    with pytest.raises(NotImplementedError):
        backend.cancel(handle)


def test_stalled_kernel_remains_nonterminal_and_blocks_replacement(tmp_path):
    runner = ScriptedRunner([result({"status": "running", "versionNumber": 8})])
    backend = KaggleBackend(settings(tmp_path), runner=runner, clock=lambda: 2021)
    handle = {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "orbitune-100-step",
        "version": 8, "source_sha": SOURCE_SHA, "run_id": "run-1",
        "plan_fingerprint": "b" * 64, "image_digest": "sha256:" + "c" * 64,
        "started_at": 1000, "runtime_seconds": 120,
    }

    observation = backend.inspect(handle)

    assert observation.state == "running"
    assert observation.result["lifecycle_condition"] == "provider_deadline_exceeded"
    assert observation.result["cleanup_state"] == "unconfirmed"
    assert observation.result["replacement_submission_allowed"] is False


def test_pre_runtime_handle_uses_conservative_legacy_deadline(tmp_path):
    runner = ScriptedRunner([result({"status": "running", "versionNumber": 8})])
    backend = KaggleBackend(settings(tmp_path), runner=runner, clock=lambda: 5501)
    handle = {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "orbitune-100-step",
        "version": 8, "source_sha": SOURCE_SHA, "run_id": "run-1",
        "plan_fingerprint": "b" * 64, "image_digest": "sha256:" + "c" * 64,
        "started_at": 1000,
    }

    observation = backend.inspect(handle)

    assert observation.state == "running"
    assert observation.result["deadline_at"] == 5500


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
        result({"status": "complete", "versionNumber": 8}),
        result(stdout="finished"),
        result(stdout="downloaded"),
    ])
    backend = KaggleBackend(settings(tmp_path), runner=runner)
    handle = {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "orbitune-100-step",
        "version": 8, "source_sha": SOURCE_SHA, "run_id": "run-1",
        "plan_fingerprint": "b" * 64, "image_digest": "sha256:" + "c" * 64,
        "started_at": 1000, "runtime_seconds": 120,
    }

    if not valid:
        with pytest.raises(RuntimeError, match="does not match the registered workload"):
            backend.capture(handle)
        return

    observation = backend.capture(handle)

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
                return result({"status": "complete", "versionNumber": 8})
            if tuple(argv[1:3]) == ("kernels", "logs"):
                return result(stdout="finished")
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
                return result(stdout="downloaded")
            raise AssertionError(f"unexpected Kaggle command: {argv}")

    store = RecordingArtifactStore()
    backend = KaggleBackend(
        settings(tmp_path, hf_artifact_repositories=("owner/private-artifacts",)),
        runner=OutputRunner([]), artifact_store=store,
    )
    handle = {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "orbitune-100-step",
        "version": 8, "source_sha": SOURCE_SHA, "run_id": "run-1",
        "plan_fingerprint": "b" * 64, "image_digest": "sha256:" + "c" * 64,
        "started_at": 1000, "runtime_seconds": 120,
    }

    observation = backend.capture(handle)

    assert observation.result["external_artifacts"] == [artifact_reference]
    assert store.calls[0][1] == {
        "repo_id": "owner/private-artifacts",
        "path_in_repo": "runs/run-1/orbitune-output.zip",
        "run_id": "run-1",
        "source_sha": SOURCE_SHA,
    }
    first_bundle = store.calls[0][0].read_bytes()
    backend.capture(handle)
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
