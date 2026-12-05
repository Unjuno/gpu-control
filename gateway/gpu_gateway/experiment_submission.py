"""Exact-plan admission and atomic queue reservation for experiment submit."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

from sqlalchemy import select, update
from gpu_control.canonical_json import sha256_digest

from .admission import evaluate_admission, load_local_cpu_policy, matches_registered_local_workload
from .contracts import PlanV2, plan_fingerprint
from .errors import GatewayError
from .provider_selection import current_bound_candidate
from .registry import candidate_plan_authorization_kind
from .run_state import PROVIDER_ACTIVE_RUN_STATES, TERMINAL_RUN_STATES
from .scopes import EXPERIMENTS_RUN
from .store import control, runs

if TYPE_CHECKING:
    from .service import ExperimentService, Principal


def submit_experiment(service: ExperimentService, principal: Principal, run_id: str) -> dict:
    """Revalidate exact authorization/evidence and atomically reserve queue capacity."""
    principal.require(EXPERIMENTS_RUN)
    with service.store.transaction() as connection:
        admission = service.store.lock_control(connection)
        row = connection.execute(
            select(runs).where(runs.c.id == run_id, runs.c.owner == principal.owner)
        ).mappings().first()
        if row is None:
            raise GatewayError("not_found", "Experiment not found", 404)
        if row["state"] in {"queued", *PROVIDER_ACTIVE_RUN_STATES} | TERMINAL_RUN_STATES:
            return service._public_run(dict(row))
        if isinstance(row["plan"], dict) and row["plan"].get("selection_binding") is not None:
            try:
                candidate_plan = PlanV2.model_validate_json(json.dumps(row["plan"], allow_nan=False))
                if plan_fingerprint(candidate_plan) != row["fingerprint"]:
                    raise ValueError("stored plan fingerprint changed")
                revalidation = current_bound_candidate(
                    service.store, service.settings, service.workloads,
                    candidate_plan, now=int(service.clock()),
                    connection=connection, lock_observation=True,
                )
            except (ValueError, TypeError, KeyError, OverflowError):
                revalidation = None
            if revalidation is None or revalidation.selected is None:
                raise GatewayError(
                    "provider_evidence_stale",
                    "The exact approved GPU resource or its evidence changed", 409,
                )
        local_admission = row["admission"]
        if local_admission is not None:
            plan = None
            try:
                policy = load_local_cpu_policy()
                plan = PlanV2.model_validate_json(json.dumps(row["plan"], allow_nan=False))
                decision = evaluate_admission(plan, policy, int(service.clock()))
            except (OSError, ValueError, TypeError):
                decision = None
            if (local_admission.get("mode") != "local_policy" or decision is None or
                    not matches_registered_local_workload(plan, service.workloads) or
                    not decision.allowed or decision.policy_digest != local_admission.get("policy_digest") or
                    decision.valid_until != local_admission.get("valid_until") or
                    sha256_digest(row["plan"]) != row["fingerprint"]):
                raise GatewayError("admission_revoked", "Current local CPU policy no longer authorizes this plan", 409)
            if row["state"] != "authorized" or row["approved_until"] <= int(service.clock()):
                raise GatewayError("admission_expired", "Local CPU authorization has expired", 409)
        elif row["state"] != "approved" or row["approved_until"] <= int(service.clock()):
            raise GatewayError("approval_required", "Current Web approval of this exact plan is required", 409)
        provider = row["plan"]["provider"]
        registration = service.registry.get(provider)
        if registration is None:
            raise GatewayError("provider_unavailable", "Provider backend is not registered", 409)
        if not registration.enabled(service.settings):
            raise GatewayError("provider_disabled", "This provider is not enabled on the gateway", 409)
        is_candidate_bound = (isinstance(row["plan"], dict) and
                              row["plan"].get("selection_binding") is not None)
        if is_candidate_bound and not registration.supports_candidate_binding:
            raise GatewayError(
                "gpu_backend_unavailable",
                "Provider backend has not passed candidate-bound execution acceptance", 409,
            )
        if is_candidate_bound:
            authorization_kind = candidate_plan_authorization_kind(row["plan"])
            if authorization_kind == "paid" and not registration.supports_paid_execution:
                raise GatewayError(
                    "paid_authorization_required",
                    "Provider registration has not passed separately authorized paid execution acceptance", 409,
                )
            if authorization_kind == "credit" and not registration.supports_credit_execution:
                raise GatewayError(
                    "credit_authorization_required",
                    "Provider registration has not passed separately authorized credit use acceptance", 409,
                )
        if admission["active_count"] >= service.settings.max_inflight:
            raise GatewayError("concurrency_limit", "An experiment is already in flight", 409)
        connection.execute(update(control).where(control.c.id == 1).values(
            active_count=control.c.active_count + 1))
        connection.execute(update(runs).where(runs.c.id == run_id).values(
            state="queued", slot_reserved=True))
    return service._public_run(service.owned(principal, run_id))
