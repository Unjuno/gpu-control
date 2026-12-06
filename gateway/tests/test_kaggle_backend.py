from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys

import pytest

from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime import kaggle_backend
from gpu_gateway._provider_runtime.kaggle_backend import KaggleBackend, KaggleQuotaError
from kaggle_backend_test_support import (
    ScriptedRunner,
    SOURCE_SHA,
    command_result,
    kaggle_settings,
    registered_kaggle_run,
)


def test_prepare_is_offline_and_binds_owned_kernel_and_source(tmp_path):
    runner = ScriptedRunner([])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner)

    prepared = backend.prepare(registered_kaggle_run(tmp_path))

    assert runner.calls == []
    assert prepared["kernel"] == "owner/orbitune-100-step"
    assert prepared["source_sha"] == SOURCE_SHA
    metadata = json.loads((tmp_path / "run-1" / "kernel-metadata.json").read_text())
    assert metadata["id"] == "owner/orbitune-100-step"
    assert metadata["enable_gpu"] is True
    assert metadata["machine_shape"] == "NvidiaTeslaT4"
    assert "accelerator" not in metadata


def test_prepare_recomputes_staged_bundle_digest_and_rejects_tampering(tmp_path):
    submitted = registered_kaggle_run(tmp_path)
    (tmp_path / "run-1" / "train.py").write_text("print('tampered')\n", encoding="utf-8")
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=ScriptedRunner([]))

    with pytest.raises(ValueError, match="image digest"):
        backend.prepare(submitted)


@pytest.mark.parametrize("field, value, message", [
    ("provider", "runpod", "canonical owner/kernel slug"),
    ("provider_resource_id", "another-user/model", "owned by the configured account"),
    ("source_sha", "not-a-commit", "full source SHA"),
    ("gpu", "NvidiaH100", "free-GPU allowlist"),
])
def test_prepare_rejects_unregistered_kernel_identity_and_resources(
        tmp_path, field, value, message):
    submitted = registered_kaggle_run(tmp_path)
    submitted["plan"]["workload_manifest"][field] = value
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=ScriptedRunner([]))

    with pytest.raises(ValueError, match=message):
        backend.prepare(submitted)


def test_start_checks_quota_and_persists_exact_new_version(tmp_path):
    runner = ScriptedRunner([
        command_result([{"resource": "GPU", "remaining": "1.00h"}]),
        command_result({"versionNumber": 7, "status": "complete"}),
        command_result(stdout="Kernel version 8 successfully pushed"),
        command_result({"versionNumber": 8, "status": "running"}),
    ])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner)

    submitted = registered_kaggle_run(tmp_path)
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
    runner = ScriptedRunner([command_result(payload)])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner)

    with pytest.raises(KaggleQuotaError):
        backend.start(registered_kaggle_run(tmp_path))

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
        command_result([{"resource": "GPU", "remaining": "1.00h"}]),
        command_result({"versionNumber": 7, "status": "complete"}),
        command_result(stdout="connection closed", returncode=1),
        command_result({"versionNumber": 8, "status": "running"}),
        command_result(stdout="downloaded"),
    ])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner)
    submitted = registered_kaggle_run(tmp_path)

    with pytest.raises(RuntimeError, match="outcome unknown"):
        backend.start(submitted)
    handle = backend.reconcile(submitted)

    assert handle["version"] == 8
    assert sum(call[1:3] == ("kernels", "push") for call in runner.calls) == 1
    assert sum(call[1:3] == ("kernels", "pull") for call in runner.calls) == 1


@pytest.mark.parametrize("runtime", [None, True, 0, 3601, "120"])
def test_start_rejects_invalid_runtime_before_provider_call(tmp_path, runtime):
    runner = ScriptedRunner([])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner)
    submitted = registered_kaggle_run(tmp_path)
    submitted["plan"]["runtime_seconds"] = runtime

    with pytest.raises(ValueError, match="runtime limit"):
        backend.start(submitted)

    assert runner.calls == []


def test_logs_are_bounded_and_cancel_is_not_advertised(tmp_path):
    runner = ScriptedRunner([command_result(stdout="x" * 100)])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner, max_output_bytes=16)
    handle = {"provider": "kaggle", "owner": "owner", "kernel_slug": "k", "version": 3,
              "source_sha": SOURCE_SHA}

    logs, truncated = backend.logs(handle)

    assert logs == "x" * 16
    assert truncated is True
    assert backend.capabilities()["cancellation_supported"] is False
    with pytest.raises(NotImplementedError):
        backend.cancel(handle)


def test_stalled_kernel_remains_nonterminal_and_blocks_replacement(tmp_path):
    runner = ScriptedRunner([command_result({"status": "running", "versionNumber": 8})])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner, clock=lambda: 2021)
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
    runner = ScriptedRunner([command_result({"status": "running", "versionNumber": 8})])
    backend = KaggleBackend(kaggle_settings(tmp_path), runner=runner, clock=lambda: 5501)
    handle = {
        "provider": "kaggle", "owner": "owner", "kernel_slug": "orbitune-100-step",
        "version": 8, "source_sha": SOURCE_SHA, "run_id": "run-1",
        "plan_fingerprint": "b" * 64, "image_digest": "sha256:" + "c" * 64,
        "started_at": 1000,
    }

    observation = backend.inspect(handle)

    assert observation.state == "running"
    assert observation.result["deadline_at"] == 5500
