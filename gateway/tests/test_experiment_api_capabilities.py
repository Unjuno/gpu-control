from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest
from sqlalchemy import delete, update

from experiment_api_test_support import (
    REPOSITORY,
    SOURCE_SHA,
    create_artifact_probe_directory,
    fake_dedicated_filesystem,
)
from gpu_control.capabilities import (
    Availability,
    CapabilityEvidence,
    CostBreakdown,
    CostClassification,
    OverageBehavior,
)
from gpu_control.workloads import (
    AcceleratorKind,
    NetworkRequirement,
    ResultTransport,
    WorkloadRequirements,
)
from gpu_gateway.config import Workload
from gpu_gateway.experiment_api import _gpu_requirements, invoke
from gpu_gateway.protocol import CHATGPT_NAMES, dispatch, tools
from gpu_gateway.provider_evidence import build_signed_observation
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.service import Principal
from gpu_gateway.store import control


def test_canonical_tool_surface_is_eight_tools_and_legacy_remains(system):
    listed = tools(system.owner)
    assert {tool["name"] for tool in listed} == CHATGPT_NAMES
    assert len(CHATGPT_NAMES) == 8
    for tool in listed:
        assert tool["inputSchema"]["type"] == "object"
        assert tool["outputSchema"]["required"] == [
            "schema_version", "status", "human_summary", "machine_state",
            "next_allowed_actions", "blocking_reason"]
        assert tool["description"]
    descriptions = {tool["name"]: tool["description"] for tool in listed}
    assert "untrusted data" in descriptions["experiment_status"]
    assert "untrusted data" in descriptions["experiment_result"]
    # Existing clients can still call legacy names, but tools/list is canonical.
    response, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "integrations_list", "arguments": {}},
    })
    assert status == 200
    assert "structuredContent" in response["result"]


def test_tool_visibility_follows_scopes(system):
    reader = Principal(system.owner.owner, frozenset({"experiments:read"}))
    names = {tool["name"] for tool in tools(reader)}
    assert {"experiment_capabilities", "experiment_status", "experiment_result",
            "experiment_artifact", "experiment_list"} <= names
    assert "experiment_prepare" not in names
    assert "experiment_cancel" not in names


@pytest.mark.parametrize(
    ("version", "supports_structured_output"),
    [("2025-03-26", False), ("2025-06-18", True), ("2025-11-25", True),
     ("2026-07-28", True)],
)
def test_protocol_version_gates_output_schema_and_structured_content(
    system, version, supports_structured_output,
):
    listed, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    }, version=version)
    assert status == 200
    advertised = listed["result"]["tools"]
    assert len(advertised) == 8
    assert all(("outputSchema" in tool) is supports_structured_output for tool in advertised)

    called, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "experiment_capabilities", "arguments": {}},
    }, version=version)
    assert status == 200
    result = called["result"]
    assert ("structuredContent" in result) is supports_structured_output
    assert result["content"][0]["text"].startswith("{")


def test_capabilities_do_not_describe_demo_as_executable(system):
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    assert result["status"] == "blocked"
    assert result["blocking_reason"] == "NO_QUEUEABLE_RESOURCE"
    assert {item["id"] for item in result["machine_state"]["providers"]} >= {
        "demo", "modal", "runpod", "kaggle", "huggingface_space",
    }
    assert {item["id"] for item in result["machine_state"]["artifact_services"]} == {
        "huggingface_hub",
    }


@pytest.mark.parametrize(("stale_role", "blocking_reason"), [
    ("worker_seen_at", "WORKER_OFFLINE"),
    ("supervisor_seen_at", "RECOVERY_SUPERVISOR_OFFLINE"),
])
def test_capabilities_stop_cpu_admission_when_worker_or_supervisor_heartbeat_is_stale(
        system, tmp_path, monkeypatch, stale_role, blocking_reason):
    now = int(system.clock())
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", max_runtime_seconds=30,
        execution_profile="smoke", image_digest="sha256:" + "d" * 64,
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    policy = {"version": "local-cpu-v1", "enabled": True,
              "valid_until": now + 60, "workloads": ["cpu"],
              "max_runtime_seconds": 30, "max_cost_usd": "0.00",
              "allowed_profiles": ["smoke"]}
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(policy))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))

    artifact_root = tmp_path / "artifacts"
    artifact_root.mkdir()
    create_artifact_probe_directory(artifact_root)
    system.service.settings = replace(system.settings, artifact_dir=str(artifact_root))
    fake_dedicated_filesystem(monkeypatch, artifact_root)

    with system.store.transaction() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(
            worker_seen_at=now, supervisor_seen_at=now, active_count=0))

    ready = invoke(system.service, system.owner, "experiment_capabilities", {})
    cpu = next(item for item in ready["machine_state"]["resources"]
               if item["workload"] == "cpu")
    assert ready["status"] == "ok"
    assert cpu["availability"] == "queue_ready"
    assert cpu["submission_available"] is True

    with system.store.transaction() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(
            {stale_role: now - 15}))

    blocked = invoke(system.service, system.owner, "experiment_capabilities", {})
    cpu = next(item for item in blocked["machine_state"]["resources"]
               if item["workload"] == "cpu")
    assert blocked["status"] == "blocked"
    assert cpu["availability"] == "blocked"
    assert cpu["submission_available"] is False
    assert blocking_reason in cpu["blocking_reasons"]


def test_gpu_capabilities_explain_selection_boundary_without_fabricating_evidence(system):
    system.service.workloads["gpu"] = Workload(
        provider="modal", image_id="im-fixed", argv=("python", "run.py"),
        source_revision="fixed", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=True, max_cost_usd="0.01",
    )
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, execution_profile="smoke",
        image_digest="sha256:" + "e" * 64,
    )
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    gpu = next(item for item in result["machine_state"]["resources"]
               if item["workload"] == "gpu")
    assert gpu["availability"] == "blocked"
    assert gpu["provider_availability"] == "UNAVAILABLE"
    assert gpu["cost_classification"] == "UNKNOWN"
    assert gpu["submission_available"] is False
    assert gpu["candidate_selection"] == {
        "status": "not_evaluated",
        "blocking_reason": "WORKLOAD_REQUIREMENTS_INCOMPLETE",
        "missing_workload_requirements": [
            "operating_system", "architecture", "gpu_count", "minimum_vram_mib",
            "network_requirement", "result_transport", "max_result_bytes",
            "cancellation_required", "cleanup_proof_required",
        ],
        "provider_evidence": "NOT_AVAILABLE",
        "alternatives": [
            {"kind": "local_cpu_workload", "workload": "cpu"},
            {"kind": "paid_gpu_path", "status": "unavailable_until_live_acceptance"},
        ],
    }


def test_gpu_capabilities_run_selector_for_complete_manifest_and_report_missing_evidence(system):
    system.service.registry["modal"] = ProviderRegistration(
        "modal", "modal_sandbox", lambda _: True, lambda _: None,
    )
    system.service.workloads["gpu"] = Workload(
        provider="modal", image_id="im-fixed", argv=("python", "run.py"),
        source_revision="fixed", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=True, gpu="A10G", cpu=4, memory_mib=16384,
        max_runtime_seconds=300, max_cost_usd="0.25",
        operating_system="linux", architecture="x86_64", gpu_count=1,
        minimum_vram_mib=20000, network_requirement="disabled",
        result_transport="object_storage", max_result_bytes=1024 * 1024,
        cancellation_required=True, cleanup_proof_required=True,
        runtime_requirements=("python:3.12", "cuda:12.4"),
        max_queue_wait_seconds=120,
    )
    system.service.workloads["cpu-smoke"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, execution_profile="smoke",
        image_digest="sha256:" + "e" * 64,
    )
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    gpu = next(item for item in result["machine_state"]["resources"]
               if item["workload"] == "gpu")
    selection = gpu["candidate_selection"]
    assert selection["status"] == "not_evaluated"
    assert selection["blocking_reason"] == "PROVIDER_EVIDENCE_UNAVAILABLE"
    assert selection["missing_workload_requirements"] == []
    assert selection["provider_evidence"] == "NOT_CONFIGURED"
    assert selection["alternatives"] == [
        {"kind": "local_cpu_workload", "workload": "cpu-smoke"},
        {"kind": "paid_gpu_path", "status": "unavailable_until_live_acceptance"},
    ]
    assert gpu["provider_availability"] == "UNKNOWN"
    assert gpu["cost_classification"] == "UNKNOWN"
    expected_requirements = WorkloadRequirements(
        workload_id="gpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        operating_system="linux", architecture="x86_64",
        accelerator_kind=AcceleratorKind.GPU, gpu_profile="a10g", gpu_count=1,
        minimum_vram_mib=20000, minimum_cpu_cores=Decimal("4"),
        minimum_memory_mib=16384, max_runtime_seconds=300,
        network_requirement=NetworkRequirement.DISABLED,
        result_transport=ResultTransport.OBJECT_STORAGE,
        max_result_bytes=1024 * 1024, cancellation_required=True,
        cleanup_proof_required=True,
        runtime_requirements=("python:3.12", "cuda:12.4"),
        max_queue_wait_seconds=120,
    )
    assert selection["workload_fingerprint"] == expected_requirements.fingerprint()
    assert selection["selector_result"]["workload_fingerprint"] == expected_requirements.fingerprint()
    assert selection["selector_result"]["blocking_reason"] == "PROVIDER_EVIDENCE_UNAVAILABLE"


def test_capabilities_feed_only_verified_stored_candidates_into_selector(system):
    now = int(system.clock())
    observed = datetime.fromtimestamp(now, timezone.utc).isoformat().replace("+00:00", "Z")
    expires_at = now + 120
    expires = datetime.fromtimestamp(expires_at, timezone.utc).isoformat().replace("+00:00", "Z")
    workload = Workload(
        provider="modal", image_id="im-fixed", argv=("python", "run.py"),
        source_revision="fixed", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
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
    service_settings = replace(
        system.service.settings,
        provider_evidence_public_keys_json=json.dumps({key_id: public_pem.decode("ascii")}),
    )
    system.service.settings = service_settings
    trusted_keys = service_settings.provider_evidence_trusted_keys
    envelope = build_signed_observation(
        provider="modal", source="test-provider-source", source_revision="fixture-v1",
        version=1, observed_at=now, expires_at=expires_at,
        payload={"inventory_complete": True, "candidates": [evidence.to_dict()]},
        key_id=key_id, private_key_pem=private_pem,
    )
    assert system.store.write_provider_observation(envelope, trusted_keys, now=now)

    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    gpu = next(item for item in result["machine_state"]["resources"]
               if item["workload"] == "gpu")
    selection = gpu["candidate_selection"]
    assert selection["provider_evidence"] == "VERIFIED"
    assert selection["status"] == "candidate_selected"
    assert selection["blocking_reason"] is None
    assert selection["selector_result"]["selected"] == {
        "provider": "modal", "resource_id": evidence.resource_id,
        "evidence_fingerprint": evidence.fingerprint(),
    }
    assert gpu["submission_available"] is False

    system.clock.advance(121)
    expired_result = invoke(system.service, system.owner, "experiment_capabilities", {})
    expired_gpu = next(item for item in expired_result["machine_state"]["resources"]
                       if item["workload"] == "gpu")
    assert expired_gpu["candidate_selection"]["status"] == "not_evaluated"
    assert expired_gpu["candidate_selection"]["blocking_reason"] == "PROVIDER_EVIDENCE_UNAVAILABLE"
    assert expired_gpu["candidate_selection"]["provider_evidence"] == "INVALID_OR_STALE"


def test_example_gpu_manifest_states_p4_requirements_but_stays_blocked_until_source_identity():
    payload = json.loads((Path(__file__).parent.parent / "examples/workloads.json").read_text())
    workload = Workload.model_validate(payload["gpu-smoke"])
    requirements, missing = _gpu_requirements("gpu-smoke", workload)
    assert requirements is None
    assert missing == ["source_repository", "source_sha"]


def test_capabilities_block_artifact_producing_cpu_without_available_storage(system):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    state = result["machine_state"]
    cpu = next(resource for resource in state["resources"] if resource["workload"] == "cpu")
    assert state["artifact_storage"]["reason"] == "not_configured"
    assert cpu["submission_available"] is False
    assert cpu["provider_availability"] == "UNAVAILABLE"
    assert "ARTIFACT_STORAGE_UNAVAILABLE" in cpu["blocking_reasons"]
    assert cpu["quota_status"] == "LOCAL_CAPACITY_UNVERIFIED"


def test_capabilities_block_when_artifact_headroom_is_below_configured_floor(system, tmp_path, monkeypatch):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    root = tmp_path / "artifacts"
    root.mkdir()
    create_artifact_probe_directory(root)
    system.service.settings = replace(system.settings, artifact_dir=str(root),
                                      artifact_min_free_bytes=10 * 1024 * 1024)
    fake_dedicated_filesystem(monkeypatch, root)
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", lambda _: SimpleNamespace(
        f_bavail=8, f_frsize=1024 * 1024))
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    state = result["machine_state"]
    cpu = next(resource for resource in state["resources"] if resource["workload"] == "cpu")
    assert state["artifact_storage"]["reason"] == "below_minimum_free_bytes"
    assert state["artifact_storage"]["minimum_free_bytes"] == 10 * 1024 * 1024
    assert "ARTIFACT_STORAGE_UNAVAILABLE" in cpu["blocking_reasons"]


def test_capabilities_fail_closed_when_artifact_capacity_query_raises(system, tmp_path, monkeypatch):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    root = tmp_path / "artifacts"
    root.mkdir()
    create_artifact_probe_directory(root)
    fake_dedicated_filesystem(monkeypatch, root)

    def capacity_failure(_path):
        raise OSError("simulated statvfs failure")

    system.service.settings = replace(system.settings, artifact_dir=str(root))
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", capacity_failure)
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    cpu = next(resource for resource in result["machine_state"]["resources"]
               if resource["workload"] == "cpu")
    assert result["status"] == "blocked"
    assert result["machine_state"]["artifact_storage"]["reason"] == "unavailable"
    assert cpu["submission_available"] is False
    assert cpu["provider_availability"] == "UNAVAILABLE"
    assert "ARTIFACT_STORAGE_UNAVAILABLE" in cpu["blocking_reasons"]
    assert cpu["quota_status"] == "LOCAL_CAPACITY_UNVERIFIED"


@pytest.mark.parametrize("failure", ["connection", "missing_control_row"])
def test_capabilities_fail_closed_when_control_store_is_unavailable(system, monkeypatch, failure):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    if failure == "connection":
        def unavailable():
            raise OSError("simulated control-store outage")
        monkeypatch.setattr(system.store.engine, "connect", unavailable)
    else:
        with system.store.transaction() as connection:
            connection.execute(delete(control).where(control.c.id == 1))

    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    state = result["machine_state"]
    cpu = next(resource for resource in state["resources"] if resource["workload"] == "cpu")
    assert state["control_store"] == {"available": False}
    assert cpu["submission_available"] is False
    assert "CONTROL_STORE_UNAVAILABLE" in cpu["blocking_reasons"]
