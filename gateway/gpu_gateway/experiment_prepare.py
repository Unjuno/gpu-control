"""Prepare registered experiments through the Gateway owner and policy gates."""
from __future__ import annotations

from .experiment_api_contracts import PrepareInput, STATE_SUMMARY, envelope as _envelope
from .experiment_gpu_prepare import prepare_gpu_experiment
from .experiment_local_cpu_prepare import prepare_local_cpu_experiment
from .scopes import EXPERIMENTS_RUN
from .service import ExperimentService, Principal, digest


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
        return prepare_gpu_experiment(
            service, principal, request, workload, request_hash,
        )
    if workload.provider != "local_cpu":
        return _envelope(status="blocked", summary="現在、free_firstで実行できるCPU backendが有効ではありません。",
                         machine_state={"provider": workload.provider},
                         next_actions=["retry_later", "experiment_capabilities"],
                         blocker="LOCAL_CPU_BACKEND_UNAVAILABLE")
    return prepare_local_cpu_experiment(
        service, principal, request, workload, request_hash,
    )
