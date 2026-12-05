from __future__ import annotations

import argparse
import json
import logging
import secrets
import time
import uuid
from urllib.parse import quote

from jsonschema import SchemaError as InvalidSchema
from sqlalchemy import or_, select, update
from gpu_control.object_contracts import require_schema_version

from .backend_contracts import Backend
from .backend_factory import build_backends
from .config import Settings
from .workload_config import load_workloads, workload_registry_source
from .registry import default_registry
from .run_state import (
    PROVIDER_ACTIVE_RUN_STATES,
    RUN_CLEANUP_STATE_NOT_REQUIRED,
    RUN_CLEANUP_STATE_PENDING,
    RUN_CLEANUP_STATE_UNKNOWN,
    RUN_CLEANUP_STATE_VALUES,
    TERMINAL_RUN_STATES,
)
from .store import Store, control, runs
from .admission import matches_registered_local_workload
from .contracts import PlanV2, ResultV2, validate_candidate_gpu_success, validate_result_binding
from .health import HEARTBEAT_STALE_SECONDS, heartbeat_is_stale
from .worker_recovery import recover_claimed_job
from .worker_submission import submit_queued_job
from .worker_provider_evidence import ProviderEvidenceCollector
from .runpod_account_lease_coordinator import RunPodAccountLeaseCoordinator
from .worker_artifact_lifecycle import WorkerArtifactLifecycle
from . import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401


logger = logging.getLogger(__name__)
# Keep the historical module constant for callers while sharing its source.
WORKER_HEARTBEAT_STALE_SECONDS = HEARTBEAT_STALE_SECONDS


class Worker:
    """Short recoverable ticks, executed outside the HTTP request lifecycle.

    A stale submitting job is reconciled, never blindly retried. Unknown submissions
    keep their admission slot until an operator/provider supplies reliable evidence.
    """
    def __init__(self, store: Store, settings: Settings, backends: dict[str, Backend], clock=time.time, *, registry=None, role="worker"):
        if role not in {"worker", "supervisor"}:
            raise ValueError("unsupported worker role")
        self.store, self.settings, self.backends, self.clock = store, settings, backends, clock
        self.registry = default_registry() if registry is None else registry
        self.role = role
        self.artifact_lifecycle = WorkerArtifactLifecycle(store, settings, clock)
        self.provider_evidence = ProviderEvidenceCollector(
            store, settings, clock, role=role,
        )
        self.runpod_account_leases = RunPodAccountLeaseCoordinator(store.provider_account_leases, settings)

    @staticmethod
    def _current_local_registry_status(plan: PlanV2) -> tuple[bool, str | None]:
        source = workload_registry_source()
        if not source.configured:
            return False, "local_workload_registry_unavailable"
        try:
            current_workloads = load_workloads(source)
        except (OSError, InvalidSchema, ValueError, TypeError, RecursionError):
            return False, "local_workload_registry_unavailable"
        if not matches_registered_local_workload(plan, current_workloads):
            return False, "local_workload_changed_before_start"
        return True, None

    @staticmethod
    def _missing_backend_result(job: dict, *, cleanup_pending: bool) -> dict:
        """Persist an explicit failure envelope so lifecycle cleanup can recover."""
        plan = job["plan"]
        cleanup_state = RUN_CLEANUP_STATE_PENDING if cleanup_pending else RUN_CLEANUP_STATE_NOT_REQUIRED
        try:
            require_schema_version(
                plan.get("schema_version"), 2, "prepared run plan", error_type=ValueError,
            )
        except ValueError:
            return {"failure_code": "missing_backend_result", "cleanup_state": cleanup_state}
        return {
            "schema_version": 2,
            "run_id": job["id"],
            "source_sha": plan["source_sha"],
            "plan_fingerprint": job["fingerprint"],
            "provider": plan["provider"],
            "image_digest": plan.get("image_digest"),
            "simulation": False,
            "gpu_used": None,
            "device": None,
            "exit_code": None,
            "started_at": None,
            "finished_at": None,
            "runtime_seconds": None,
            "metrics": {},
            "checks": [],
            "checksum": None,
            "artifacts": [],
            "known_cost_usd": None,
            "cost_classification": "UNKNOWN",
            "cleanup_state": cleanup_state,
            "failure_code": "missing_backend_result",
        }

    def claim(self):
        now = int(self.clock())
        token = uuid.uuid4().hex
        with self.store.transaction() as c:
            control_row = self.store.lock_control(c)
            heartbeat_column = control.c.supervisor_seen_at if self.role == "supervisor" else control.c.worker_seen_at
            c.execute(update(control).where(control.c.id == 1).values({heartbeat_column.key: now}))
            states = list(PROVIDER_ACTIVE_RUN_STATES)
            if self.role == "worker":
                states.insert(0, "queued")
            eligible = runs.c.lease_until <= now
            if self.role == "supervisor" and heartbeat_is_stale(now, control_row["worker_seen_at"]):
                # A dead worker may leave a 120-second submission lease. Once its
                # heartbeat is stale, recovery may inspect that intent early, but
                # it still never calls start() for a non-queued job.
                eligible = or_(eligible, runs.c.state == "submitting")
            row = c.execute(select(runs).where(
                runs.c.state.in_(states),
                eligible,
            ).order_by(runs.c.lease_until, runs.c.created_at).limit(1).with_for_update()).mappings().first()
            if row is None:
                return None
            job = dict(row)
            changes = {"lease_until": now + 120, "lease_token": token}
            if job["state"] == "queued":
                changes.update(state="submitting", started_at=now)
            elif job["state"] == "submitting":
                changes["state"] = "submit_unknown"
            c.execute(update(runs).where(runs.c.id == job["id"]).values(**changes))
            job.update(changes)
            job["was_queued"] = row["state"] == "queued"
            return job

    def update(self, job: dict, **values):
        with self.store.transaction() as c:
            return c.execute(update(runs).where(runs.c.id == job["id"], runs.c.lease_token == job["lease_token"]).values(**values)).rowcount == 1

    def _terminal_record(self, job: dict, state: str, result=None, error=""):
        if state not in TERMINAL_RUN_STATES:
            raise ValueError("Invalid terminal state")
        record_version = 1
        if isinstance(job.get("plan"), dict) and job["plan"].get("schema_version") == 2:
            record_version = 2
            if result is not None:
                allowed_extra = {"logs", "logs_truncated", "failure_code", "candidate_receipt"}
                try:
                    if not isinstance(result, dict):
                        raise ValueError("result must be an object")
                    core = {key: value for key, value in result.items() if key in ResultV2.model_fields}
                    extras = {key: value for key, value in result.items() if key not in ResultV2.model_fields}
                    if set(extras) - allowed_extra:
                        raise ValueError("unexpected result fields")
                    validated_plan = PlanV2.model_validate_json(json.dumps(job["plan"], allow_nan=False))
                    validated_result = ResultV2.model_validate_json(json.dumps(core, allow_nan=False))
                    validate_result_binding(validated_plan, job["fingerprint"], validated_result)
                    if state == "succeeded" and (validated_result.exit_code != 0 or validated_result.simulation or
                                                   validated_result.provider == "local_cpu" and validated_result.gpu_used is not False):
                        raise ValueError("terminal result does not prove local CPU success")
                    if state == "succeeded" and validated_plan.selection_binding is not None:
                        validate_candidate_gpu_success(validated_result)
                    result = validated_result.model_dump(mode="json") | extras
                except (ValueError, TypeError, json.JSONDecodeError):
                    state, error = "failed", "result_integrity_failed"
                    result = {"failure_code": "result_integrity_failed"}
        if result is not None:
            raw = json.dumps(result, allow_nan=False).encode()
            if len(raw) > self.settings.max_output_bytes * 3:
                result = {"result_omitted": True, "reason": "result_size_limit"}
        return state, result, error, record_version

    def finish(self, job: dict, state: str, result=None, error=""):
        state, result, error, record_version = self._terminal_record(job, state, result, error)
        with self.store.transaction() as c:
            self.store.lock_control(c)
            row = c.execute(select(runs).where(
                runs.c.id == job["id"]
            ).with_for_update()).mappings().one()
            if row["lease_token"] != job["lease_token"] or row["state"] in TERMINAL_RUN_STATES:
                return
            cleanup_state = ((result or {}).get("cleanup_state", RUN_CLEANUP_STATE_UNKNOWN)
                             if isinstance(result, dict) else RUN_CLEANUP_STATE_UNKNOWN)
            if cleanup_state not in RUN_CLEANUP_STATE_VALUES:
                cleanup_state = RUN_CLEANUP_STATE_UNKNOWN
            values = dict(state=state, result=result, error=error,
                          finished_at=int(self.clock()),
                          cleanup_state=cleanup_state, record_version=record_version)
            c.execute(update(runs).where(
                runs.c.id == job["id"], runs.c.lease_token == job["lease_token"],
                runs.c.state.not_in(TERMINAL_RUN_STATES),
            ).values(**values))
            if row["slot_reserved"] and not self.store.release_finished_slot(
                    c, job["id"], job["lease_token"]):
                raise RuntimeError("Could not atomically release the current run slot")
            cleared = c.execute(update(runs).where(
                runs.c.id == job["id"], runs.c.lease_token == job["lease_token"],
            ).values(lease_until=0, lease_token=""))
            if cleared.rowcount != 1:
                raise RuntimeError("Could not clear the completed worker claim")

    def finish_after_provider_cleanup(self, job: dict, state: str, result: dict,
                                     error: str, lease_context) -> bool:
        if lease_context is None:
            self.finish(job, state, result, error)
            return True
        state, result, error, record_version = self._terminal_record(
            job, state, result, error)
        lease, provider_job_id = lease_context
        return self.runpod_account_leases.finish_after_provider_cleanup(
            job, lease, provider_job_id=provider_job_id,
            state=state, result=result, error=error, record_version=record_version,
            now=int(self.clock()),
        )

    def tick(self) -> bool:
        now = int(self.clock())
        self.artifact_lifecycle.prune_due(now)
        job = self.claim()
        if job is None:
            self.provider_evidence.collect_due_runpod(int(self.clock()))
            self.provider_evidence.collect_due_free_providers(int(self.clock()))
            return False
        now = int(self.clock())
        plan = job["plan"]
        backend = self.backends.get(plan["provider"])
        if backend is None:
            if job["was_queued"]:
                self.finish(job, "failed", error="provider_not_configured")
            else:
                self.update(job, error="provider_not_configured", lease_until=now + 30)
            return True
        if job["was_queued"]:
            return submit_queued_job(self, job, now, plan, backend)
        return recover_claimed_job(self, job, now, plan, backend)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--init-db", action="store_true")
    mode.add_argument("--check-db", action="store_true",
                      help="report schema migration status without modifying the database")
    mode.add_argument("--bootstrap-auth", action="store_true")
    mode.add_argument("--supervise", action="store_true",
                      help="run recovery-only ticks; never claim newly queued jobs")
    parser.add_argument("--bootstrap-auth-ttl", type=int, default=3600)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=3)
    args = parser.parse_args()
    settings = Settings.from_env()
    store = Store(settings.database_url)
    if args.check_db:
        from .migrations import migration_status
        status = migration_status(store.engine)
        print(json.dumps(status, sort_keys=True, allow_nan=False))
        store.engine.dispose()
        if not status["supported"]:
            raise SystemExit(1)
        return
    if args.init_db:
        store.initialize()
        return
    if args.bootstrap_auth:
        if settings.issuer:
            parser.error("bootstrap-auth is only available for built-in OAuth mode")
        if not 60 <= args.bootstrap_auth_ttl <= 86400:
            parser.error("bootstrap-auth-ttl must be between 60 and 86400 seconds")
        store.initialize()
        from .local_owner_auth import LocalOwnerAuth
        owner_auth = LocalOwnerAuth(store)
        if owner_auth.configured():
            parser.error("owner authentication is already configured")
        token = secrets.token_urlsafe(32)
        owner_auth.seed_bootstrap(token, ttl_seconds=args.bootstrap_auth_ttl)
        print(settings.public_url.rstrip("/") + "/auth/setup?token=" + quote(token, safe=""))
        return
    if args.poll_seconds < 0.5:
        parser.error("poll-seconds must be at least 0.5")
    worker = Worker(store, settings, build_backends(settings),
                    role="supervisor" if args.supervise else "worker")
    while True:
        worker.tick()
        if args.once:
            break
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()
