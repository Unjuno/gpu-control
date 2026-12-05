from __future__ import annotations

import pytest

from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime import huggingface_space_backend as space_module
from gpu_gateway._provider_runtime.huggingface_space_backend import (
    HuggingFaceSpaceBackend, space_contract_digest,
)
from huggingface_space_test_support import FakeApi, FakeClient, Quota, SpaceInfo, run, settings


def test_start_checks_free_quota_and_returns_bounded_durable_request_handle():
    client = FakeClient([{"request_id": "run-1-" + "f" * 12, "state": "running"}])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
    )

    handle = backend.start(run())

    assert handle == {
        "provider": "huggingface_space",
        "space_id": "owner/approved-zero-gpu",
        "request_id": "run-1-" + "f" * 12,
        "source_sha": "a" * 40,
        "run_id": "run-1", "plan_fingerprint": "f" * 64,
        "image_digest": space_contract_digest("owner/approved-zero-gpu", "e" * 40), "started_at": 1000,
        "space_revision": "e" * 40,
    }
    request = client.calls[0]
    assert request[1] == "/evaluate"
    assert request[0][0] == "run-1-" + "f" * 12
    assert "hf_read_token" not in repr(request)


def test_gateway_start_does_not_require_sites_completion_callback():
    client = FakeClient([{"request_id": "run-1-" + "f" * 12, "state": "running"}])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
    )
    gateway_run = run()
    gateway_run.pop("zero_gpu_completion")

    handle = backend.start(gateway_run)

    assert handle["request_id"] == "run-1-" + "f" * 12
    assert client.calls[0][1] == "/evaluate"


def test_terminal_status_poll_publishes_completion_receipt(monkeypatch):
    request_id = "run-1-" + "f" * 12
    client = FakeClient([{
        "request_id": request_id,
        "state": "succeeded",
        "result": {"score": 0.75, "device": "NVIDIA A10G", "gpu_used": True,
                   "exit_code": 0, "checksum": "c" * 64, "runtime_seconds": 4.5},
    }])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
    )
    current = run()
    digest = space_contract_digest("owner/approved-zero-gpu", "e" * 40)
    handle = {
        "request_id": request_id, "space_id": "owner/approved-zero-gpu",
        "space_revision": "e" * 40, "run_id": current["id"],
        "plan_fingerprint": current["fingerprint"], "source_sha": "a" * 40,
        "image_digest": digest, "started_at": 1000,
    }
    published = []
    monkeypatch.setattr(
        space_module.HuggingFaceSpaceBackend, "_publish_completion_receipt",
        staticmethod(lambda saved_run, saved_request_id, receipt:
            published.append((saved_run, saved_request_id, receipt))),
    )

    observation = backend.capture(handle, completion_capability=current["zero_gpu_completion"])

    assert observation.state == "succeeded"
    assert published == [(
        {"id": "run-1", "fingerprint": "f" * 64,
         "zero_gpu_completion": current["zero_gpu_completion"]},
        request_id,
        {"request_id": request_id, "state": "succeeded",
         "result": {"score": 0.75, "device": "NVIDIA A10G", "gpu_used": True,
                    "exit_code": 0, "checksum": "c" * 64, "runtime_seconds": 4.5}},
    )]


@pytest.mark.parametrize("exit_code", [False, 0.0, True])
def test_successful_space_result_requires_exact_integer_exit_code(exit_code):
    request_id = "run-1-" + "f" * 12
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: FakeClient([]),
    )
    handle = {
        "request_id": request_id, "space_id": "owner/approved-zero-gpu",
        "space_revision": "e" * 40, "run_id": "run-1", "source_sha": "a" * 40,
        "plan_fingerprint": "f" * 64,
        "image_digest": space_contract_digest("owner/approved-zero-gpu", "e" * 40),
        "started_at": 1000,
    }
    response = {
        "request_id": request_id, "state": "succeeded",
        "result": {"score": 0.75, "device": "NVIDIA A10G", "gpu_used": True,
                   "exit_code": exit_code, "checksum": "c" * 64, "runtime_seconds": 4.5},
    }

    with pytest.raises(RuntimeError, match="did not return verified GPU evidence"):
        backend.capture(handle, completion_receipt=response)


def test_reconcile_never_restarts_and_uses_deterministic_status_endpoint():
    client = FakeClient([{
        "request_id": "run-1-" + "f" * 12,
        "state": "succeeded",
        "result": {"score": 0.75, "device": "NVIDIA A10G", "gpu_used": True,
                   "exit_code": 0, "checksum": "c" * 64, "runtime_seconds": 4.5},
    }])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
    )

    handle = backend.reconcile(run())
    observation = backend.inspect(handle)

    assert client.calls == [(("run-1-" + "f" * 12,), "/status")]
    assert observation.state == "succeeded"
    assert observation.result["metrics"] == {"score": 0.75}
    assert observation.result["device"] == "NVIDIA A10G"
    assert observation.result["gpu_used"] is True


def test_cancel_is_explicitly_unsupported_without_contacting_the_space():
    client = FakeClient([])
    api = FakeApi(Quota(), SpaceInfo(sha="0" * 40))
    backend = HuggingFaceSpaceBackend(
        settings(), api=api,
        client_factory=lambda _space, _token: client,
    )
    handle = {
        "space_id": "owner/approved-zero-gpu",
        "space_revision": "e" * 40,
        "request_id": "run-1-" + "f" * 12,
    }

    with pytest.raises(NotImplementedError, match="cancellation is unsupported"):
        backend.cancel(handle)
    assert client.calls == []
    assert api.calls == []
