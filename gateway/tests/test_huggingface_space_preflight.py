"""Hugging Face Space checks that must pass before any remote execution."""
from types import SimpleNamespace

import pytest

from gpu_gateway import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime import huggingface_space_backend as space_module
from gpu_gateway._provider_runtime.huggingface_space_backend import (
    HuggingFaceSpaceBackend, ZeroGpuQuotaError,
)
from gpu_gateway.registry import default_registry
from huggingface_space_test_support import FakeApi, FakeClient, Quota, SpaceInfo, run, settings


def test_default_gradio_client_uses_supported_private_token_contract(monkeypatch):
    captured = {}

    def client(src, **kwargs):
        captured["src"] = src
        captured.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(
        space_module.importlib, "import_module",
        lambda name: SimpleNamespace(Client=client) if name == "gradio_client" else None,
    )
    backend = HuggingFaceSpaceBackend(settings(), api=FakeApi(Quota()))

    backend._client("owner/approved-zero-gpu")

    assert captured == {
        "src": "owner/approved-zero-gpu",
        "token": "hf_read_token",
        "verbose": False,
        "analytics_enabled": False,
        "download_files": False,
    }
    assert "hf_token" not in captured


def test_sites_backend_requires_completion_capability():
    client = FakeClient([])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
        require_zero_gpu_completion=True,
    )
    sites_run = run()
    sites_run.pop("zero_gpu_completion")

    with pytest.raises(ValueError, match="completion capability is invalid"):
        backend.start(sites_run)
    assert client.calls == []


@pytest.mark.parametrize("quota", [
    Quota(remaining=29), Quota(remaining=120, overquota_used=1),
    Quota(remaining=float("nan")), Quota(remaining=float("inf")),
    Quota(remaining=120, overquota_used=None), None,
])
def test_start_fails_closed_before_space_call_when_free_quota_is_unsafe(quota):
    client = FakeClient([])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(quota), client_factory=lambda _space, _token: client,
    )

    with pytest.raises(ZeroGpuQuotaError):
        backend.start(run())
    assert client.calls == []


def test_space_must_be_allowlisted_and_registry_does_not_enable_paid_jobs():
    value = run()
    value["plan"]["workload_manifest"]["provider_resource_id"] = "other/unapproved"
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: FakeClient([]),
    )
    with pytest.raises(ValueError):
        backend.start(value)

    registry = default_registry()
    assert "huggingface_space" in registry
    assert "huggingface_jobs" not in registry
    assert registry["huggingface_space"].supports_paid_execution is False


def test_space_endpoint_contract_must_be_exact_before_evaluation():
    client = FakeClient([])
    contract = FakeClient([]).view_api()
    contract["named_endpoints"]["/unexpected"] = {"parameters": [], "returns": []}
    del contract["named_endpoints"]["/cancel"]
    client.view_api = lambda **_kwargs: contract
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
    )

    with pytest.raises(RuntimeError, match="endpoint set changed"):
        backend.start(run())
    assert client.calls == []


def test_space_parameter_contract_must_be_exact_before_any_remote_operation():
    client = FakeClient([])
    contract = client.view_api()
    contract["named_endpoints"]["/evaluate"]["parameters"][1]["label"] = "payload"
    client.view_api = lambda **_kwargs: contract
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota()), client_factory=lambda _space, _token: client,
    )

    with pytest.raises(RuntimeError, match="parameter contract changed"):
        backend.reconcile(run())
    assert client.calls == []


def test_public_space_is_rejected_before_evaluation():
    client = FakeClient([])
    backend = HuggingFaceSpaceBackend(
        settings(), api=FakeApi(Quota(), SpaceInfo(private=False)),
        client_factory=lambda _space, _token: client,
    )

    with pytest.raises(RuntimeError, match="private visibility changed"):
        backend.start(run())
    assert client.calls == []
