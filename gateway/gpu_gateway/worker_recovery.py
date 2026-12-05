from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

from sqlalchemy import update

from .backend_contracts import (
    Backend, InvalidProviderObservation, Observation, normalize_observation,
)
from .candidate_receipts import sign_adapter_candidate_receipt, verify_candidate_receipt
from .contracts import PlanV2
from .run_state import (
    RUN_CLEANUP_STATE_COMPLETE,
    RUN_CLEANUP_STATE_PENDING,
    TERMINAL_RUN_STATES,
)
from .sql_expressions import is_sql_or_json_null
from .run_schema import runs
from .worker_terminal_record import normalize_terminal_record

if TYPE_CHECKING:
    from .worker import Worker


logger = logging.getLogger("gpu_gateway.worker")


def recover_claimed_job(worker: Worker, job: dict, now: int,
                        plan: dict, backend: Backend) -> bool:
    """Recover submit identity, observe one job, persist results, and finalize cleanup."""
    try:
        handle = job["handle"]
        account_lease_intent = (isinstance(job.get("submission_intent"), dict) and
                                "account_scope" in job["submission_intent"])
        lease_activated = False
        if handle is None:
            intent = job.get("submission_intent")
            if intent is not None and (
                not isinstance(intent, dict) or intent.get("provider") != plan["provider"] or
                intent.get("owner") != job["owner"] or intent.get("run_id") != job["id"] or
                intent.get("plan_fingerprint") != job["fingerprint"] or
                type(intent.get("attempt")) is not int or intent["attempt"] < 1 or
                intent.get("phase") not in {"dispatching", "provider_call_started", "handle_persisted"}
            ):
                worker.update(job, state="submit_unknown", error="submission_intent_mismatch",
                            lease_until=now + 30)
                return True
            if account_lease_intent:
                lease = worker.runpod_account_leases.load_for_run(
                    job, backend, now=int(worker.clock()))
                if lease is None:
                    worker.update(job, state="submit_unknown", error="provider_account_lease_unavailable",
                                lease_until=now + 30)
                    return True
                if lease.state == "reserved":
                    # Reservation commits before the reserved→submitting
                    # transition, and provider create follows that transition.
                    # Therefore this durable state proves create never began;
                    # close it locally without depending on a provider lookup.
                    observed_at = int(worker.clock())
                    latest = worker.store.read(job["id"])
                    cancelled = latest is not None and latest.get("cancel_requested") is True
                    terminal_state = "cancelled" if cancelled else "failed"
                    failure_code = ("cancelled_before_submission" if cancelled
                                    else "provider_submission_not_started")
                    result = worker._missing_backend_result(job, cleanup_pending=False)
                    result["failure_code"] = failure_code
                    (terminal_state, result, failure_code,
                     record_version) = normalize_terminal_record(
                        job, terminal_state, result, failure_code,
                        max_output_bytes=worker.settings.max_output_bytes,
                    )
                    finished = worker.runpod_account_leases.finish_pre_submission_abort(
                        job, lease, state=terminal_state, result=result,
                        error=failure_code, record_version=record_version,
                        now=observed_at,
                    )
                    if finished:
                        return True
                    worker.update(job, state="submit_unknown",
                                error="provider_account_lease_abort_pending", lease_until=now + 5,
                                last_observed_at=observed_at)
                    return True
                try:
                    handle = backend.reconcile_candidate_bound_with_account_lease(
                        job, lease.request_challenge,
                    )
                except Exception:
                    if lease.state == "submitting":
                        worker.runpod_account_leases.transition(
                            job, lease, expected_state="submitting",
                            new_state="uncertain", now=int(worker.clock()),
                        )
                    raise
                if handle is None and lease.state == "submitting":
                    worker.runpod_account_leases.transition(
                        job, lease, expected_state="submitting",
                        new_state="uncertain", now=int(worker.clock()),
                    )
            else:
                handle = backend.reconcile(job)
            observed_at = int(worker.clock())
            if handle is None:
                worker.update(job, state="submit_unknown", error="operator_reconciliation_required",
                            lease_until=now + 30, last_observed_at=observed_at)
                return True
            if account_lease_intent:
                if not worker.runpod_account_leases.activate_for_handle(
                        job, backend, handle, now=int(worker.clock())):
                    worker.update(job, state="submit_unknown",
                                error="provider_account_lease_handle_mismatch",
                                lease_until=now + 30)
                    return True
                lease_activated = True
            intent = job.get("submission_intent")
            if isinstance(intent, dict):
                intent = intent | {"phase": "handle_persisted"}
            # Preserve newly discovered provider identity even if this
            # reconciliation call outlived its lease. The lease-fenced
            # state transition below decides whether this worker may act.
            with worker.store.transaction() as connection:
                connection.execute(update(runs).where(
                    runs.c.id == job["id"],
                    is_sql_or_json_null(runs.c.handle),
                ).values(handle=handle, submission_intent=intent))
            if not worker.update(job, state="running", error="", last_observed_at=observed_at):
                return True
        if account_lease_intent and not lease_activated:
            if not worker.runpod_account_leases.activate_for_handle(
                    job, backend, handle, now=int(worker.clock())):
                worker.update(job, state="submit_unknown", error="provider_account_lease_handle_mismatch",
                            lease_until=now + 30)
                return True
        latest = worker.store.read(job["id"])
        lifecycle_backend = all(callable(getattr(backend, name, None))
                                for name in ("capture", "cleanup", "is_clean"))
        if (lifecycle_backend and latest.get("result") is not None and
                latest.get("cleanup_state") == RUN_CLEANUP_STATE_PENDING):
            lease_context = worker.runpod_account_leases.cleanup_context(
                job, backend, handle, now=int(worker.clock()))
            backend.cleanup(handle)
            if backend.is_clean(handle) is not True:
                raise RuntimeError("cleanup receipt not confirmed")
            saved = dict(latest["result"])
            saved["cleanup_state"] = RUN_CLEANUP_STATE_COMPLETE
            intended = (latest.get("error", "").removeprefix("cleanup_pending:")
                        if isinstance(latest.get("error"), str) else "")
            if intended not in TERMINAL_RUN_STATES:
                intended = "cancelled" if latest["cancel_requested"] else "failed" if saved.get("exit_code") else "succeeded"
            failure_error = (saved.get("failure_code", "")
                             if intended == "failed" and isinstance(saved.get("failure_code"), str)
                             else "")
            if not worker.finish_after_provider_cleanup(job, intended, saved, failure_error, lease_context):
                raise RuntimeError("provider lease and run cleanup commit failed")
            return True
        overdue = now > job["started_at"] + plan["runtime_seconds"] + 60
        cancelling = latest["cancel_requested"] or overdue
        registration = worker.registry.get(plan["provider"])
        if cancelling and registration is not None and registration.supports_cancellation:
            backend.cancel(handle)
        observation_failure = None
        try:
            observation = normalize_observation(
                backend.capture(handle) if lifecycle_backend else backend.inspect(handle),
                expected_run_id=job["id"],
            )
        except InvalidProviderObservation as exc:
            if exc.terminal_state is None:
                raise
            # The provider result is untrusted, but its canonical terminal
            # state permits cleanup against the already-bound handle. Keep the
            # slot until cleanup independently confirms resource release.
            observation = Observation(exc.terminal_state)
            observation_failure = "provider_observation_invalid"
        observed_at = int(worker.clock())
        if observation.state == "running":
            worker.update(job, state="running", lease_until=now + 3,
                        error="cancellation_pending" if cancelling else "",
                        last_observed_at=observed_at)
        else:
            if plan.get("selection_binding") is not None and observation_failure is None:
                try:
                    verified = backend.validate_candidate_observation(job, observation) is True
                    verified_receipt = None
                    if verified and observation.state == "succeeded":
                        validated_plan = PlanV2.model_validate_json(json.dumps(plan, allow_nan=False))
                        if observation.candidate_receipt is None:
                            claims = backend.candidate_receipt_claims(handle, observation)
                            key_id, private_key = worker.settings.candidate_receipt_signer(
                                validated_plan.provider)
                            receipt_now = int(worker.clock())
                            receipt = sign_adapter_candidate_receipt(
                                private_key=private_key, key_id=key_id,
                                issued_at=receipt_now, expires_at=receipt_now + 300,
                                now=receipt_now, plan=validated_plan,
                                fingerprint=job["fingerprint"], run_id=job["id"],
                                result=observation.result, **claims,
                            )
                            observation = Observation(
                                observation.state, observation.result,
                                observation.artifacts, receipt,
                            )
                        verified_receipt = verify_candidate_receipt(
                            observation.candidate_receipt,
                            worker.settings.candidate_receipt_trusted_keys,
                            now=int(worker.clock()), plan=validated_plan,
                            fingerprint=job["fingerprint"], run_id=job["id"],
                            result=observation.result,
                        )
                except Exception:
                    verified = False
                if not verified:
                    result = worker._missing_backend_result(job, cleanup_pending=True)
                    result["failure_code"] = "candidate_result_evidence_invalid"
                    observation = Observation("failed", result)
                elif verified_receipt is not None:
                    result = dict(observation.result)
                    checks = result.get("checks", [])
                    if not isinstance(checks, list):
                        checks = []
                    result["checks"] = list(dict.fromkeys(
                        checks + ["candidate_resource_verified", "device_identity_verified"]))
                    result["candidate_receipt"] = verified_receipt
                    observation = Observation("succeeded", result, observation.artifacts,
                                              verified_receipt)
            state = "cancelled" if cancelling else observation.state
            terminal_error = observation_failure or ""
            if observation_failure is not None:
                state = "cancelled" if cancelling else "failed"
                observation_result = worker._missing_backend_result(
                    job, cleanup_pending=lifecycle_backend,
                )
                observation_result["failure_code"] = observation_failure
            elif observation.result is None:
                # No manifest means attached payloads cannot be trusted or
                # published. Still record a bound failure before cleanup so
                # recovery retains both the handle and admission slot.
                observation_result = worker._missing_backend_result(
                    job, cleanup_pending=lifecycle_backend)
                if state == "succeeded":
                    state = "failed"
            else:
                try:
                    observation_result = worker.artifact_lifecycle.persist_result_artifacts(
                        job, observation)
                except Exception:
                    # A full/unavailable artifact volume must not pin a
                    # terminal container and admission slot forever. Do not
                    # publish partial artifact metadata or report success.
                    logger.exception("Artifact persistence failed for run %s", job["id"])
                    if isinstance(observation.result, dict):
                        observation_result = observation.result | {
                            "artifacts": [],
                            "failure_code": "artifact_persistence_failed",
                        }
                    else:
                        observation_result = worker._missing_backend_result(
                            job, cleanup_pending=lifecycle_backend,
                        ) | {"failure_code": "artifact_persistence_failed"}
                    state = "failed"
                    terminal_error = "artifact_persistence_failed"
            if lifecycle_backend and observation_result is not None:
                # Persist the terminal evidence before deleting the container.
                if not worker.update(job, result=observation_result,
                                     cleanup_state=RUN_CLEANUP_STATE_PENDING,
                                   lease_until=now + 1, error="cleanup_pending:" + state,
                                   last_observed_at=observed_at):
                    raise RuntimeError("worker lease lost before result persistence")
                lease_context = worker.runpod_account_leases.cleanup_context(
                    job, backend, handle, now=int(worker.clock()))
                backend.cleanup(handle)
                if backend.is_clean(handle) is not True:
                    raise RuntimeError("cleanup receipt not confirmed")
                result = dict(observation_result)
                result["cleanup_state"] = RUN_CLEANUP_STATE_COMPLETE
                if not worker.finish_after_provider_cleanup(
                        job, state, result, terminal_error, lease_context):
                    raise RuntimeError("provider lease and run cleanup commit failed")
            else:
                if not worker.update(job, last_observed_at=observed_at):
                    return True
                worker.finish(job, state, observation_result, error=terminal_error)
    except Exception:
        # Observability failure does not prove completion and must not free a slot.
        latest = worker.store.read(job["id"])
        # Once terminal evidence has been persisted, preserve the intended
        # terminal state across cleanup failures. Timeout-triggered
        # cancellation does not set cancel_requested in the database, so
        # recovery cannot safely infer "cancelled" from that flag alone.
        cleanup_intent = (latest.get("error") if latest and
                          latest.get("cleanup_state") == RUN_CLEANUP_STATE_PENDING and
                          isinstance(latest.get("result"), dict) and
                          isinstance(latest.get("error"), str) and
                          latest["error"].startswith("cleanup_pending:") else None)
        worker.update(job, error=cleanup_intent or "provider_observation_or_cleanup_failed",
                    lease_until=now + 10)
        logger.exception("Observation/recovery needed for run %s", job["id"])
    return True
