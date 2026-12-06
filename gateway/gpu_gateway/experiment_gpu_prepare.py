"""Prepare a registered GPU experiment from current provider evidence."""
from __future__ import annotations

from decimal import Decimal
import re

from .experiment_api_contracts import PrepareInput, STATE_SUMMARY, envelope
from .provider_selection import plan_for_selected_gpu, select_registered_candidate
from .service import ExperimentService, Principal
from .workload_config import Workload
from gpu_control.hex import LOWERCASE_SHA256_FRAGMENT


def prepare_gpu_experiment(
    service: ExperimentService,
    principal: Principal,
    request: PrepareInput,
    workload: Workload,
    request_hash: str,
) -> dict:
    """Revalidate current GPU requirements and persist one exact selected plan."""
    if request.runtime_seconds > workload.max_runtime_seconds:
        return envelope(
            status="blocked", summary="runtimeがoperator登録上限を超えています。",
            machine_state={"max_runtime_seconds": workload.max_runtime_seconds},
            next_actions=["experiment_capabilities"], blocker="RUNTIME_LIMIT",
        )
    if Decimal(request.max_cost_usd) > workload.max_cost_usd:
        return envelope(
            status="blocked", summary="cost ceilingがoperator登録上限を超えています。",
            machine_state={"max_cost_usd": str(workload.max_cost_usd)},
            next_actions=["experiment_capabilities"], blocker="COST_LIMIT",
        )

    requirements, decision, missing, evidence_status, _complete = select_registered_candidate(
        service.store, service.settings, name=request.workload,
        workload=workload, now=int(service.clock()),
        max_cost_usd=Decimal(request.max_cost_usd),
    )
    if requirements is None:
        return envelope(
            status="blocked",
            summary="GPU workloadの実行条件が未登録か不完全です。",
            machine_state={"requires_gpu": True, "provider": workload.provider,
                           "missing_workload_requirements": missing,
                           "provider_evidence": evidence_status},
            next_actions=["experiment_capabilities"],
            blocker="WORKLOAD_REQUIREMENTS_INCOMPLETE",
        )
    if decision is None or decision.selected is None:
        blocker = ("PROVIDER_EVIDENCE_UNAVAILABLE" if decision is None or
                   decision.blocking_reason is None else decision.blocking_reason.value)
        return envelope(
            status="blocked",
            summary="現在の署名済みprovider evidenceでは、このGPU要求を安全に満たせません。",
            machine_state={"requires_gpu": True, "provider": workload.provider,
                           "provider_evidence": evidence_status,
                           "selector_result": None if decision is None else decision.to_dict()},
            next_actions=["experiment_capabilities"], blocker=blocker,
        )
    if not re.fullmatch(LOWERCASE_SHA256_FRAGMENT, workload.image_digest):
        return envelope(
            status="blocked",
            summary="GPU workloadは固定image digestなしでは承認planを作成できません。",
            machine_state={"requires_gpu": True, "provider": workload.provider},
            next_actions=["update_registered_workload"],
            blocker="IMMUTABLE_IMAGE_REQUIRED",
        )

    plan = plan_for_selected_gpu(
        name=request.workload, workload=workload,
        requirements=requirements, evidence=decision.selected,
        repository=request.repository, source_sha=request.commit,
        parameters=request.parameters, runtime_seconds=request.runtime_seconds,
        max_cost_usd=request.max_cost_usd,
    )
    prepared = service.prepare_bound_gpu(
        principal, plan, request.idempotency_key, request_hash=request_hash,
    )
    return envelope(
        status="pending", summary=STATE_SUMMARY[prepared["state"]],
        machine_state={"run_id": prepared["id"], "state": prepared["state"],
                       "plan_fingerprint": prepared["fingerprint"],
                       "selection_binding": plan.selection_binding.model_dump(mode="json")},
        next_actions=["approve_exact_plan_in_browser"],
        blocker="APPROVAL_REQUIRED", approved_plan=prepared["plan"],
    )
