from __future__ import annotations

import hashlib

import pytest

from _provider_adapter_test_support import FakeBackend
from test_provider_adapter_builders import (
    prepared, provider_evidence, provider_evidence_at_usage, submission,
)
from provider_adapter_contract import (
    AdapterError, GPU_CONTROL_REPOSITORY, HF_WORKLOAD, KAGGLE_WORKLOAD, canonical,
    MODAL_GPU_IMAGE_DIGEST, MODAL_GPU_SOURCE_SHA, MODAL_GPU_WORKLOAD, REPOSITORY,
    SOURCE_SHA, prepare,
)
from provider_adapter_core import (
    ProviderAdapter, adapter_exception_response, provider_operation_failure_code,
    provider_submission_failure_state,
)



























def test_prepare_is_owner_bound_deterministic_and_free_only():
    first = prepared()
    second = prepared()
    other = prepare("owner-2", {
        "workload": KAGGLE_WORKLOAD, "repository": REPOSITORY, "commit": SOURCE_SHA,
        "parameters": {}, "runtime_seconds": 300, "max_cost_usd": "0",
        "idempotency_key": "adapter-test-001",
    })
    assert first == second
    assert first["machine_state"]["run_id"] != other["machine_state"]["run_id"]
    assert first["approved_plan"]["paid_fallback_allowed"] is False
    assert first["approved_plan"]["known_cost_usd"] == "0"
    assert hashlib.sha256(canonical(first["approved_plan"])).hexdigest() == first["machine_state"]["plan_fingerprint"]


def test_submit_reconciles_kaggle_before_create_and_returns_handle():
    kaggle = FakeBackend("kaggle")
    value = prepared()
    args = submission(value)
    kaggle.reconciled = {"provider": "kaggle", "run_id": args["run_id"],
                         "plan_fingerprint": args["plan_fingerprint"]}
    result = ProviderAdapter(kaggle, FakeBackend("huggingface_space"), clock=lambda: 1000).submit("owner-1", args)
    assert kaggle.started == 0
    assert result["machine_state"]["provider_handle"] == kaggle.reconciled


def test_ambiguous_provider_submission_reconciliation_recovers_same_handle_without_starting_again():
    kaggle = FakeBackend("kaggle")
    run_id = "1" * 32
    fingerprint = "2" * 64
    recovered_handle = {"provider": "kaggle", "run_id": run_id,
                        "plan_fingerprint": fingerprint, "version": 7}
    kaggle.reconciled = recovered_handle
    run = {"id": run_id, "fingerprint": fingerprint,
           "plan": {"provider": "kaggle"}}

    result = ProviderAdapter(kaggle, None).reconcile_submission(run)

    assert result["status"] == "pending"
    assert result["machine_state"]["state"] == "running"
    assert result["machine_state"]["provider_handle"] == recovered_handle
    assert kaggle.started == 0, "reconciliation must never submit a replacement job"


def test_provider_submission_failures_stay_uncertain_unless_pre_submit_rejection_is_proven():
    assert provider_submission_failure_state("provider_submission", "kaggle_submission_unknown") == "uncertain"
    assert provider_submission_failure_state("submission_persistence", "provider_operation_failed") == "uncertain"
    assert provider_submission_failure_state("worker_spawn", "provider_submit_worker_spawn_unknown") == "uncertain"
    assert provider_submission_failure_state("provider_submission", "kaggle_quota_insufficient") == "failed"
    assert provider_submission_failure_state("submission_validation", "invalid_arguments") == "failed"
    assert provider_submission_failure_state("provider_submission", "provider_state_unavailable") == "uncertain"


def test_adapter_exception_mapping_limits_auth_errors_to_request_verification():
    assert adapter_exception_response(RuntimeError("adapter auth is not configured"), None) == (
        "provider_not_configured", 503)
    assert adapter_exception_response(ValueError("invalid_delegation"), None) == ("invalid_delegation", 400)
    assert adapter_exception_response(PermissionError("invalid_delegation"), None) == ("invalid_delegation", 401)
    assert adapter_exception_response(FileExistsError("delegation_replayed"), None) == ("delegation_replayed", 409)
    assert adapter_exception_response(ValueError("provider response invalid"), "experiment_status") == (
        "provider_operation_failed", 503)
    assert adapter_exception_response(PermissionError("provider auth expired"), "training_status") == (
        "provider_operation_failed", 503)
    assert adapter_exception_response(ValueError("artifact unavailable"), "training_artifact") == (
        "artifact_retrieval_failed", 503)


def test_adapter_typed_errors_retain_their_documented_status():
    assert adapter_exception_response(AdapterError("cleanup_not_confirmed", 503), "experiment_status") == (
        "cleanup_not_confirmed", 503)


def test_submission_validation_has_no_provider_side_effect():
    kaggle = FakeBackend("kaggle")
    value = prepared()
    args = submission(value)
    adapter = ProviderAdapter(kaggle, FakeBackend("huggingface_space"), clock=lambda: 1000)
    run = adapter.validate_submission("owner-1", args)
    assert run["id"] == args["run_id"]
    assert run["fingerprint"] == args["plan_fingerprint"]
    assert kaggle.started == 0
    result = adapter.submit_validated(run)
    assert result["machine_state"]["provider_handle"]["run_id"] == args["run_id"]
    assert kaggle.started == 1


def test_modified_plan_and_expired_authorization_are_rejected():
    value = prepared()
    args = submission(value)
    args["approved_plan"]["runtime_seconds"] = 301
    with pytest.raises(AdapterError, match="plan_or_authorization_invalid"):
        ProviderAdapter(FakeBackend("kaggle"), None, clock=lambda: 1000).submit("owner-1", args)

    clean = submission(prepared())
    with pytest.raises(AdapterError, match="plan_or_authorization_invalid"):
        ProviderAdapter(FakeBackend("kaggle"), None, clock=lambda: 1000).submit("owner-2", clean)


def test_huggingface_artifact_reference_is_fixed_and_bounded():
    parameters = {"artifact_repo_id": "Unjuno/gpu-control-orbitune-artifacts",
        "artifact_revision": "b" * 40, "artifact_path": f"runs/{'c' * 32}/orbitune-output.zip",
        "artifact_sha256": "d" * 64}
    result = prepared(HF_WORKLOAD, parameters, 30)
    assert result["approved_plan"]["provider"] == "huggingface_space"
    parameters["artifact_repo_id"] = "attacker/repo"
    with pytest.raises(AdapterError, match="invalid_arguments"):
        prepared(HF_WORKLOAD, parameters, 30)


def test_kaggle_plan_pins_the_reviewed_staged_bundle_digest():
    """Keep the adapter manifest aligned with the exact staged workload bytes."""
    plan = prepared()["approved_plan"]
    assert plan["image_digest"] == (
        "sha256:09742cdf89ec6646e0a227bfd88252aed7b7a44a854899d8bd3eea8da6a9f8bd"
    )
    assert plan["workload_manifest"]["image_digest"] == plan["image_digest"]
















def test_capabilities_includes_owner_training_adapter_readiness_without_secrets():
    from owner_training_readiness_contract import OWNER_TRAINING_READINESS_FIELDS

    readiness = {"profile_configured": True, "control_plane_configured": True, "admission_enabled": False,
        "profile_fingerprint": "a" * 64, "ready": False,
        "blocker": "OWNER_TRAINING_ADMISSION_DISABLED"}
    result = ProviderAdapter(None, None, owner_training=readiness).capabilities()
    assert result["machine_state"]["owner_selected_training"] == readiness
    assert set(readiness) == set(OWNER_TRAINING_READINESS_FIELDS)
    assert "image_id" not in result["machine_state"]["owner_selected_training"]


def test_capabilities_provider_and_workload_projection_comes_from_shared_catalogs():
    from provider_catalog import PROVIDER_CATALOG, PROVIDERS, PROVIDER_ROUTES
    from owner_training_readiness_contract import OWNER_TRAINING_READINESS_FIELDS
    from provider_adapter_capabilities_contract import (
        PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS,
        PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS,
    )
    from workload_registry import WORKLOADS

    result = ProviderAdapter(FakeBackend("kaggle"), FakeBackend("huggingface_space"),
        FakeBackend("modal_gpu")).capabilities()
    adapter_workloads = [workload for workload in WORKLOADS.values()
        if workload.get("adapter_manifest") is not None and
        PROVIDER_ROUTES[workload["provider"]]["adapter_hosted"]]
    expected_providers = []
    seen = set()
    for workload in adapter_workloads:
        route_id = workload["provider"]
        if route_id in seen:
            continue
        seen.add(route_id)
        provider = PROVIDERS[PROVIDER_ROUTES[route_id]["provider"]]
        expected_providers.append({"id": route_id, "configured": True,
            "paid_fallback": provider.get("paid_fallback_allowed", False)})
    state = result["machine_state"]
    assert set(state) == set(PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS)
    assert set(state["owner_selected_training"]) == set(OWNER_TRAINING_READINESS_FIELDS)
    assert all(set(provider) == set(PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS)
        for provider in state["providers"])
    assert state["providers"] == expected_providers
    assert state["workloads"] == [workload["id"] for workload in adapter_workloads]
    assert set(PROVIDER_ROUTES) == set(PROVIDER_CATALOG["routes"])








def test_modal_gpu_plan_is_fixed_paid_bounded_and_owner_bound():
    value = prepare("owner-1", {
        "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
        "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
        "max_cost_usd": "0.01", "idempotency_key": "modal-gpu-test-001",
        "provider_evidence": provider_evidence(),
    })
    plan = value["approved_plan"]
    assert plan["provider"] == "modal_gpu"
    assert plan["cost_classification"] == "PAID_BOUNDED"
    assert plan["max_cost_usd"] == "0.01"
    assert plan["known_cost_usd"] is None
    assert plan["image_digest"] == MODAL_GPU_IMAGE_DIGEST
    assert plan["workload_manifest"]["gpu"] == "T4"
    assert plan["workload_manifest"]["network"] == "blocked"
    assert plan["workload_manifest"]["max_runtime_seconds"] == 30

    args = submission(value)
    modal_gpu = FakeBackend("modal_gpu")
    result = ProviderAdapter(None, None, modal_gpu, clock=lambda: 1000).submit("owner-1", args)
    assert result["machine_state"]["provider"] == "modal_gpu"
    assert modal_gpu.started == 1

    above_internal_project_limit = prepare("owner-1", {
        "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
        "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
        "max_cost_usd": "0.01", "idempotency_key": "modal-gpu-test-003",
        "provider_evidence": provider_evidence_at_usage("1.00"),
    })
    another_backend = FakeBackend("modal_gpu")
    ProviderAdapter(None, None, another_backend, clock=lambda: 1000).submit(
        "owner-1", submission(above_internal_project_limit))
    assert another_backend.started == 1

    exhausted_outer_limit = prepare("owner-1", {
        "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
        "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
        "max_cost_usd": "0.01", "idempotency_key": "modal-gpu-test-004",
        "provider_evidence": provider_evidence_at_usage("30.00"),
    })
    with pytest.raises(AdapterError, match="provider_evidence_expired_or_exhausted"):
        ProviderAdapter(None, None, FakeBackend("modal_gpu"), clock=lambda: 1000).submit(
            "owner-1", submission(exhausted_outer_limit))

    with pytest.raises(AdapterError, match="invalid_arguments"):
        prepare("owner-1", {
            "workload": MODAL_GPU_WORKLOAD, "repository": GPU_CONTROL_REPOSITORY,
            "commit": MODAL_GPU_SOURCE_SHA, "parameters": {}, "runtime_seconds": 30,
            "max_cost_usd": "1.00", "idempotency_key": "modal-gpu-test-002",
            "provider_evidence": provider_evidence(),
        })
