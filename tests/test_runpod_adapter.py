from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.error import URLError

import pytest
import gpu_control.providers.runpod_adapter as runpod_adapter_module

from gpu_control.execution import ApprovedExecutionPlan
from gpu_control.human_authorization import LiveExecutionPermit
from gpu_control.lifecycle import JobState
from gpu_control.providers.controller import cleanup_provider_job, observe_provider_job, submit_approved_plan
from gpu_control.providers.runpod_adapter import RunPodV2Adapter, RunPodV2AdapterError
from gpu_control.providers.runpod_occupancy import build_account_occupancy_evidence
from gpu_control.completion import CompletionChallenge, execution_name_for
from gpu_control.providers.runpod_network_volume import (
    RunPodNetworkVolumeEvidence,
    RunPodNetworkVolumeS3Client,
    RunPodS3Credentials,
)
from gpu_control.providers.runpod_pricing import RunPodCatalogPricingEvidence
from gpu_control.providers.runpod_reconciliation import build_pod_inventory_evidence
from gpu_control.providers.runpod_v2 import PublishedImageEvidence, RunPodCompletionLaunch, RunPodV2Error
from gpu_control.providers import runpod_live_gate
from conftest import issue_live_permit_for_plan


DIGEST = "sha256:" + "a" * 64
SECRET = bytes(range(32))
SUBMITTED_AT = datetime(2026, 8, 22, 16, 1, tzinfo=timezone.utc)


def pricing() -> RunPodCatalogPricingEvidence:
    return RunPodCatalogPricingEvidence(
        gpu_profile="cheap-24gb",
        gpu_type_id="NVIDIA GeForce RTX 4090",
        cloud="SECURE",
        memory_gb=24,
        hourly_price_usd=Decimal("0.44"),
        availability="HIGH",
        verification_reference="runpod-v2-catalog:sha256:" + "c" * 64,
        verified_at_utc="2026-08-22T16:00:00Z",
        valid_until_utc="2026-08-22T16:03:00Z",
    )


def plan() -> ApprovedExecutionPlan:
    evidence = pricing()
    result = ApprovedExecutionPlan(
        provider="runpod",
        provider_resource_id=evidence.gpu_type_id,
        target_repo="example/model",
        target_sha="0123456789abcdef0123456789abcdef01234567",
        dockerfile_path="Dockerfile",
        image_digest=DIGEST,
        container_verification_reference="actions-run:100/container",
        gpu_profile=evidence.gpu_profile,
        gpu_count=1,
        max_runtime_minutes=15,
        max_cost_usd=Decimal("0.20"),
        verified_hourly_price_usd=evidence.hourly_price_usd,
        pricing_verification_reference=evidence.verification_reference,
        pricing_verified_at_utc=evidence.verified_at_utc,
        pricing_valid_until_utc=evidence.valid_until_utc,
        worst_case_cost_usd=Decimal("0.11"),
        authorization_reference="workflow_dispatch:100",
    )
    result.validate_shape()
    return result


def permit(value: ApprovedExecutionPlan, *, valid_until_utc: str = "2026-08-22T16:10:00Z") -> LiveExecutionPermit:
    return issue_live_permit_for_plan(value, valid_until_utc=valid_until_utc)


def image(value: ApprovedExecutionPlan) -> PublishedImageEvidence:
    return PublishedImageEvidence(
        plan_fingerprint=value.fingerprint(),
        image_reference=f"ghcr.io/example/model@{DIGEST}",
        image_digest=DIGEST,
        verification_reference="registry-publish:100",
    )


def completion(value: ApprovedExecutionPlan) -> RunPodCompletionLaunch:
    nonce = "b" * 64
    return RunPodCompletionLaunch(
        challenge=CompletionChallenge(
            key_id="paid-runpod-v3",
            nonce=nonce,
            plan_fingerprint=value.fingerprint(),
            execution_name=execution_name_for(value.fingerprint(), nonce),
            source_sha=value.target_sha,
            image_digest=value.image_digest,
        ),
        secret_key=SECRET,
    )


def volume() -> RunPodNetworkVolumeEvidence:
    return RunPodNetworkVolumeEvidence(
        network_volume_id="volume-123",
        data_center_id="US-KS-2",
        verification_reference="runpod-volume:test",
    )


def unavailable_s3(*_args, **_kwargs):  # type: ignore[no-untyped-def]
    raise URLError("offline test transport")


def pod_payload(value: ApprovedExecutionPlan, *, status: str = "PROVISIONING", cost: float = 0.44):
    launch = completion(value)
    return {
        "id": "pod-123",
        "name": launch.challenge.execution_name,
        "image": image(value).image_reference,
        "gpu": {"id": value.provider_resource_id, "count": 1},
        "cloud": "SECURE",
        "dataCenterId": "US-KS-2",
        "mounts": {"network": [{"volumeId": "volume-123", "path": "/outputs"}]},
        "cost": cost,
        "status": status,
    }


class FakeClient:
    def __init__(self, value: ApprovedExecutionPlan) -> None:
        self.value = value
        self.create_calls = 0
        self.create_payloads = []
        self.get_calls = 0
        self.terminate_calls: list[str] = []
        self.create_response = pod_payload(value)
        self.status_responses = [pod_payload(value, status="RUNNING")]
        self.create_error: Exception | None = None
        self.terminate_error: Exception | None = None

    def create_pod(self, payload, **kwargs):  # type: ignore[no-untyped-def]
        self.create_calls += 1
        self.create_payloads.append(payload)
        if self.create_error is not None:
            raise self.create_error
        return self.create_response

    def get_pod(self, pod_id):  # type: ignore[no-untyped-def]
        self.get_calls += 1
        response = self.status_responses.pop(0)
        assert response["id"] == pod_id
        return response

    def terminate_pod(self, pod_id):  # type: ignore[no-untyped-def]
        self.terminate_calls.append(pod_id)
        if self.terminate_error is not None:
            raise self.terminate_error


class FakeOccupancyProbe:
    def __init__(self, value: ApprovedExecutionPlan) -> None:
        self.value = value
        self.calls = 0
        self.responses: list[list[dict[str, str]]] = [
            [],
            [{"id": "pod-123", "status": "PROVISIONING"}],
        ]

    def __call__(self, value: ApprovedExecutionPlan):
        assert value.fingerprint() == self.value.fingerprint()
        self.calls += 1
        pods = self.responses.pop(0)
        return build_account_occupancy_evidence(
            value,
            pods,
            checked_at_utc=SUBMITTED_AT,
            ttl_seconds=60,
        )


class FakeInventoryProbe:
    def __init__(self, value: ApprovedExecutionPlan, launch: RunPodCompletionLaunch) -> None:
        self.value = value
        self.launch = launch
        self.calls = 0

    def __call__(self, value: ApprovedExecutionPlan):  # type: ignore[no-untyped-def]
        assert value.fingerprint() == self.value.fingerprint()
        self.calls += 1
        return build_pod_inventory_evidence(
            value,
            {
                "pods": [
                    {
                        "id": "pod-123",
                        "name": self.launch.challenge.execution_name,
                        "status": "PROVISIONING",
                    }
                ]
            },
            checked_at_utc=SUBMITTED_AT,
            ttl_seconds=60,
        )


def adapter(
    value: ApprovedExecutionPlan | None = None,
    network_volume: RunPodNetworkVolumeEvidence | None = None,
) -> tuple[RunPodV2Adapter, FakeClient, FakeOccupancyProbe]:
    value = value or plan()
    network_volume = network_volume or volume()
    launch = completion(value)
    client = FakeClient(value)
    occupancy = FakeOccupancyProbe(value)
    s3_client = RunPodNetworkVolumeS3Client(
        network_volume,
        RunPodS3Credentials(access_key_id="test-access", secret_access_key="test-secret"),
        opener=unavailable_s3,
        clock=lambda: SUBMITTED_AT,
    )
    return (
        RunPodV2Adapter(
            client=client,  # type: ignore[arg-type]
            approved_plan=value,
            published_image=image(value),
            catalog_pricing=pricing(),
            occupancy_probe=occupancy,
            live_permit=permit(value),
            inventory_probe=FakeInventoryProbe(value, launch),
            completion_launch=launch,
            network_volume=network_volume,
            result_client=s3_client,
            expected_workload_id="orbitune-runpod-training-canary-v1",
            clock=lambda: SUBMITTED_AT + timedelta(seconds=1),
        ),
        client,
        occupancy,
    )


def test_adapter_requires_live_execution_permit_before_any_provider_work() -> None:
    value = plan()
    client = FakeClient(value)
    occupancy = FakeOccupancyProbe(value)
    with pytest.raises(RunPodV2AdapterError, match="requires a validated live execution permit"):
        RunPodV2Adapter(
            client=client,  # type: ignore[arg-type]
            approved_plan=value,
            published_image=image(value),
            catalog_pricing=pricing(),
            occupancy_probe=occupancy,
            live_permit=None,  # type: ignore[arg-type]
            clock=lambda: SUBMITTED_AT + timedelta(seconds=1),
        )
    assert occupancy.calls == 0
    assert client.create_calls == 0


@pytest.mark.parametrize("disk_gb", [True, 0, 1.0])
def test_adapter_rejects_invalid_disk_size(disk_gb: object) -> None:
    value, _, _ = adapter()
    with pytest.raises(RunPodV2AdapterError, match="RunPod adapter disk_gb must be a positive integer"):
        replace(value, disk_gb=disk_gb)  # type: ignore[arg-type]


def test_adapter_rejects_manually_forged_permit() -> None:
    value = plan()
    runpod, _client, _occupancy = adapter(value)
    forged = LiveExecutionPermit(**runpod.live_permit.__dict__)

    with pytest.raises(RunPodV2AdapterError, match="not issued by authorize_live_plan"):
        replace(runpod, live_permit=forged)


def test_parked_adapter_stops_before_any_provider_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runpod_live_gate, "RUNPOD_LIVE_ALLOCATION_ENABLED", False)
    value = plan()
    runpod, client, occupancy = adapter(value)

    with pytest.raises(runpod_live_gate.RunPodLiveDisabledError, match="parked"):
        runpod.submit(value)

    assert occupancy.calls == 0
    assert client.create_calls == 0


def test_live_execution_permit_is_rechecked_at_submit_time() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)
    now = [SUBMITTED_AT + timedelta(seconds=1)]
    runpod = replace(
        runpod,
        live_permit=permit(value, valid_until_utc="2026-08-22T16:02:00Z"),
        clock=lambda: now[0],
    )
    now[0] = datetime(2026, 8, 22, 16, 2, tzinfo=timezone.utc)
    with pytest.raises(RunPodV2AdapterError, match="expired before provider submission"):
        runpod.submit(value)
    assert occupancy.calls == 0
    assert client.create_calls == 0


def test_live_permit_and_pricing_are_rechecked_after_occupancy_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plan()
    runpod, client, _occupancy = adapter(value)
    now = [SUBMITTED_AT + timedelta(seconds=1)]
    runpod = replace(runpod, clock=lambda: now[0])
    original_builder = runpod_adapter_module.build_priced_create_pod_payload

    def expire_before_provider_create(*args, **kwargs):  # type: ignore[no-untyped-def]
        payload = original_builder(*args, **kwargs)
        now[0] = datetime(2026, 8, 22, 16, 3, tzinfo=timezone.utc)
        return payload

    monkeypatch.setattr(runpod_adapter_module, "build_priced_create_pod_payload", expire_before_provider_create)

    with pytest.raises(RunPodV2AdapterError, match="pricing evidence expired"):
        runpod.submit(value)
    assert client.create_calls == 0


def test_occupancy_evidence_is_rechecked_after_payload_preparation(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plan()
    runpod, client, _occupancy = adapter(value)
    now = [SUBMITTED_AT + timedelta(seconds=1)]
    runpod = replace(runpod, clock=lambda: now[0])
    original_builder = runpod_adapter_module.build_priced_create_pod_payload

    def expire_occupancy(*args, **kwargs):  # type: ignore[no-untyped-def]
        payload = original_builder(*args, **kwargs)
        now[0] = SUBMITTED_AT + timedelta(seconds=60)
        return payload

    monkeypatch.setattr(runpod_adapter_module, "build_priced_create_pod_payload", expire_occupancy)

    with pytest.raises(RunPodV2AdapterError, match="occupancy evidence expired"):
        runpod.submit(value)
    assert client.create_calls == 0


def test_adapter_crosses_existing_trusted_controller_and_cleans_up_failure() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)

    submitted = submit_approved_plan(
        runpod,
        value,
        expected_plan_fingerprint=value.fingerprint(),
        submitted_at_utc=SUBMITTED_AT,
    )
    assert submitted.receipt.provider_job_id == "pod-123"
    assert client.create_calls == 1
    assert occupancy.calls == 2

    running = observe_provider_job(
        runpod,
        submitted.receipt,
        observed_at_utc=datetime(2026, 8, 22, 16, 1, 10, tzinfo=timezone.utc),
        previous_observation=submitted.initial_observation,
    )
    assert running.state is JobState.RUNNING

    client.status_responses.append(pod_payload(value, status="ERROR"))
    failed = observe_provider_job(
        runpod,
        submitted.receipt,
        observed_at_utc=datetime(2026, 8, 22, 16, 1, 20, tzinfo=timezone.utc),
        previous_observation=running,
    )
    assert failed.state is JobState.FAILED

    finalized = cleanup_provider_job(
        runpod,
        submitted.receipt,
        failed,
        observed_at_utc=datetime(2026, 8, 22, 16, 1, 30, tzinfo=timezone.utc),
    )
    assert finalized.finalized is True
    assert client.terminate_calls == ["pod-123"]

    with pytest.raises(RunPodV2AdapterError, match="could not be reached"):
        runpod.collect_results(submitted.receipt, finalized)


def test_adapter_binds_network_volume_and_rejects_mismatched_create_response() -> None:
    value = plan()
    network_volume = RunPodNetworkVolumeEvidence(
        network_volume_id="volume-123",
        data_center_id="US-KS-2",
        verification_reference="runpod-volume:test",
    )
    runpod, client, _occupancy = adapter(value, network_volume)
    client.create_response = dict(
        pod_payload(value),
        dataCenterId="US-KS-2",
        mounts={"network": [{"volumeId": "volume-123", "path": "/outputs"}]},
    )

    submission = runpod.submit(value)

    assert submission.provider_job_id == "pod-123"
    assert client.create_payloads[0]["dataCenterIds"] == ["US-KS-2"]
    assert client.create_payloads[0]["mounts"] == {
        "network": [{"volumeId": "volume-123", "path": "/outputs"}]
    }

    bad_runpod, bad_client, _bad_occupancy = adapter(value, network_volume)
    bad_client.create_response = dict(
        pod_payload(value),
        dataCenterId="US-KS-2",
        mounts={"network": [{"volumeId": "other-volume", "path": "/outputs"}]},
    )
    with pytest.raises(RunPodV2AdapterError, match="post-create validation failed"):
        bad_runpod.submit(value)
    assert bad_client.terminate_calls == ["pod-123"]


def test_existing_non_terminated_pod_blocks_create_before_paid_allocation() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)
    occupancy.responses = [[{"id": "someone-else-pod", "status": "RUNNING"}]]

    with pytest.raises(RunPodV2AdapterError, match="account is busy"):
        runpod.submit(value)

    assert client.create_calls == 0
    assert occupancy.calls == 1


def test_competing_pod_appearing_during_create_terminates_new_pod() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)
    occupancy.responses = [
        [],
        [
            {"id": "pod-123", "status": "PROVISIONING"},
            {"id": "racing-pod", "status": "RUNNING"},
        ],
    ]

    with pytest.raises(RunPodV2AdapterError, match="was terminated"):
        runpod.submit(value)

    assert client.create_calls == 1
    assert client.terminate_calls == ["pod-123"]


def test_post_create_price_mismatch_triggers_immediate_compensating_termination() -> None:
    value = plan()
    runpod, client, _ = adapter(value)
    client.create_response = pod_payload(value, cost=0.45)

    with pytest.raises(RunPodV2AdapterError, match="was terminated"):
        runpod.submit(value)

    assert client.create_calls == 1
    assert client.terminate_calls == ["pod-123"]


def test_post_create_cloud_mismatch_triggers_compensating_termination() -> None:
    value = plan()
    runpod, client, _ = adapter(value)
    client.create_response = dict(pod_payload(value), cloud="COMMUNITY")

    with pytest.raises(RunPodV2AdapterError, match="was terminated"):
        runpod.submit(value)

    assert client.terminate_calls == ["pod-123"]


def test_compensating_termination_failure_is_visible() -> None:
    value = plan()
    runpod, client, _ = adapter(value)
    client.create_response = pod_payload(value, cost=0.45)
    client.terminate_error = RunPodV2Error("terminate failed")

    with pytest.raises(RunPodV2AdapterError, match="could not be proven released"):
        runpod.submit(value)

    assert client.create_calls == 1
    assert client.terminate_calls == ["pod-123"]


def test_ambiguous_create_transport_failure_is_reconciled_without_retry() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)
    client.create_error = RunPodV2Error("RunPod API could not be reached")

    submission = runpod.submit(value)

    assert occupancy.calls == 2
    assert client.create_calls == 1
    assert client.terminate_calls == []
    assert submission.provider_job_id == "pod-123"


def test_submission_requires_reconciliation_inventory_before_provider_work() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)
    runpod = replace(runpod, inventory_probe=None)

    with pytest.raises(RunPodV2AdapterError, match="requires reconciliation inventory"):
        runpod.submit(value)

    assert occupancy.calls == 0
    assert client.create_calls == 0


def test_different_plan_is_rejected_before_occupancy_or_create() -> None:
    value = plan()
    runpod, client, occupancy = adapter(value)
    changed = ApprovedExecutionPlan.from_dict(
        {**value.to_dict(), "authorization_reference": "workflow_dispatch:other"}
    )

    with pytest.raises(RunPodV2AdapterError, match="live execution permit"):
        runpod.submit(changed)

    assert occupancy.calls == 0
    assert client.create_calls == 0


def test_exited_status_requires_reachable_authenticated_result_transport() -> None:
    value = plan()
    runpod, client, _ = adapter(value)
    submitted = submit_approved_plan(
        runpod,
        value,
        expected_plan_fingerprint=value.fingerprint(),
        submitted_at_utc=SUBMITTED_AT,
    )
    client.status_responses = [pod_payload(value, status="EXITED")]

    with pytest.raises(RunPodV2AdapterError, match="S3 API could not be reached"):
        runpod.observe(submitted.receipt)
