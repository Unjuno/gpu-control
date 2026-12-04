from gpu_control.providers import RunPodError, RunPodV2Error
from gpu_control.providers.runpod_errors import RunPodError as CanonicalRunPodError
from gpu_control.providers.runpod_v2 import RunPodV2Error as VersionedRunPodError


def test_versioned_runpod_error_is_an_identity_preserving_compatibility_alias() -> None:
    assert RunPodError is CanonicalRunPodError
    assert RunPodV2Error is RunPodError
    assert VersionedRunPodError is RunPodError
