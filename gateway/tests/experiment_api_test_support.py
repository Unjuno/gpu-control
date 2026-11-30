from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gpu_control.capabilities import (
    Availability,
    CapabilityEvidence,
    CostBreakdown,
    CostClassification,
    OverageBehavior,
)
from gpu_control.workloads import AcceleratorKind, NetworkRequirement, ResultTransport
from gpu_gateway.workload_config import Workload
from gpu_gateway.provider_evidence import build_signed_observation
from gpu_gateway.registry import ProviderRegistration


REPOSITORY = "Unjuno/gpu-control"


SOURCE_SHA = "a" * 40


def fake_dedicated_filesystem(monkeypatch, root):
    original_stat = Path.stat

    def stat_with_separate_device(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        return SimpleNamespace(st_dev=2 if path in {root, root / ".gpu-control-probes"} else result.st_dev,
                               st_mode=result.st_mode)

    monkeypatch.setattr("gpu_gateway.artifacts.Path.stat", stat_with_separate_device)


def create_artifact_probe_directory(root):
    probe = root / ".gpu-control-probes"
    probe.mkdir(mode=0o3770)
    probe.chmod(0o3770)


def _seed_bound_gpu_candidate(system, *, image_digest="sha256:" + "f" * 64):
    now = int(system.clock())
    observed = datetime.fromtimestamp(now, timezone.utc).isoformat().replace("+00:00", "Z")
    expires_at = now + 120
    expires = datetime.fromtimestamp(expires_at, timezone.utc).isoformat().replace("+00:00", "Z")
    workload = Workload(
        provider="modal", image_id="im-fixed", image_digest=image_digest,
        argv=("python", "run.py"), source_revision="fixed",
        source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=True, gpu="A10G", cpu=4, memory_mib=16384,
        max_runtime_seconds=300, max_cost_usd="0.25",
        operating_system="linux", architecture="x86_64", gpu_count=1,
        minimum_vram_mib=20000, network_requirement="disabled",
        result_transport="object_storage", max_result_bytes=1024 * 1024,
        cancellation_required=True, cleanup_proof_required=True,
        runtime_requirements=("python:3.12", "cuda:12.4"),
        max_queue_wait_seconds=120,
    )
    system.service.workloads["gpu"] = workload
    system.service.registry["modal"] = ProviderRegistration(
        "modal", "modal_sandbox", lambda _: True, lambda _: None,
    )
    evidence = CapabilityEvidence(
        provider="modal", resource_id="gpu-type-a10g@dc-1",
        availability=Availability.AVAILABLE,
        cost_classification=CostClassification.PAID,
        costs=CostBreakdown(accelerator_usd=Decimal("0.05"), cpu_usd=Decimal("0"),
                            memory_usd=Decimal("0"), storage_usd=Decimal("0"),
                            egress_usd=Decimal("0"), other_usd=Decimal("0")),
        hard_spend_cap_enforced=None, overage_behavior=OverageBehavior.UNKNOWN,
        evidence_reference="test-observation:resource-1",
        evidence_source="test-provider-source", observed_at_utc=observed,
        valid_until_utc=expires, supported_operating_systems=("linux",),
        supported_architectures=("x86_64",), accelerator_kind=AcceleratorKind.GPU,
        gpu_profiles=("a10g",), max_gpu_count=1, max_vram_mib=24576,
        max_cpu_cores=Decimal("8"), max_memory_mib=32768, max_runtime_seconds=3600,
        max_result_bytes=2 * 1024 * 1024,
        network_modes_supported=(NetworkRequirement.DISABLED,),
        result_transports=(ResultTransport.OBJECT_STORAGE,),
        cancellation_supported=True, cleanup_proof_supported=True,
        supported_runtime_requirements=("python:3.12", "cuda:12.4"),
        estimated_queue_wait_seconds=30,
    )
    private_key = Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    key_id = "api-test-key"
    system.service.settings = replace(
        system.service.settings,
        provider_evidence_public_keys_json=json.dumps({key_id: public_pem.decode("ascii")}),
    )
    _write_bound_gpu_candidate(system, evidence, private_pem, key_id, version=1,
                               observed_at=now, expires_at=expires_at)
    return workload, evidence, private_pem, key_id, expires_at


def _write_bound_gpu_candidate(system, evidence, private_pem, key_id, *, version,
                               observed_at, expires_at):
    envelope = build_signed_observation(
        provider="modal", source="test-provider-source", source_revision="fixture-v1",
        version=version, observed_at=observed_at, expires_at=expires_at,
        payload={"inventory_complete": True, "candidates": [evidence.to_dict()]},
        key_id=key_id, private_key_pem=private_pem,
    )
    assert system.store.provider_observations.write(
        envelope, system.service.settings.provider_evidence_trusted_keys,
        now=int(system.clock()),
    )
