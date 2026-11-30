from gpu_control.providers.runpod_contracts import PublishedImageEvidence, RunPodCompletionLaunch
from gpu_control.providers.runpod_status import translate_runpod_status
from gpu_control.providers.runpod_v2 import (
    PublishedImageEvidence as VersionedPublishedImageEvidence,
    RunPodCompletionLaunch as VersionedRunPodCompletionLaunch,
    translate_pod_status,
)


def test_v2_import_paths_preserve_shared_contract_identity() -> None:
    assert VersionedPublishedImageEvidence is PublishedImageEvidence
    assert VersionedRunPodCompletionLaunch is RunPodCompletionLaunch
    assert translate_pod_status is translate_runpod_status
