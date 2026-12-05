"""Validate owner-selected plans before using the shared run persistence gate."""
from __future__ import annotations

from typing import TYPE_CHECKING

from jsonschema import Draft202012Validator, ValidationError as SchemaError
from sqlalchemy import select
from gpu_control.canonical_json import sha256_digest

from .admission import evaluate_admission, matches_registered_local_workload
from .contracts import PlanV2, plan_fingerprint, plan_payload
from .errors import GatewayError
from .provider_selection import current_bound_candidate
from .run_state import RUN_CLEANUP_STATE_COMPLETE
from .scopes import EXPERIMENTS_RUN
from .store import runs

if TYPE_CHECKING:
    from .service import ExperimentService, Principal


def prepare_bound_gpu_plan(service: ExperimentService, principal: Principal, plan: PlanV2,
                           idempotency_key: str, request_hash: str | None = None) -> dict:
    """Recheck the selected GPU workload and immutable provider evidence before persisting."""
    principal.require(EXPERIMENTS_RUN)
    if not isinstance(plan, PlanV2) or plan.selection_binding is None:
        raise GatewayError("invalid_plan", "A candidate-bound GPU plan is required")
    workload = service.workloads.get(plan.workload)
    if workload is None or not workload.requires_gpu or workload.provider != plan.provider:
        raise GatewayError("plan_changed", "The registered GPU workload changed", 409)
    try:
        Draft202012Validator(workload.parameter_schema).validate(plan.parameters)
        sha256_digest(plan.parameters)
    except (SchemaError, ValueError, TypeError):
        raise GatewayError("invalid_parameters", "Parameters do not match the registered schema") from None
    if workload.provider == "huggingface_space":
        _require_owned_external_artifact(service, principal, plan.parameters)
    if (plan.runtime_seconds > workload.max_runtime_seconds or
            plan.max_cost_usd < 0 or plan.max_cost_usd > workload.max_cost_usd):
        raise GatewayError("plan_changed", "Runtime or cost exceeds registered workload policy", 409)
    now = int(service.clock())
    current = current_bound_candidate(
        service.store, service.settings, service.workloads, plan, now=now)
    if current.selected is None:
        raise GatewayError("provider_evidence_stale",
                           "The exact selected GPU resource is no longer admissible", 409)
    payload = plan_payload(plan)
    request_hash = request_hash or sha256_digest({"plan": payload, "idempotency_key": idempotency_key})
    return service._persist_prepared_run(
        principal=principal, idempotency_key=idempotency_key,
        request_hash=request_hash, fingerprint=plan_fingerprint(plan),
        plan=payload, now=now,
    )


def _require_owned_external_artifact(service: ExperimentService, principal: Principal,
                                     parameters: dict) -> None:
    """Bind ZeroGPU evaluation to an exact private artifact from this owner's completed run."""
    expected = {
        "service": "huggingface_hub",
        "repo_id": parameters.get("artifact_repo_id"),
        "repo_type": "model",
        "path_in_repo": parameters.get("artifact_path"),
        "revision": parameters.get("artifact_revision"),
        "sha256": parameters.get("artifact_sha256"),
        "private": True,
    }
    with service.store.engine.connect() as connection:
        rows = connection.execute(select(runs).where(
            runs.c.owner == principal.owner,
            runs.c.state == "succeeded",
        ).order_by(runs.c.created_at.desc()).limit(100)).mappings()
        for row in rows:
            result = row.get("result")
            references = result.get("external_artifacts") if isinstance(result, dict) else None
            if (not isinstance(references, list) or
                    result.get("cleanup_state") != RUN_CLEANUP_STATE_COMPLETE):
                continue
            for reference in references:
                if (isinstance(reference, dict) and
                        all(reference.get(key) == value for key, value in expected.items()) and
                        reference.get("run_id") == row["id"] and
                        reference.get("source_sha") == row["plan"].get("source_sha")):
                    return
    raise GatewayError(
        "artifact_not_owned",
        "ZeroGPU evaluation requires an exact private artifact from a completed owned run",
        409,
    )


def prepare_local_plan(service: ExperimentService, principal: Principal, plan: PlanV2,
                       idempotency_key: str, policy: dict, decision,
                       request_hash: str | None = None) -> dict:
    """Revalidate operator-local CPU admission and persist it as distinct from Web approval."""
    principal.require(EXPERIMENTS_RUN)
    workload = service.workloads.get(plan.workload)
    if workload is None or workload.provider != "local_cpu":
        raise GatewayError("unknown_workload", "Use an operator-registered local CPU workload")
    if not matches_registered_local_workload(plan, service.workloads):
        raise GatewayError("plan_changed", "Plan source or registered workload changed", 409)
    try:
        Draft202012Validator(workload.parameter_schema).validate(plan.parameters)
        sha256_digest(plan.parameters)
    except (SchemaError, ValueError, TypeError):
        raise GatewayError("invalid_parameters", "Parameters do not match the registered schema") from None
    current = evaluate_admission(plan, policy, int(service.clock()))
    if (not current.allowed or not decision.allowed or current.policy_digest != decision.policy_digest or
            plan.authorization_policy_version != policy.get("version")):
        raise GatewayError("admission_denied", current.blocking_reason or "Admission decision changed", 409)
    payload = plan_payload(plan)
    request_hash = request_hash or sha256_digest({"plan": payload, "idempotency_key": idempotency_key})
    return service._persist_prepared_run(
        principal=principal, idempotency_key=idempotency_key,
        request_hash=request_hash, fingerprint=plan_fingerprint(plan), plan=payload,
        now=int(service.clock()), state="authorized", approved_until=current.valid_until or 0,
        admission={"mode": "local_policy", "policy_version": plan.authorization_policy_version,
                   "policy_digest": current.policy_digest, "valid_until": current.valid_until},
    )
