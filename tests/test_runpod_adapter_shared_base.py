from gpu_control.providers import (
    RunPodAdapter,
    RunPodAdapterError,
    RunPodV1Adapter,
    RunPodV1AdapterError,
    RunPodV2Adapter,
    RunPodV2AdapterError,
    RunPodV2CurrentAdapter,
    RunPodV2CurrentAdapterError,
)


def test_versioned_adapters_share_the_provider_neutral_lifecycle_base() -> None:
    assert RunPodV1Adapter.__bases__ == (RunPodAdapter,)
    assert RunPodV2Adapter is RunPodAdapter
    assert issubclass(RunPodV1Adapter, RunPodV2Adapter)
    assert RunPodV2CurrentAdapter.__bases__ == (RunPodAdapter,)


def test_existing_error_names_remain_identity_preserving_compatibility_aliases() -> None:
    assert RunPodV1AdapterError is RunPodAdapterError
    assert RunPodV2AdapterError is RunPodAdapterError
    assert RunPodV2CurrentAdapterError is RunPodAdapterError
