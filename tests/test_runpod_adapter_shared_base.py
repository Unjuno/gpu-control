from typing import get_type_hints

from gpu_control.providers import (
    RunPodAdapter,
    RunPodAdapterError,
    RunPodClient,
    RunPodV1Adapter,
    RunPodV1AdapterError,
    RunPodV2Adapter,
    RunPodV2AdapterError,
    RunPodV2CurrentAdapter,
    RunPodV2CurrentAdapterError,
)
from gpu_control.providers.runpod_v1 import RunPodV1HttpClient
from gpu_control.providers.runpod_v2 import RunPodV2HttpClient


def test_versioned_adapters_share_the_provider_neutral_lifecycle_base() -> None:
    assert RunPodV1Adapter.__bases__ == (RunPodAdapter,)
    assert RunPodV2Adapter is RunPodAdapter
    assert issubclass(RunPodV1Adapter, RunPodV2Adapter)
    assert RunPodV2CurrentAdapter.__bases__ == (RunPodAdapter,)
    assert get_type_hints(RunPodAdapter)["client"] is RunPodClient


def test_rest_clients_implement_the_shared_pod_client_contract() -> None:
    assert isinstance(RunPodV1HttpClient("test-key"), RunPodClient)
    assert isinstance(RunPodV2HttpClient("test-key"), RunPodClient)


def test_existing_error_names_remain_identity_preserving_compatibility_aliases() -> None:
    assert RunPodV1AdapterError is RunPodAdapterError
    assert RunPodV2AdapterError is RunPodAdapterError
    assert RunPodV2CurrentAdapterError is RunPodAdapterError
