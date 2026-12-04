from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
import gpu_control.providers.runpod_v1_adapter as runpod_v1_adapter_module

from gpu_control.execution import ApprovedExecutionPlan
from gpu_control.human_authorization import LiveExecutionPermit
from gpu_control.providers.controller import submit_approved_plan
from gpu_control.providers.runpod_current_pricing import build_current_pricing_evidence
from gpu_control.providers.runpod_network_volume import RunPodNetworkVolumeEvidence
from gpu_control.providers.runpod_v1_adapter import (
    RunPodV1Adapter,
    RunPodV1AdapterError,
    RunPodV1InventoryProbe,
    RunPodV1OccupancyProbe,
)
from gpu_control.providers.runpod_v2 import PublishedImageEvidence
from gpu_control.validation import WorkloadRequest
from conftest import issue_live_permit_for_plan


NOW = datetime(2026, 9, 1, 9, 0, tzinfo=timezone.utc)
DIGEST = "sha256:" + "a" * 64
GPU_ID = "NVIDIA GeForce RTX 4090"


def volume() -> RunPodNetworkVolumeEvidence:
    return RunPodNetworkVolumeEvidence(
        network_volume_id="volume-123",
        data_center_id="US-KS-2",
        verification_reference="runpod-volume:test",
    )


def current_pricing():  # type: ignore[no-untyped-def]
    request = WorkloadRequest(
        target_repo="Unjuno/orbitune",
        target_sha="d" * 40,
        dockerfile_path="workloads/runpod-training-canary/Dockerfile",
        gpu_profile="cheap-24gb",
        max_runtime_minutes=15,
        max_cost_usd=Decimal("0.20"),
    )
    return build_current_pricing_evidence(
        {"gpus": [{
            "id": GPU_ID,
            "name": "RTX 4090",
            "memory": 24,
            "secure": True,
            "community": True,
            "price": {"secure": 0.44, "community": 0.34},
            "maxCount": {"secure": 8, "community": 4},
            "availability": "HIGH",
            "dataCenters": [{"id": "US-KS-2", "name": "Kansas", "availability": "HIGH"}],
        }]},
        request,
        {"profile": "cheap-24gb", "gpu_count": 1, "min_vram_gb": 24},
        volume(),
        gpu_type_id=GPU_ID,
        verified_at_utc=NOW,
        validity_seconds=120,
    )


def plan() -> ApprovedExecutionPlan:
    evidence = current_pricing()
    value = ApprovedExecutionPlan(
        provider="runpod",
        provider_resource_id=evidence.gpu_type_id,
        target_repo="Unjuno/orbitune",
        target_sha="d" * 40,
        dockerfile_path="workloads/runpod-training-canary/Dockerfile",
        image_digest=DIGEST,
        container_verification_reference="container:test",
        gpu_profile=evidence.gpu_profile,
        gpu_count=1,
        max_runtime_minutes=15,
        max_cost_usd=Decimal("0.20"),
        verified_hourly_price_usd=evidence.hourly_price_usd,
        pricing_verification_reference=evidence.verification_reference,
        pricing_verified_at_utc=evidence.verified_at_utc,
        pricing_valid_until_utc=evidence.valid_until_utc,
        worst_case_cost_usd=Decimal("0.11"),
        authorization_reference="human-auth:test",
    )
    value.validate_shape()
    return value


def image(value: ApprovedExecutionPlan) -> PublishedImageEvidence:
    return PublishedImageEvidence(
        plan_fingerprint=value.fingerprint(),
        image_reference=f"ghcr.io/unjuno/orbitune@{DIGEST}",
        image_digest=DIGEST,
        verification_reference="registry:test",
    )


def permit(value: ApprovedExecutionPlan) -> LiveExecutionPermit:
    return issue_live_permit_for_plan(value, valid_until_utc="2026-09-01T09:10:00Z")


class FakeV1Client:
    def __init__(self, value: ApprovedExecutionPlan) -> None:
        self.value = value
        self.network_volume_id = "volume-123"
        self.create_payloads: list[dict[str, object]] = []
        self.terminated_pods: list[str] = []
        self.list_responses = [
            {"pods": []},
            {"pods": [{"id": "pod-123", "name": "gpu-control-test", "status": "RUNNING"}]},
        ]

    def list_pods(self):  # type: ignore[no-untyped-def]
        return self.list_responses.pop(0)

    def create_pod(self, payload, **kwargs):  # type: ignore[no-untyped-def]
        self.create_payloads.append(dict(payload))
        return {
            "id": "pod-123",
            "name": payload["name"],
            "image": image(self.value).image_reference,
            "gpu": {"id": self.value.provider_resource_id, "count": 1},
            "cloud": "SECURE",
            "cost": Decimal("0.44"),
            "status": "RUNNING",
            "dataCenterId": "US-KS-2",
            "networkVolumeId": self.network_volume_id,
            "networkVolumeDataCenterId": "US-KS-2",
            "volumeMountPath": "/outputs",
        }

    def get_pod(self, pod_id):  # type: ignore[no-untyped-def]
        assert pod_id == "pod-123"
        return {
            "id": "pod-123",
            "name": "gpu-control-test",
            "image": image(self.value).image_reference,
            "gpu": {"id": self.value.provider_resource_id, "count": 1},
            "cloud": "SECURE",
            "cost": Decimal("0.44"),
            "status": "RUNNING",
            "dataCenterId": "US-KS-2",
            "networkVolumeId": self.network_volume_id,
            "networkVolumeDataCenterId": "US-KS-2",
            "volumeMountPath": "/outputs",
        }

    def terminate_pod(self, pod_id):  # type: ignore[no-untyped-def]
        assert pod_id == "pod-123"
        self.terminated_pods.append(pod_id)


def adapter(value: ApprovedExecutionPlan, client: FakeV1Client, clock):  # type: ignore[no-untyped-def]
    pricing = current_pricing()
    return RunPodV1Adapter(
        client=client,  # type: ignore[arg-type]
        approved_plan=value,
        published_image=image(value),
        catalog_pricing=pricing.to_catalog_evidence(),
        occupancy_probe=RunPodV1OccupancyProbe(client=client, clock=clock),  # type: ignore[arg-type]
        inventory_probe=RunPodV1InventoryProbe(client=client, clock=clock),  # type: ignore[arg-type]
        live_permit=permit(value),
        network_volume=volume(),
        current_pricing=pricing,
        clock=clock,
    )


def test_current_v1_adapter_builds_only_current_create_fields() -> None:
    value = plan()
    client = FakeV1Client(value)
    clock = lambda: NOW + timedelta(seconds=1)
    runpod = adapter(value, client, clock)

    submitted = submit_approved_plan(
        runpod,
        value,
        expected_plan_fingerprint=value.fingerprint(),
        submitted_at_utc=NOW,
    )

    assert submitted.receipt.provider_job_id == "pod-123"
    assert len(client.create_payloads) == 1
    payload = client.create_payloads[0]
    assert payload["imageName"] == image(value).image_reference
    assert payload["gpuTypeIds"] == [value.provider_resource_id]
    assert payload["gpuCount"] == 1
    assert payload["containerDiskInGb"] == 20
    assert payload["cloudType"] == "SECURE"
    assert payload["globalNetworking"] is False
    assert payload["interruptible"] is False
    assert payload["supportPublicIp"] is False
    assert payload["ports"] == []
    assert payload["networkVolumeId"] == "volume-123"
    assert payload["volumeMountPath"] == "/outputs"
    assert payload["dataCenterIds"] == ["US-KS-2"]
    assert "image" not in payload
    assert "gpu" not in payload
    assert "disk" not in payload
    assert "cloud" not in payload


def test_v1_lifecycle_validates_normalized_network_volume_shape() -> None:
    value = plan()
    client = FakeV1Client(value)
    runpod = adapter(value, client, lambda: NOW + timedelta(seconds=1))
    submitted = submit_approved_plan(
        runpod,
        value,
        expected_plan_fingerprint=value.fingerprint(),
        submitted_at_utc=NOW,
    )

    observed = runpod.observe(submitted.receipt)

    assert observed.provider_job_id == "pod-123"
    assert observed.state.value == "running"


def test_v1_lifecycle_rejects_a_different_normalized_network_volume() -> None:
    value = plan()
    client = FakeV1Client(value)
    runpod = adapter(value, client, lambda: NOW + timedelta(seconds=1))
    submitted = submit_approved_plan(
        runpod,
        value,
        expected_plan_fingerprint=value.fingerprint(),
        submitted_at_utc=NOW,
    )
    client.network_volume_id = "attacker-volume"

    with pytest.raises(RunPodV1AdapterError, match="network volume id does not match"):
        runpod.observe(submitted.receipt)


def test_v1_submit_terminates_created_pod_when_post_create_validation_fails() -> None:
    value = plan()
    client = FakeV1Client(value)
    runpod = adapter(value, client, lambda: NOW + timedelta(seconds=1))
    client.create_pod = lambda payload, **kwargs: {  # type: ignore[method-assign]
        **FakeV1Client(value).create_pod(payload, **kwargs),
        "networkVolumeId": "unexpected-volume",
    }

    with pytest.raises(RunPodV1AdapterError, match="returned Pod was terminated"):
        runpod.submit(value)

    assert client.terminated_pods == ["pod-123"]


def test_v1_adapter_rejects_missing_current_pricing_before_provider_work() -> None:
    value = plan()
    client = FakeV1Client(value)
    pricing = current_pricing()
    with pytest.raises(RunPodV1AdapterError, match="requires current pricing evidence"):
        RunPodV1Adapter(
            client=client,  # type: ignore[arg-type]
            approved_plan=value,
            published_image=image(value),
            catalog_pricing=pricing.to_catalog_evidence(),
            occupancy_probe=RunPodV1OccupancyProbe(client=client, clock=lambda: NOW),  # type: ignore[arg-type]
            live_permit=permit(value),
            network_volume=volume(),
            current_pricing=None,
            clock=lambda: NOW,
        )
    assert client.create_payloads == []


def test_v1_pricing_and_permit_are_rechecked_after_occupancy_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plan()
    client = FakeV1Client(value)
    now = [NOW + timedelta(seconds=1)]
    runpod = replace(adapter(value, client, lambda: now[0]), clock=lambda: now[0])
    original_builder = runpod_v1_adapter_module.build_create_pod_payload_v1

    def expire_before_provider_create(*args, **kwargs):  # type: ignore[no-untyped-def]
        payload = original_builder(*args, **kwargs)
        now[0] = NOW + timedelta(seconds=120)
        return payload

    monkeypatch.setattr(runpod_v1_adapter_module, "build_create_pod_payload_v1", expire_before_provider_create)

    with pytest.raises(RunPodV1AdapterError, match="pricing evidence expired"):
        runpod.submit(value)
    assert client.create_payloads == []


def test_v1_live_permit_is_rechecked_immediately_before_create(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plan()
    client = FakeV1Client(value)
    now = [NOW + timedelta(seconds=1)]
    runpod = adapter(value, client, lambda: now[0])
    short_permit = issue_live_permit_for_plan(
        value,
        valid_until_utc=(NOW + timedelta(seconds=30)).isoformat(),
    )
    runpod = replace(runpod, live_permit=short_permit, clock=lambda: now[0])
    original_builder = runpod_v1_adapter_module.build_create_pod_payload_v1

    def expire_permit(*args, **kwargs):  # type: ignore[no-untyped-def]
        payload = original_builder(*args, **kwargs)
        now[0] = NOW + timedelta(seconds=30)
        return payload

    monkeypatch.setattr(runpod_v1_adapter_module, "build_create_pod_payload_v1", expire_permit)

    with pytest.raises(RunPodV1AdapterError, match="permit expired before provider submission"):
        runpod.submit(value)
    assert client.create_payloads == []


def test_v1_list_pods_probes_preserve_fail_closed_occupancy_and_inventory() -> None:
    value = plan()
    client = FakeV1Client(value)
    occupancy = RunPodV1OccupancyProbe(client=client, clock=lambda: NOW)  # type: ignore[arg-type]
    first = occupancy(value)
    first.validate_before_create(value, now_utc=NOW)

    inventory = RunPodV1InventoryProbe(client=client, clock=lambda: NOW)  # type: ignore[arg-type]
    second = inventory(value)
    second.validate_against_plan(value, now_utc=NOW)
    assert len(second.pods) == 1
    assert second.pods[0].provider_job_id == "pod-123"
    assert second.pods[0].status == "RUNNING"
