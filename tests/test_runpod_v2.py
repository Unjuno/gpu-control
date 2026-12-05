from __future__ import annotations

from dataclasses import replace

import pytest

from gpu_control.completion import CompletionChallenge, execution_name_for
from gpu_control.execution import ApprovedExecutionPlan
from gpu_control.lifecycle import JobState
from gpu_control.providers.runpod_v2 import (
    PublishedImageEvidence,
    RunPodCompletionLaunch,
    RunPodV2Error,
    build_create_pod_payload,
    translate_pod_status,
    validate_created_pod,
)
from gpu_control.providers.runpod_network_volume import RunPodNetworkVolumeEvidence
from runpod_v2_test_support import DIGEST, TEST_COMPLETION_SECRET, make_plan


def make_image(plan: ApprovedExecutionPlan | None = None, **overrides) -> PublishedImageEvidence:  # type: ignore[no-untyped-def]
    plan = plan or make_plan()
    values = {
        "plan_fingerprint": plan.fingerprint(),
        "image_reference": f"ghcr.io/example/model@{DIGEST}",
        "image_digest": DIGEST,
        "verification_reference": "registry-publish:100",
    }
    values.update(overrides)
    return PublishedImageEvidence(**values)


def make_completion(
    plan: ApprovedExecutionPlan | None = None,
    *,
    secret_key: bytes = TEST_COMPLETION_SECRET,
) -> RunPodCompletionLaunch:
    plan = plan or make_plan()
    nonce = "b" * 64
    challenge = CompletionChallenge(
        key_id="paid-runpod-v2",
        nonce=nonce,
        plan_fingerprint=plan.fingerprint(),
        execution_name=execution_name_for(plan.fingerprint(), nonce),
        source_sha=plan.target_sha,
        image_digest=plan.image_digest,
    )
    return RunPodCompletionLaunch(challenge=challenge, secret_key=secret_key)


def test_create_payload_is_minimal_and_digest_pinned() -> None:
    plan = make_plan()
    payload = build_create_pod_payload(plan, make_image(plan))

    assert payload == {
        "name": f"gpu-control-{plan.fingerprint()[7:19]}",
        "image": f"ghcr.io/example/model@{DIGEST}",
        "gpu": {"id": "NVIDIA GeForce RTX 4090", "count": 1},
        "disk": 20,
        "cloud": "SECURE",
        "globalNetworking": False,
    }
    assert "env" not in payload
    assert "ports" not in payload
    assert "mounts" not in payload


@pytest.mark.parametrize("disk_gb", [True, 0, 1.0])
def test_create_payload_rejects_invalid_disk_size(disk_gb: object) -> None:
    with pytest.raises(RunPodV2Error, match="disk_gb must be a positive integer"):
        build_create_pod_payload(
            make_plan(), make_image(), disk_gb=disk_gb  # type: ignore[arg-type]
        )


def test_create_payload_rejects_invalid_cloud_type() -> None:
    with pytest.raises(RunPodV2Error, match="cloud must be SECURE or COMMUNITY"):
        build_create_pod_payload(make_plan(), make_image(), cloud=[]  # type: ignore[arg-type]
        )


def test_authenticated_create_payload_injects_ephemeral_key_for_root_signer() -> None:
    plan = make_plan()
    completion = make_completion(plan)
    payload = build_create_pod_payload(plan, make_image(plan), completion=completion)

    assert payload["name"] == completion.challenge.execution_name
    assert payload["env"] == {
        "GPU_CONTROL_COMPLETION_KEY_B64": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
        "GPU_CONTROL_COMPLETION_KEY_ID": "paid-runpod-v2",
        "GPU_CONTROL_COMPLETION_NONCE": "b" * 64,
        "GPU_CONTROL_EXECUTION_NAME": completion.challenge.execution_name,
        "GPU_CONTROL_PLAN_FINGERPRINT": plan.fingerprint(),
        "GPU_CONTROL_IMAGE_DIGEST": DIGEST,
    }
    assert "ports" not in payload
    assert "mounts" not in payload


def test_completion_launch_repr_does_not_expose_secret() -> None:
    completion = make_completion()
    rendered = repr(completion)
    assert repr(TEST_COMPLETION_SECRET) not in rendered
    assert "secret_key=" not in rendered
    assert "CompletionChallenge" in rendered


def test_completion_launch_must_match_exact_approved_plan() -> None:
    plan = make_plan()
    other = make_plan(target_sha="f" * 40)
    with pytest.raises(RunPodV2Error, match="plan fingerprint"):
        build_create_pod_payload(plan, make_image(plan), completion=make_completion(other))


def test_completion_launch_must_match_approved_source_sha() -> None:
    plan = make_plan()
    valid = make_completion(plan)
    invalid = RunPodCompletionLaunch(
        challenge=replace(valid.challenge, source_sha="f" * 40),
        secret_key=valid.secret_key,
    )
    with pytest.raises(RunPodV2Error, match="source_sha"):
        build_create_pod_payload(plan, make_image(plan), completion=invalid)


def test_completion_launch_rejects_short_secret_before_create() -> None:
    plan = make_plan()
    with pytest.raises(RunPodV2Error, match="at least 32 bytes"):
        build_create_pod_payload(plan, make_image(plan), completion=make_completion(plan, secret_key=b"short"))


def test_create_payload_rejects_untrusted_or_mutable_image_binding() -> None:
    plan = make_plan()

    with pytest.raises(RunPodV2Error, match="plan fingerprint"):
        build_create_pod_payload(
            plan,
            make_image(plan, plan_fingerprint="sha256:" + "b" * 64),
        )

    with pytest.raises(RunPodV2Error, match="explicit registry"):
        build_create_pod_payload(
            plan,
            make_image(plan, image_reference="ghcr.io/example/model:latest"),
        )


def test_published_image_evidence_preserves_whitespace_error_contract() -> None:
    plan = make_plan()
    with pytest.raises(RunPodV2Error, match="verification_reference must not contain surrounding whitespace"):
        build_create_pod_payload(plan, make_image(plan, verification_reference="registry-publish:100 "))

    with pytest.raises(RunPodV2Error, match="digest does not match"):
        build_create_pod_payload(
            plan,
            make_image(
                plan,
                image_reference="ghcr.io/example/model@sha256:" + "b" * 64,
            ),
        )


def test_create_payload_requires_runpod_plan() -> None:
    plan = make_plan(provider="other")
    with pytest.raises(RunPodV2Error, match="runpod approved plan"):
        build_create_pod_payload(plan, make_image(plan))


def test_created_pod_is_revalidated_against_plan() -> None:
    plan = make_plan()
    image = make_image(plan)
    pod = {
        "id": "pod-123",
        "image": image.image_reference,
        "gpu": {"id": plan.provider_resource_id, "count": 1},
        "cost": 0.44,
        "status": "PROVISIONING",
    }

    assert validate_created_pod(plan, image, pod) == "pod-123"

    expensive = dict(pod, cost=0.45)
    with pytest.raises(RunPodV2Error, match="exceeds verified approved price"):
        validate_created_pod(plan, image, expensive)

    wrong_gpu = dict(pod, gpu={"id": "NVIDIA A100", "count": 1})
    with pytest.raises(RunPodV2Error, match="GPU identity"):
        validate_created_pod(plan, image, wrong_gpu)


def test_authenticated_created_pod_name_must_match_precreate_identity() -> None:
    plan = make_plan()
    image = make_image(plan)
    completion = make_completion(plan)
    pod = {
        "id": "pod-123",
        "name": completion.challenge.execution_name,
        "image": image.image_reference,
        "gpu": {"id": plan.provider_resource_id, "count": 1},
        "cost": 0.44,
        "status": "PROVISIONING",
    }

    assert validate_created_pod(plan, image, pod, completion=completion) == "pod-123"
    with pytest.raises(RunPodV2Error, match="pre-create execution identity"):
        validate_created_pod(plan, image, dict(pod, name="wrong-name"), completion=completion)
    without_name = {key: value for key, value in pod.items() if key != "name"}
    with pytest.raises(RunPodV2Error, match="pre-create execution identity"):
        validate_created_pod(plan, image, without_name, completion=completion)


def test_created_pod_must_confirm_exact_network_volume_mount() -> None:
    plan = make_plan()
    image = make_image(plan)
    volume = RunPodNetworkVolumeEvidence(
        network_volume_id="volume-123",
        data_center_id="US-KS-2",
        verification_reference="runpod-volume:test",
    )
    pod = {
        "id": "pod-123",
        "image": image.image_reference,
        "gpu": {"id": plan.provider_resource_id, "count": 1},
        "cloud": "SECURE",
        "dataCenterId": "US-KS-2",
        "mounts": {"network": [{"volumeId": "volume-123", "path": "/outputs"}]},
        "cost": 0.44,
        "status": "PROVISIONING",
    }

    assert validate_created_pod(plan, image, pod, expected_network_volume=volume) == "pod-123"
    invalid = [
        dict(pod, mounts={"network": [{"volumeId": "other", "path": "/outputs"}]}),
        dict(pod, mounts={"network": [{"volumeId": "volume-123", "path": "/wrong"}]}),
        dict(pod, dataCenterId="US-IL-1"),
        dict(pod, cloud="COMMUNITY"),
        dict(pod, mounts=[]),
        {key: value for key, value in pod.items() if key != "mounts"},
    ]
    for response in invalid:
        with pytest.raises(RunPodV2Error, match="mounts|network volume|SECURE cloud"):
            validate_created_pod(plan, image, response, expected_network_volume=volume)


def test_runpod_status_translation_is_fail_closed() -> None:
    assert translate_pod_status({"status": "PROVISIONING"}) is JobState.SUBMITTED
    assert translate_pod_status({"status": "STARTING"}) is JobState.SUBMITTED
    assert translate_pod_status({"status": "RUNNING"}) is JobState.RUNNING
    assert translate_pod_status({"status": "ERROR"}) is JobState.FAILED
    assert translate_pod_status({"status": "TERMINATED"}) is JobState.CANCELLED

    with pytest.raises(RunPodV2Error, match="EXITED is ambiguous"):
        translate_pod_status({"status": "EXITED"})
    with pytest.raises(RunPodV2Error, match="unknown or missing"):
        translate_pod_status({"status": "NEW_FUTURE_STATE"})
