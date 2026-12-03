"""Read-only workload readiness and provider capability projection."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import re

from sqlalchemy import select

from .admission import evaluate_admission, load_local_cpu_policy, plan_for_workload
from .artifacts import inspect_artifact_storage
from .health import heartbeat_age, heartbeat_is_fresh
from .provider_selection import select_registered_candidate
from .run_schema import control
from .service import ExperimentService, Principal
from gpu_control.hex import LOWERCASE_SHA256_FRAGMENT


@dataclass(frozen=True)
class CapabilityResult:
    status: str
    summary: str
    machine_state: dict
    next_actions: list[str]
    blocker: str | None


def build_experiment_capabilities(service: ExperimentService, principal: Principal) -> CapabilityResult:
    """Describe workload-level readiness without treating configuration as capacity."""
    data = service.integrations(principal)
    now = int(service.clock())
    control_store_available = True
    try:
        with service.store.engine.connect() as connection:
            row = connection.execute(select(
                control.c.worker_seen_at, control.c.supervisor_seen_at,
                control.c.active_count,
            ).where(control.c.id == 1)).mappings().first()
    except Exception:
        # Keep capabilities read-only and fail closed, while distinguishing a
        # control-store outage from an online store with stopped workers.
        control_store_available = False
        row = None
    if row is None:
        # A reachable database without the singleton control row is not a
        # healthy admission store either.
        control_store_available = False

    worker_seen_at = row["worker_seen_at"] if row else 0
    supervisor_seen_at = row["supervisor_seen_at"] if row else 0
    worker_age = heartbeat_age(now, worker_seen_at)
    supervisor_age = heartbeat_age(now, supervisor_seen_at)
    worker_ready = heartbeat_is_fresh(now, worker_seen_at)
    supervisor_ready = heartbeat_is_fresh(now, supervisor_seen_at)
    active_count = row["active_count"] if row else None
    capacity_available = (
        control_store_available
        and type(active_count) is int
        and active_count >= 0
        and active_count < service.settings.max_inflight
    )

    local_policy = None
    local_policy_error = None
    try:
        local_policy = load_local_cpu_policy()
    except (OSError, ValueError, TypeError):
        local_policy_error = "LOCAL_CPU_POLICY_INVALID"

    enabled_providers = {provider["id"] for provider in data["providers"]
                         if provider["enabled"]}
    artifact_storage = inspect_artifact_storage(
        service.settings.artifact_dir, service.settings.artifact_min_free_bytes)
    resources = []
    for workload_info in data["workloads"]:
        name = workload_info["id"]
        workload = service.workloads[name]
        provider = workload.provider
        registration = service.registry.get(provider)
        provider_enabled = provider in enabled_providers
        blockers: list[str] = []
        if provider == "demo":
            availability = "simulation_only"
            provider_availability = "UNKNOWN"
            cost_classification = "LOCAL"
            additional_cost = "0"
            approval_mode = "none"
        elif provider == "local_cpu":
            cost_classification = "LOCAL"
            additional_cost = "0"
            approval_mode = "operator_local_policy"
            if not control_store_available:
                blockers.append("CONTROL_STORE_UNAVAILABLE")
            if not workload.source_repository or not workload.source_sha:
                blockers.append("SOURCE_IDENTITY_UNCONFIGURED")
            if local_policy_error:
                blockers.append(local_policy_error)
            elif local_policy is not None:
                try:
                    probe = plan_for_workload(
                        workload_name=name,
                        workload_manifest=workload.model_dump(mode="json"),
                        repository=workload.source_repository,
                        source_sha=workload.source_sha,
                        parameters={}, runtime_seconds=1,
                        max_cost_usd="0", now=now, policy=local_policy,
                    )
                    decision = evaluate_admission(probe, local_policy, now)
                    if not decision.allowed:
                        blockers.append(decision.blocking_reason or "LOCAL_CPU_POLICY_INVALID")
                except (KeyError, ValueError, TypeError):
                    blockers.append("LOCAL_CPU_POLICY_INVALID")
            if not provider_enabled:
                blockers.append("LOCAL_CPU_BACKEND_DISABLED")
            if not artifact_storage["available"]:
                blockers.append("ARTIFACT_STORAGE_UNAVAILABLE")
            if not worker_ready:
                blockers.append("WORKER_OFFLINE")
            if not supervisor_ready:
                blockers.append("RECOVERY_SUPERVISOR_OFFLINE")
            if not capacity_available:
                blockers.append("CONCURRENCY_UNAVAILABLE")
            availability = "queue_ready" if not blockers else "blocked"
            provider_availability = "AVAILABLE" if availability == "queue_ready" else "UNAVAILABLE"
        else:
            approval_mode = "browser"
            provider_availability = "UNAVAILABLE" if not provider_enabled else "UNKNOWN"
            additional_cost = None
            cost_classification = "UNKNOWN"
            quote_current = (workload.quoted_usd_per_hour is not None and
                             bool(workload.quote_reference) and
                             workload.quote_expires_at > now)
            if quote_current:
                cost_classification = "PAID"
                additional_cost = str(
                    workload.quoted_usd_per_hour * Decimal(workload.max_runtime_seconds) /
                    Decimal(3600)
                )
            if not provider_enabled:
                blockers.append("PROVIDER_DISABLED")
                availability = "blocked"
            else:
                blockers.append("PROVIDER_LIVE_ACCEPTANCE_REQUIRED")
                availability = "configured_unverified"

        candidate_selection = None
        if workload.requires_gpu:
            requirements, decision, missing_requirements, evidence_status, inventory_complete = select_registered_candidate(
                service.store.provider_observations, service.settings, name=name, workload=workload,
                now=now, max_cost_usd=workload.max_cost_usd,
            )
            cpu_alternatives = sorted(
                candidate_name for candidate_name, candidate_workload
                in service.workloads.items()
                if not candidate_workload.requires_gpu and
                candidate_workload.provider == "local_cpu"
            )
            alternatives = ([{"kind": "local_cpu_workload", "workload": item}
                             for item in cpu_alternatives] +
                            [{"kind": "paid_gpu_path",
                              "status": "unavailable_until_live_acceptance"}])
            if requirements is None:
                candidate_selection = {
                    "status": "not_evaluated",
                    "blocking_reason": "WORKLOAD_REQUIREMENTS_INCOMPLETE",
                    "missing_workload_requirements": missing_requirements,
                    "provider_evidence": "NOT_AVAILABLE",
                    "alternatives": alternatives,
                }
            else:
                decision_status = (
                    "candidate_selected" if decision is not None and decision.selected is not None else
                    "not_evaluated" if not inventory_complete else "blocked"
                )
                candidate_selection = {
                    "status": decision_status,
                    "blocking_reason": (None if decision is None or decision.blocking_reason is None else
                                        decision.blocking_reason.value),
                    "missing_workload_requirements": [],
                    "provider_evidence": evidence_status,
                    "workload_fingerprint": requirements.fingerprint(),
                    "selector_result": None if decision is None else decision.to_dict(),
                    "alternatives": alternatives,
                }

        resources.append({
            "workload": name,
            "provider": provider,
            "execution": registration.execution if registration else "unsupported",
            "availability": availability,
            # `availability` above is the Gateway submission state. Keep live
            # provider/resource evidence separate so configured-but-unverified
            # providers are never presented as available inventory.
            "provider_availability": provider_availability,
            "submission_available": availability == "queue_ready",
            "simulation": provider == "demo",
            "execution_capacity": "UNVERIFIED",
            "blocking_reasons": blockers,
            "source_repository": workload.source_repository or None,
            "source_sha": workload.source_sha or None,
            "requires_gpu": workload.requires_gpu,
            "gpu_model": workload.gpu if workload.requires_gpu else None,
            "gpu_vram_mib": None,
            "cpu_cores": workload.cpu,
            "memory_mib": workload.memory_mib,
            "max_runtime_seconds": workload.max_runtime_seconds,
            "max_cost_usd": "0" if provider in {"local_cpu", "demo"} else str(workload.max_cost_usd),
            "cost_classification": cost_classification,
            "additional_provider_cost_usd_at_max_runtime": additional_cost,
            "quote_reference": workload.quote_reference or None,
            "quote_expires_at": workload.quote_expires_at or None,
            "cost_scope": "Provider charge only; host, electricity and Gateway costs are excluded.",
            "quota_status": ("NOT_APPLICABLE_SIMULATION" if provider == "demo" else
                             "LOCAL_CAPACITY_UNVERIFIED" if provider == "local_cpu" else "UNKNOWN"),
            "configured_run_concurrency": service.settings.max_inflight,
            "approval_mode": approval_mode,
            "human_approval_required": approval_mode == "browser",
            "parameter_schema": workload.parameter_schema,
            **({"candidate_selection": candidate_selection}
               if candidate_selection is not None else {}),
        })

    submission_available = any(resource["submission_available"] for resource in resources)
    return CapabilityResult(
        status="ok" if submission_available else "blocked",
        summary=("現在受付可能な登録workloadを確認しました。" if submission_available else
                 "現在受付可能な実験環境はありません。blockerを確認してください。"),
        machine_state={
            "providers": data["providers"],
            "artifact_services": data["artifact_services"],
            "resources": resources,
            "control_store": {"available": control_store_available},
            "artifact_storage": artifact_storage,
            "worker": {"last_seen_at": worker_seen_at, "age_seconds": worker_age,
                       "ready": worker_ready},
            "recovery_supervisor": {"last_seen_at": supervisor_seen_at,
                                    "age_seconds": supervisor_age,
                                    "ready": supervisor_ready},
            "capacity": {"active_runs": active_count,
                         "max_concurrent_runs": service.settings.max_inflight,
                         "available": capacity_available},
        },
        next_actions=["experiment_prepare"] if submission_available else ["retry_later"],
        blocker=None if submission_available else "NO_QUEUEABLE_RESOURCE",
    )

