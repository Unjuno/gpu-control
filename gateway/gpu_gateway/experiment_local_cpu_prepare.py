"""Prepare operator-authorized local CPU experiments."""
from __future__ import annotations

from .admission import evaluate_admission, load_local_cpu_policy, plan_for_workload
from .artifacts import inspect_artifact_storage
from .experiment_api_contracts import PrepareInput, STATE_SUMMARY, envelope
from .service import ExperimentService, Principal
from .workload_config import Workload


def prepare_local_cpu_experiment(
    service: ExperimentService,
    principal: Principal,
    request: PrepareInput,
    workload: Workload,
    request_hash: str,
) -> dict:
    """Apply local CPU policy and resource gates before persisting the plan."""
    try:
        policy = load_local_cpu_policy()
        now = int(service.clock())
        plan = plan_for_workload(
            workload_name=request.workload,
            workload_manifest=workload.model_dump(mode="json"),
            repository=request.repository, source_sha=request.commit,
            parameters=request.parameters, runtime_seconds=request.runtime_seconds,
            max_cost_usd=request.max_cost_usd, now=now, policy=policy,
        )
        decision = evaluate_admission(plan, policy, now)
    except (OSError, ValueError, TypeError):
        return envelope(
            status="blocked", summary="local CPU policyを安全に読み取れませんでした。",
            machine_state={}, next_actions=["retry_later"],
            blocker="LOCAL_CPU_POLICY_INVALID",
        )
    if not decision.allowed:
        return envelope(
            status="blocked",
            summary="operatorのlocal CPU admission policyがこのplanを許可しません。",
            machine_state={"policy_version": policy.get("version"),
                           "policy_digest": decision.policy_digest,
                           "valid_until": decision.valid_until},
            next_actions=["experiment_capabilities"],
            blocker=decision.blocking_reason,
        )
    registration = service.registry.get("local_cpu")
    if registration is None or not registration.enabled(service.settings):
        return envelope(
            status="blocked", summary="local CPU worker backendが登録・有効化されていません。",
            machine_state={"policy_digest": decision.policy_digest},
            next_actions=["retry_later"], blocker="LOCAL_CPU_BACKEND_UNAVAILABLE",
        )
    artifact_storage = inspect_artifact_storage(
        service.settings.artifact_dir, service.settings.artifact_min_free_bytes,
    )
    if not artifact_storage["available"]:
        return envelope(
            status="blocked", summary="local CPU実験の成果物ストレージを利用できません。",
            machine_state={"artifact_storage": artifact_storage},
            next_actions=["retry_later", "experiment_capabilities"],
            blocker="ARTIFACT_STORAGE_UNAVAILABLE",
        )
    prepared = service.prepare_local(
        principal, plan, request.idempotency_key, policy, decision,
        request_hash=request_hash,
    )
    return envelope(
        status="ok", summary=STATE_SUMMARY[prepared["state"]],
        machine_state={"run_id": prepared["id"], "state": prepared["state"],
                       "plan_fingerprint": prepared["fingerprint"],
                       "policy_digest": decision.policy_digest,
                       "valid_until": decision.valid_until},
        next_actions=["experiment_submit"], approved_plan=prepared["plan"],
    )
