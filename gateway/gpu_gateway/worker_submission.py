from __future__ import annotations

from decimal import Decimal
import json
import logging
from typing import TYPE_CHECKING

from sqlalchemy import update

from .admission import evaluate_admission, load_local_cpu_policy
from .artifacts import inspect_artifact_storage
from .backend_contracts import Backend
from .config import load_workloads
from .contracts import PlanV2, plan_fingerprint
from .provider_selection import current_bound_candidate
from .registry import candidate_plan_authorization_kind, supports_candidate_execution
from .service import digest
from .store import _unset_json_value, runs

if TYPE_CHECKING:
    from .worker import Worker


logger = logging.getLogger("gpu_gateway.worker")


def submit_queued_job(worker: Worker, job: dict, now: int,
                      plan: dict, backend: Backend) -> bool:
    """Revalidate one claimed queued plan and persist its provider dispatch."""
    if job["was_queued"] is not True:
        return False
    registration = worker.registry.get(plan["provider"])
    enabled = registration is not None and registration.enabled(worker.settings)
    if not enabled:
        worker.finish(job, "failed", error="new_submissions_disabled")
        return True
    local_admission = job.get("admission")
    if local_admission is not None:
        validated_plan = None
        policy_valid = False
        try:
            validated_plan = PlanV2.model_validate_json(json.dumps(plan, allow_nan=False))
            policy = load_local_cpu_policy()
            decision = evaluate_admission(validated_plan, policy, now)
            policy_valid = (local_admission.get("mode") == "local_policy" and
                            decision.allowed and
                            decision.policy_digest == local_admission.get("policy_digest") and
                            decision.valid_until == local_admission.get("valid_until") and
                            plan_fingerprint(validated_plan) == job["fingerprint"] and
                            job["approved_until"] > now)
        except (OSError, ValueError, TypeError):
            policy_valid = False
        registry_valid, registry_error = (
            worker._current_local_registry_status(validated_plan)
            if validated_plan is not None else
            (False, "local_workload_registry_unavailable")
        )
        valid = policy_valid and registry_valid
        if not valid:
            reason = (registry_error if policy_valid else
                      "local_policy_revoked_before_start")
            refusal = worker._missing_backend_result(job, cleanup_pending=False)
            refusal["failure_code"] = reason
            worker.finish(job, "expired", refusal, error=reason)
            return True
    else:
        if plan.get("schema_version") == 2:
            try:
                bound_plan = PlanV2.model_validate_json(json.dumps(plan, allow_nan=False))
                current_workloads = load_workloads()
                binding_valid = (bound_plan.selection_binding is not None and
                                 plan_fingerprint(bound_plan) == job["fingerprint"] and
                                 job["approved_until"] > now and
                                 Decimal(plan["max_cost_usd"]) <= worker.settings.max_job_cost_usd)
                current = (current_bound_candidate(
                    worker.store, worker.settings, current_workloads, bound_plan, now=now,
                ) if binding_valid else None)
                binding_valid = binding_valid and current is not None and current.selected is not None
                registered = current_workloads.get(bound_plan.workload)
                if binding_valid and registered is not None:
                    # Transient trusted registry data for adapters. It is
                    # deliberately not accepted from or persisted in the
                    # client-authored PlanV2 envelope.
                    job["registered_workload_manifest"] = registered.model_dump(mode="json")
            except (OSError, ValueError, TypeError, KeyError, OverflowError):
                binding_valid = False
            if not binding_valid:
                refusal = worker._missing_backend_result(job, cleanup_pending=False)
                refusal["failure_code"] = "provider_evidence_stale"
                worker.finish(job, "expired", refusal, error="provider_evidence_stale")
                return True
        else:
            manifest = plan["workload_manifest"]
            if digest(plan) != job["fingerprint"]:
                worker.finish(job, "failed", error="plan_integrity_failed")
                return True
            if job["approved_until"] <= now:
                worker.finish(job, "expired", error="approval_expired_before_submission")
                return True
            if Decimal(plan["max_cost_usd"]) > worker.settings.max_job_cost_usd:
                worker.finish(job, "failed", error="current_operator_cost_limit")
                return True
            if plan["provider"] != "demo":
                if manifest["quote_expires_at"] <= now:
                    worker.finish(job, "expired", error="quote_expired_before_submission")
                    return True
                quote = Decimal(manifest["quoted_usd_per_hour"])
                if quote * Decimal(plan["runtime_seconds"]) / Decimal(3600) > Decimal(plan["max_cost_usd"]):
                    worker.finish(job, "failed", error="cost_limit")
                    return True
    if plan.get("selection_binding") is not None:
        registration = worker.registry.get(plan["provider"])
        authorization_kind = candidate_plan_authorization_kind(plan)
        paid_required = authorization_kind == "paid"
        if not supports_candidate_execution(registration, backend, plan):
            refusal = worker._missing_backend_result(job, cleanup_pending=False)
            failure = {
                "paid": "paid_execution_contract_unavailable",
                "credit": "credit_execution_contract_unavailable",
            }.get(authorization_kind, "candidate_backend_contract_unavailable")
            refusal["failure_code"] = failure
            worker.finish(job, "failed", refusal, error=failure)
            return True
        if plan["provider"] == "runpod" and authorization_kind in {"paid", "credit"}:
            refusal = worker._missing_backend_result(job, cleanup_pending=False)
            refusal["failure_code"] = "runpod_authorization_persistence_unavailable"
            worker.finish(job, "failed", refusal,
                        error="runpod_authorization_persistence_unavailable")
            return True
        if authorization_kind in {"paid", "credit"}:
            try:
                validator = (backend.validate_paid_authorization if authorization_kind == "paid" else
                             backend.validate_credit_authorization)
                authorized = validator(job) is True
            except Exception:
                authorized = False
            if not authorized:
                refusal = worker._missing_backend_result(job, cleanup_pending=False)
                failure = ("paid_authorization_invalid" if paid_required else
                           "credit_authorization_invalid")
                refusal["failure_code"] = failure
                worker.finish(job, "failed", refusal, error=failure)
                return True
    if plan["provider"] == "local_cpu":
        storage = inspect_artifact_storage(
            worker.settings.artifact_dir, worker.settings.artifact_min_free_bytes)
        if not storage["available"]:
            worker.finish(job, "failed", error="ARTIFACT_STORAGE_UNAVAILABLE")
            return True
    attempt = int(job.get("attempt") or 0) + 1
    runpod_candidate = (plan["provider"] == "runpod" and
                        plan.get("selection_binding") is not None)
    provider_lease = None
    if runpod_candidate:
        provider_lease = worker._reserve_runpod_account_lease(
            job, backend, attempt=attempt, now=now,
        )
        if provider_lease is None:
            latest = worker.store.read(job["id"])
            if latest and latest.get("cancel_requested") is True:
                worker.finish(job, "cancelled", error="cancelled_before_submission")
                return True
            refusal = worker._missing_backend_result(job, cleanup_pending=False)
            refusal["failure_code"] = "provider_account_lease_unavailable"
            worker.finish(job, "failed", refusal, error="provider_account_lease_unavailable")
            return True
        job["attempt"] = attempt
        job["submission_intent"] = worker.store.read(job["id"])["submission_intent"]
        intent = job["submission_intent"]
        moved = worker.store.transition_provider_account_lease_for_run(
            account_scope=provider_lease.account_scope, run_id=job["id"],
            owner=job["owner"], plan_fingerprint=job["fingerprint"],
            lease_token=provider_lease.lease_token, run_lease_token=job["lease_token"],
            core_plan_fingerprint=provider_lease.core_plan_fingerprint,
            authorization_id=provider_lease.authorization_id,
            expected_state="reserved", new_state="submitting", now=now,
        )
        if not moved:
            latest = worker.store.read(job["id"])
            if latest and latest.get("cancel_requested") is True:
                worker.store.transition_provider_account_lease_for_run(
                    account_scope=provider_lease.account_scope, run_id=job["id"],
                    owner=job["owner"], plan_fingerprint=job["fingerprint"],
                    lease_token=provider_lease.lease_token,
                    run_lease_token=job["lease_token"],
                    core_plan_fingerprint=provider_lease.core_plan_fingerprint,
                    authorization_id=provider_lease.authorization_id,
                    expected_state="reserved", new_state="released", now=now,
                )
                worker.finish(job, "cancelled", error="cancelled_before_submission")
                return True
            worker.update(job, error="provider_account_lease_claim_lost", lease_until=now + 30)
            return True
    else:
        intent = {"provider": plan["provider"], "owner": job["owner"], "run_id": job["id"],
                  "attempt": attempt, "plan_fingerprint": job["fingerprint"],
                  "phase": "dispatching", "created_at": now}
        if not worker.store.begin_submission(
                run_id=job["id"], owner=job["owner"],
                plan_fingerprint=job["fingerprint"],
                run_lease_token=job["lease_token"], attempt=attempt, intent=intent):
            latest = worker.store.read(job["id"])
            if latest and latest.get("cancel_requested") is True:
                worker.finish(job, "cancelled", error="cancelled_before_submission")
                return True
            logger.info("Lease lost before submission intent for run %s", job["id"])
            return True
        # Revalidate cancellation, approval expiry, and the worker lease
        # after persisting intent. This is the provider-dispatch
        # linearization point for runs without an account-wide lease.
        if not worker.store.confirm_submission_dispatch(
                run_id=job["id"], owner=job["owner"],
                plan_fingerprint=job["fingerprint"],
                run_lease_token=job["lease_token"], attempt=attempt, now=now,
                clock=worker.clock):
            latest = worker.store.read(job["id"])
            if latest and latest.get("cancel_requested") is True:
                worker.finish(job, "cancelled", error="cancelled_before_submission")
                return True
            if latest and latest.get("approved_until", 0) <= int(worker.clock()):
                worker.finish(job, "expired", error="approval_expired_before_submission")
                return True
            worker.update(job, state="submit_unknown",
                        error="submission_dispatch_claim_lost", lease_until=now + 5)
            return True
    try:
        if provider_lease is not None:
            handle = backend.start_candidate_bound_with_account_lease(
                job, provider_lease.request_challenge,
            )
        elif plan.get("selection_binding") is not None:
            handle = backend.start_candidate_bound(job)
        else:
            handle = backend.start(job)
        if not isinstance(handle, dict) or not handle:
            raise ValueError("Missing durable provider handle")
        json.dumps(handle, allow_nan=False)
    except Exception:
        # Some failures occur AFTER provider acceptance. No automatic retry.
        if provider_lease is not None:
            worker.store.transition_provider_account_lease_for_run(
                account_scope=provider_lease.account_scope, run_id=job["id"],
                owner=job["owner"], plan_fingerprint=job["fingerprint"],
                lease_token=provider_lease.lease_token, run_lease_token=job["lease_token"],
                core_plan_fingerprint=provider_lease.core_plan_fingerprint,
                authorization_id=provider_lease.authorization_id,
                expected_state="submitting", new_state="uncertain", now=now,
            )
        worker.update(job, state="submit_unknown", error="submission_outcome_unknown", lease_until=now + 5)
        logger.warning("Submission outcome unknown for run %s", job["id"])
        return True
    if provider_lease is not None:
        try:
            provider_job_id = backend.provider_job_id(handle)
        except Exception:
            provider_job_id = None
        if not isinstance(provider_job_id, str) or not provider_job_id or len(provider_job_id) > 512:
            worker.store.transition_provider_account_lease_for_run(
                account_scope=provider_lease.account_scope, run_id=job["id"],
                owner=job["owner"], plan_fingerprint=job["fingerprint"],
                lease_token=provider_lease.lease_token, run_lease_token=job["lease_token"],
                core_plan_fingerprint=provider_lease.core_plan_fingerprint,
                authorization_id=provider_lease.authorization_id,
                expected_state="submitting", new_state="uncertain", now=now,
            )
            worker.update(job, state="submit_unknown", error="provider_resource_identity_unavailable",
                        lease_until=now + 5)
            return True
        if not worker.store.transition_provider_account_lease_for_run(
                account_scope=provider_lease.account_scope, run_id=job["id"],
                owner=job["owner"], plan_fingerprint=job["fingerprint"],
                lease_token=provider_lease.lease_token, run_lease_token=job["lease_token"],
                core_plan_fingerprint=provider_lease.core_plan_fingerprint,
                authorization_id=provider_lease.authorization_id,
                expected_state="submitting", new_state="active",
                provider_job_id=provider_job_id, now=now):
            persisted_intent = intent | {"phase": "handle_persisted"}
            with worker.store.transaction() as connection:
                connection.execute(update(runs).where(
                    runs.c.id == job["id"],
                    _unset_json_value(runs.c.handle),
                ).values(handle=handle, submission_intent=persisted_intent))
            worker.update(job, state="submit_unknown",
                        error="provider_account_lease_transition_pending", lease_until=now + 5)
            return True
    # Persist a returned handle even if this worker lost its lease. This is
    # evidence of an already-started job, NOT authority to start another.
    persisted_intent = intent | {"phase": "handle_persisted"}
    with worker.store.transaction() as c:
        persisted = c.execute(update(runs).where(
            runs.c.id == job["id"],
            _unset_json_value(runs.c.handle),
        ).values(
            handle=handle, submission_intent=persisted_intent))
        if persisted.rowcount != 1:
            raise RuntimeError("provider handle was not durably persisted")
    worker.update(job, state="running", lease_until=now + 1, error="")
    return True
