"""Provider observation, cleanup, cancellation, and artifact behavior tests."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from _provider_adapter_test_support import FakeBackend
from test_provider_adapter_builders import prepared, submission
from provider_adapter_contract import AdapterError, HF_WORKLOAD
from provider_adapter_core import ProviderAdapter, adapter_exception_response


def test_terminal_observation_requires_cleanup_and_kaggle_cancel_is_blocked():
    backend = FakeBackend("kaggle")
    adapter = ProviderAdapter(backend, None, clock=lambda: 1000)
    value = prepared()
    args = submission(value)
    submitted = adapter.submit("owner-1", args)
    handle = submitted["machine_state"]["provider_handle"]
    observed = adapter.observe("experiment_status", {"run_id": args["run_id"], "provider_handle": handle})
    assert observed["machine_state"]["state"] == "succeeded"
    assert observed["machine_state"]["result"]["cleanup_state"] == "confirmed"
    cancelled = adapter.observe("experiment_cancel", {"run_id": args["run_id"], "provider_handle": handle})
    assert cancelled["blocking_reason"] == "CANCELLATION_UNSUPPORTED"


@pytest.mark.parametrize("provider", ["kaggle", "huggingface_space"])
def test_candidate_backends_accept_only_matching_succeeded_observations(provider):
    from provider_runtime.contracts import Observation
    from provider_runtime.kaggle_backend import KaggleBackend
    from provider_runtime.huggingface_space_backend import (
        HuggingFaceSpaceBackend, space_contract_digest,
    )

    source_sha = "a" * 40
    if provider == "kaggle":
        backend = object.__new__(KaggleBackend)
        backend.settings = SimpleNamespace(kaggle_username="owner")
        run = {"plan": {"workload_manifest": {
            "provider": "kaggle", "provider_resource_id": "owner/kernel",
            "source_sha": source_sha, "gpu": "NvidiaTeslaT4",
        }}}
        result = {"provider": "kaggle", "source_sha": source_sha,
            "gpu_used": True, "exit_code": 0, "checksum": "checkpoint"}
    else:
        backend = object.__new__(HuggingFaceSpaceBackend)
        space_id, revision = "Unjuno/orbitune-zero-gpu", "b" * 40
        artifact_repository = "Unjuno/gpu-control-orbitune-artifacts"
        backend.settings = SimpleNamespace(
            hf_space_allowlist={space_id}, hf_artifact_repositories={artifact_repository},
        )
        run = {"id": "c" * 32, "fingerprint": "d" * 64, "started_at": 100,
            "plan": {"workload_manifest": {
                "provider": "huggingface_space", "provider_resource_id": space_id,
                "source_sha": source_sha, "source_revision": revision,
                "image_digest": space_contract_digest(space_id, revision),
            }, "parameters": {
                "artifact_repo_id": artifact_repository,
                "artifact_revision": "e" * 40,
                "artifact_path": f"runs/{'c' * 32}/orbitune-output.zip",
                "artifact_sha256": "f" * 64,
            }, "runtime_seconds": 30}}
        result = {"provider": "huggingface_space", "source_sha": source_sha,
            "gpu_used": True, "exit_code": 0}

    assert backend.validate_candidate_observation(run, Observation("succeeded", result))
    for state in ("running", "failed", "cancelled"):
        assert not backend.validate_candidate_observation(run, Observation(state, result))


def test_kaggle_candidate_validation_keeps_its_checksum_requirement():
    from provider_runtime.contracts import Observation
    from provider_runtime.kaggle_backend import KaggleBackend

    backend = object.__new__(KaggleBackend)
    backend.settings = SimpleNamespace(kaggle_username="owner")
    run = {"plan": {"workload_manifest": {
        "provider": "kaggle", "provider_resource_id": "owner/kernel",
        "source_sha": "a" * 40, "gpu": "NvidiaTeslaT4",
    }}}
    result = {"provider": "kaggle", "source_sha": "a" * 40,
        "gpu_used": True, "exit_code": 0}
    assert not backend.validate_candidate_observation(run, Observation("succeeded", result))


def test_huggingface_zerogpu_cancel_is_blocked_without_calling_the_provider():
    backend = FakeBackend("huggingface_space")
    adapter = ProviderAdapter(FakeBackend("kaggle"), backend, clock=lambda: 1000)
    parameters = {
        "artifact_repo_id": "Unjuno/gpu-control-orbitune-artifacts",
        "artifact_revision": "b" * 40,
        "artifact_path": f"runs/{'c' * 32}/orbitune-output.zip",
        "artifact_sha256": "d" * 64,
    }
    value = prepared(HF_WORKLOAD, parameters, 30)
    args = submission(value)
    submitted = adapter.submit("owner-1", args)
    handle = submitted["machine_state"]["provider_handle"]

    cancelled = adapter.observe("experiment_cancel", {
        "run_id": args["run_id"], "provider_handle": handle,
    })

    assert cancelled["blocking_reason"] == "CANCELLATION_UNSUPPORTED"
    assert cancelled["machine_state"]["state"] == "running"
    assert backend.cancelled == 0


def test_huggingface_durable_completion_receipt_uses_existing_result_normalizer_without_space_poll():
    from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend

    backend = object.__new__(HuggingFaceSpaceBackend)
    backend.settings = SimpleNamespace(hf_space_allowlist={"Unjuno/orbitune-zero-gpu"})
    request_id = f"{'a' * 32}-{'b' * 12}"
    receipt = {"request_id": request_id, "state": "succeeded", "result": {
        "score": 1.25, "device": "NVIDIA T4", "gpu_used": True, "exit_code": 0,
        "checksum": "c" * 64, "runtime_seconds": 4.5,
    }}
    handle = {"request_id": request_id, "space_id": "Unjuno/orbitune-zero-gpu",
        "space_revision": "d" * 40, "run_id": "a" * 32, "plan_fingerprint": "b" * 64,
        "source_sha": "e" * 40, "image_digest": "contract", "started_at": 100}

    observation = backend.inspect(handle, completion_receipt=receipt)

    assert observation.state == "succeeded"
    assert observation.result["gpu_used"] is True
    assert observation.result["metrics"] == {"score": 1.25}
    assert observation.result["cleanup_state"] == "pending"
    assert handle["observation"] == receipt


def test_huggingface_completion_receipt_must_match_the_deterministic_request_id():
    from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend

    backend = object.__new__(HuggingFaceSpaceBackend)
    backend.settings = SimpleNamespace(hf_space_allowlist={"Unjuno/orbitune-zero-gpu"})
    handle = {"request_id": f"{'a' * 32}-{'b' * 12}",
        "space_id": "Unjuno/orbitune-zero-gpu", "space_revision": "d" * 40,
        "run_id": "a" * 32, "plan_fingerprint": "b" * 64, "source_sha": "e" * 40,
        "image_digest": "contract", "started_at": 100}
    with pytest.raises(RuntimeError, match="not bound to the request"):
        backend.inspect(handle, completion_receipt={
            "request_id": "f" * 32 + "-" + "b" * 12, "state": "failed",
        })


@pytest.mark.parametrize("redirect_status", [307, 308])
def test_zero_gpu_completion_callback_rejects_redirects_without_forwarding_capability(
        monkeypatch, redirect_status):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread
    from urllib.request import build_opener
    import provider_runtime.huggingface_space_backend as space_backend

    target_calls = []
    target = HTTPServer(("127.0.0.1", 0), type("TargetHandler", (BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (target_calls.append(1), self.send_response(204), self.end_headers()),
        "log_message": lambda *_args: None,
    }))
    target_thread = Thread(target=target.serve_forever, daemon=True)
    target_thread.start()
    redirect = HTTPServer(("127.0.0.1", 0), type("RedirectHandler", (BaseHTTPRequestHandler,), {
        "do_POST": lambda self: (self.send_response(redirect_status),
            self.send_header("Location", f"http://127.0.0.1:{target.server_port}/collect"),
            self.end_headers()),
        "log_message": lambda *_args: None,
    }))
    redirect_thread = Thread(target=redirect.serve_forever, daemon=True)
    redirect_thread.start()
    try:
        monkeypatch.setattr(space_backend, "_COMPLETION_CALLBACK_URL",
            f"http://127.0.0.1:{redirect.server_port}/zerogpu/completion")
        monkeypatch.setattr(space_backend, "_COMPLETION_OPENER",
            build_opener(space_backend._RejectCompletionRedirects()))
        request_id = f"{'a' * 32}-{'b' * 12}"
        space_backend.HuggingFaceSpaceBackend._publish_completion_receipt({
            "id": "a" * 32, "fingerprint": "c" * 64,
            "zero_gpu_completion": {"request_id": request_id, "capability": "d" * 64,
                "expires_at": 1000},
        }, request_id, {"request_id": request_id, "state": "failed"})
        assert target_calls == []
    finally:
        redirect.shutdown()
        redirect.server_close()
        redirect_thread.join(timeout=2)
        target.shutdown()
        target.server_close()
        target_thread.join(timeout=2)


def test_huggingface_missing_space_receipt_is_not_a_terminal_failure():
    from provider_runtime.huggingface_space_backend import (
        HuggingFaceSpaceBackend, ProviderStateUnavailable,
    )

    request_id = f"{'a' * 32}-{'b' * 12}"
    with pytest.raises(ProviderStateUnavailable):
        HuggingFaceSpaceBackend._response(
            {"request_id": request_id, "state": "unknown"}, request_id,
        )
    assert adapter_exception_response(ProviderStateUnavailable(), "experiment_status") == (
        "provider_state_unavailable", 503,
    )


def test_external_artifact_is_read_only_through_exact_run_binding():
    class FakeArtifactStore:
        def read(self, reference, *, offset, max_bytes):
            assert reference["run_id"] == "f" * 32
            assert offset == 12
            assert max_bytes == 24
            return {"artifact_id": "orbitune-output.zip", "sha256": "a" * 64,
                    "size_bytes": 100, "offset": 12, "next_offset": 36,
                    "eof": False, "encoding": "base64", "full_file_verified": True,
                    "verification_method": "exact_revision_size_and_sha256", "data": "YWJj"}

    adapter = ProviderAdapter(FakeBackend("kaggle"), None, artifact_store=FakeArtifactStore())
    handle = {"provider": "kaggle", "run_id": "f" * 32,
              "plan_fingerprint": "e" * 64}
    reference = {"run_id": "f" * 32}
    value = adapter.invoke("owner-1", "experiment_artifact", {
        "run_id": "f" * 32, "artifact_id": "orbitune-output.zip",
        "offset": 12, "length": 24, "provider_handle": handle,
        "external_artifact": reference,
    })
    assert value["status"] == "ok"
    assert value["machine_state"]["sha256"] == "a" * 64
    assert value["machine_state"]["full_file_verified"] is True
    with pytest.raises(AdapterError, match="artifact_reference_mismatch"):
        adapter.invoke("owner-1", "experiment_artifact", {
            "run_id": "f" * 32, "artifact_id": "orbitune-output.zip",
            "offset": 12, "length": 24, "provider_handle": handle,
            "external_artifact": {"run_id": "0" * 32},
        })


def test_stalled_kaggle_is_blocked_without_cleanup_or_replacement():
    backend = FakeBackend("kaggle")
    backend.capture = lambda _handle: SimpleNamespace(state="running", result={
        "provider": "kaggle", "lifecycle_condition": "provider_deadline_exceeded",
        "cleanup_state": "unconfirmed", "replacement_submission_allowed": False,
    })
    backend.cleanup = lambda _handle: pytest.fail("non-terminal Kaggle run must not be cleaned")
    adapter = ProviderAdapter(backend, None, clock=lambda: 1000)
    value = prepared()
    args = submission(value)
    handle = adapter.submit("owner-1", args)["machine_state"]["provider_handle"]

    observed = adapter.observe(
        "experiment_status", {"run_id": args["run_id"], "provider_handle": handle})

    assert observed["status"] == "blocked"
    assert observed["blocking_reason"] == "PROVIDER_DEADLINE_EXCEEDED_CLEANUP_UNCONFIRMED"
    assert observed["machine_state"]["state"] == "running"
    assert observed["machine_state"]["replacement_submission_allowed"] is False
    assert "result" not in observed["machine_state"]
    assert observed["next_allowed_actions"] == ["experiment_status"]


def test_experiment_result_withholds_running_provider_payload_until_terminal_cleanup():
    backend = FakeBackend("huggingface_space")
    backend.observation = SimpleNamespace(state="running", result={
        "provider": "huggingface_space", "metrics": {"score": 0.97},
        "cleanup_state": "pending",
    })
    backend.cleanup = lambda _handle: pytest.fail("a running evaluation must not be cleaned")
    adapter = ProviderAdapter(None, backend, clock=lambda: 1000)

    observed = adapter.observe("experiment_result", {
        "run_id": "a" * 32,
        "provider_handle": {"provider": "huggingface_space", "run_id": "a" * 32},
    })

    assert observed["status"] == "blocked"
    assert observed["blocking_reason"] == "RESULT_NOT_READY"
    assert observed["machine_state"]["state"] == "running"
    assert observed["machine_state"]["cleanup_state"] == "pending"
    assert observed["machine_state"]["result_available"] is False
    assert "result" not in observed
    assert "result" not in observed["machine_state"]
    assert observed["next_allowed_actions"] == ["experiment_status"]


def test_approved_runtime_upgrades_legacy_kaggle_handle_before_observation():
    backend = FakeBackend("kaggle")
    captured = []
    backend.capture = lambda handle: (
        captured.append(handle) or SimpleNamespace(state="running", result=None))
    adapter = ProviderAdapter(backend, None, clock=lambda: 1000)
    legacy = {"provider": "kaggle", "run_id": "f" * 32,
              "plan_fingerprint": "e" * 64, "opaque": "legacy"}

    observed = adapter.observe("experiment_status", {
        "run_id": "f" * 32, "provider_handle": legacy, "runtime_seconds": 300})

    assert observed["status"] == "pending"
    assert captured[0]["runtime_seconds"] == 300
    assert "runtime_seconds" not in legacy
    with pytest.raises(AdapterError, match="provider_handle_mismatch"):
        adapter.observe("experiment_status", {
            "run_id": "f" * 32,
            "provider_handle": {**legacy, "runtime_seconds": 120},
            "runtime_seconds": 300,
        })
