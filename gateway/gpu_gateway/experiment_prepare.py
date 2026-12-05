"""Prepare registered experiments through the Gateway owner and policy gates."""
from __future__ import annotations

from decimal import Decimal
import re

from .admission import evaluate_admission, load_local_cpu_policy, plan_for_workload
from .experiment_api_contracts import PrepareInput, STATE_SUMMARY, envelope as _envelope
from .scopes import EXPERIMENTS_RUN
from .artifacts import inspect_artifact_storage
from .service import ExperimentService, Principal, digest
from .provider_selection import plan_for_selected_gpu, select_registered_candidate
from gpu_control.hex import LOWERCASE_SHA256_FRAGMENT


def prepare_experiment(service: ExperimentService, principal: Principal, arguments: dict) -> dict:
    """Validate and persist one owner-scoped plan without dispatching provider work."""
    request = PrepareInput.model_validate(arguments)
    principal.require(EXPERIMENTS_RUN)
    request_payload = request.model_dump(mode="json")
    request_hash = digest(request_payload)
    existing = service.existing_prepare(principal, request_payload)
    if existing is not None:
        state = existing["state"]
        response_status = ("ok" if state in {"authorized", "succeeded"} else
                           "error" if state in {"failed", "cancelled", "expired"} else
                           "pending")
        next_actions = (
            ["approve_exact_plan_in_browser"] if state == "awaiting_approval" else
            ["experiment_submit"] if state == "authorized" else
            ["experiment_result"] if state == "succeeded" else
            ["experiment_status"]
        )
        blocker = "APPROVAL_REQUIRED" if state == "awaiting_approval" else None
        machine_state = {
            "run_id": existing["id"], "state": state,
            "plan_fingerprint": existing["fingerprint"],
        }
        binding = existing.get("plan", {}).get("selection_binding")
        if isinstance(binding, dict):
            machine_state["selection_binding"] = binding
        return _envelope(
            status=response_status,
            summary=STATE_SUMMARY.get(state, "既存の実験状態を確認しました。"),
            machine_state=machine_state,
            next_actions=next_actions,
            blocker=blocker,
            approved_plan=existing.get("plan"),
        )
    workload = service.workloads.get(request.workload)
    if workload is None:
        return _envelope(status="blocked", summary="このworkloadはoperator registryに登録されていません。",
                         machine_state={}, next_actions=["choose_registered_workload"],
                         blocker="WORKLOAD_NOT_REGISTERED")
    if workload.provider == "demo":
        return _envelope(status="blocked", summary="このworkloadはsimulation専用で、実験として実行できません。",
                         machine_state={"simulation": True}, next_actions=["choose_registered_workload"],
                         blocker="SIMULATION_ONLY")
    if (not workload.source_repository or not workload.source_sha or
            request.repository != workload.source_repository or request.commit != workload.source_sha):
        return _envelope(status="blocked", summary="要求されたrepository/commitが登録workloadのsource identityと一致しません。",
                         machine_state={"expected_repository": workload.source_repository or None,
                                        "expected_source_sha": workload.source_sha or None},
                         next_actions=["use_registered_source_identity"],
                         blocker="SOURCE_IDENTITY_MISMATCH")
    if request.requires_gpu is not None and request.requires_gpu != workload.requires_gpu:
        return _envelope(status="blocked", summary="要求されたGPU要件がoperator登録workloadの要件と一致しません。",
                         machine_state={"requires_gpu": workload.requires_gpu}, next_actions=["choose_registered_workload"],
                         blocker="DEVICE_REQUIREMENT_MISMATCH")
    if workload.requires_gpu:
        if request.runtime_seconds > workload.max_runtime_seconds:
            return _envelope(status="blocked", summary="runtimeがoperator登録上限を超えています。",
                             machine_state={"max_runtime_seconds": workload.max_runtime_seconds},
                             next_actions=["experiment_capabilities"], blocker="RUNTIME_LIMIT")
        if Decimal(request.max_cost_usd) > workload.max_cost_usd:
            return _envelope(status="blocked", summary="cost ceilingがoperator登録上限を超えています。",
                             machine_state={"max_cost_usd": str(workload.max_cost_usd)},
                             next_actions=["experiment_capabilities"], blocker="COST_LIMIT")
        requirements, decision, missing, evidence_status, _complete = select_registered_candidate(
            service.store, service.settings, name=request.workload,
            workload=workload, now=int(service.clock()),
            max_cost_usd=Decimal(request.max_cost_usd),
        )
        if requirements is None:
            return _envelope(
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
            return _envelope(
                status="blocked",
                summary="現在の署名済みprovider evidenceでは、このGPU要求を安全に満たせません。",
                machine_state={"requires_gpu": True, "provider": workload.provider,
                               "provider_evidence": evidence_status,
                               "selector_result": None if decision is None else decision.to_dict()},
                next_actions=["experiment_capabilities"], blocker=blocker,
            )
        if not re.fullmatch(LOWERCASE_SHA256_FRAGMENT, workload.image_digest):
            return _envelope(
                status="blocked",
                summary="GPU workloadは固定image digestなしでは承認planを作成できません。",
                machine_state={"requires_gpu": True, "provider": workload.provider},
                next_actions=["update_registered_workload"],
                blocker="IMMUTABLE_IMAGE_REQUIRED",
            )
        gpu_plan = plan_for_selected_gpu(
            name=request.workload, workload=workload,
            requirements=requirements, evidence=decision.selected,
            repository=request.repository, source_sha=request.commit,
            parameters=request.parameters, runtime_seconds=request.runtime_seconds,
            max_cost_usd=request.max_cost_usd,
        )
        prepared = service.prepare_bound_gpu(
            principal, gpu_plan, request.idempotency_key,
            request_hash=request_hash)
        return _envelope(
            status="pending", summary=STATE_SUMMARY[prepared["state"]],
            machine_state={"run_id": prepared["id"], "state": prepared["state"],
                           "plan_fingerprint": prepared["fingerprint"],
                           "selection_binding": gpu_plan.selection_binding.model_dump(mode="json")},
            next_actions=["approve_exact_plan_in_browser"],
            blocker="APPROVAL_REQUIRED",
            approved_plan=prepared["plan"],
        )
    if workload.provider != "local_cpu":
        return _envelope(status="blocked", summary="現在、free_firstで実行できるCPU backendが有効ではありません。",
                         machine_state={"provider": workload.provider},
                         next_actions=["retry_later", "experiment_capabilities"],
                         blocker="LOCAL_CPU_BACKEND_UNAVAILABLE")
    try:
        policy = load_local_cpu_policy()
        plan = plan_for_workload(workload_name=request.workload,
            workload_manifest=workload.model_dump(mode="json"),
            repository=request.repository, source_sha=request.commit,
            parameters=request.parameters, runtime_seconds=request.runtime_seconds,
            max_cost_usd=request.max_cost_usd, now=int(service.clock()), policy=policy)
        decision = evaluate_admission(plan, policy, int(service.clock()))
    except (OSError, ValueError, TypeError):
        return _envelope(status="blocked", summary="local CPU policyを安全に読み取れませんでした。",
                         machine_state={}, next_actions=["retry_later"],
                         blocker="LOCAL_CPU_POLICY_INVALID")
    if not decision.allowed:
        return _envelope(status="blocked", summary="operatorのlocal CPU admission policyがこのplanを許可しません。",
                         machine_state={"policy_version": policy.get("version"),
                                        "policy_digest": decision.policy_digest,
                                        "valid_until": decision.valid_until},
                         next_actions=["experiment_capabilities"],
                         blocker=decision.blocking_reason)
    registration = service.registry.get("local_cpu")
    if registration is None or not registration.enabled(service.settings):
        return _envelope(status="blocked", summary="local CPU worker backendが登録・有効化されていません。",
                         machine_state={"policy_digest": decision.policy_digest},
                         next_actions=["retry_later"], blocker="LOCAL_CPU_BACKEND_UNAVAILABLE")
    artifact_storage = inspect_artifact_storage(
        service.settings.artifact_dir, service.settings.artifact_min_free_bytes)
    if not artifact_storage["available"]:
        return _envelope(status="blocked", summary="local CPU実験の成果物ストレージを利用できません。",
                         machine_state={"artifact_storage": artifact_storage},
                         next_actions=["retry_later", "experiment_capabilities"],
                         blocker="ARTIFACT_STORAGE_UNAVAILABLE")
    prepared = service.prepare_local(
        principal, plan, request.idempotency_key, policy, decision,
        request_hash=request_hash)
    return _envelope(status="ok", summary=STATE_SUMMARY[prepared["state"]],
                     machine_state={"run_id": prepared["id"], "state": prepared["state"],
                                    "plan_fingerprint": prepared["fingerprint"],
                                    "policy_digest": decision.policy_digest,
                                    "valid_until": decision.valid_until},
                     next_actions=["experiment_submit"],
                     approved_plan=prepared["plan"])
