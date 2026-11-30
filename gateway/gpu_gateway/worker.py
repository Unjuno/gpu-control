from __future__ import annotations

import argparse
import json
import logging
import re
import secrets
import time
import uuid
from urllib.parse import quote

from jsonschema import SchemaError as InvalidSchema
from sqlalchemy import or_, select, update

from .artifacts import ArtifactStore, MAX_ARTIFACTS_PER_RUN, MAX_RUN_ARTIFACT_BYTES
from .backend_contracts import Backend, Observation, ProviderAccountLeaseRequest
from .backend_factory import build_backends
from .config import Settings, load_workloads, workload_registry_source
from .registry import default_registry
from .service import TERMINAL
from .store import Store, control, runs
from .admission import matches_registered_local_workload
from .contracts import PlanV2, ResultV2, validate_candidate_gpu_success, validate_result_binding
from .health import HEARTBEAT_STALE_SECONDS, heartbeat_is_stale
from .worker_recovery import recover_claimed_job
from .worker_submission import submit_queued_job
from .provider_evidence import build_signed_observation
from .runpod_inventory import (
    OBSERVATION_TTL_SECONDS,
    RUNPOD_CATALOG_SPEC_REVISION,
    SOURCE as RUNPOD_EVIDENCE_SOURCE,
    collect_runpod_inventory,
    default_client as runpod_evidence_client,
)
from .provider_account_scope import derive_provider_account_scope
from .free_provider_inventory import (
    HF_SPACE_SOURCE, HF_SPACE_SOURCE_REVISION, KAGGLE_SOURCE,
    KAGGLE_SOURCE_REVISION, collect_huggingface_space_inventory,
    collect_kaggle_inventory,
)
from . import _sites_provider_runtime as _provider_runtime_loader  # noqa: F401
from gpu_gateway._provider_runtime.kaggle_backend import KaggleBackend
from gpu_gateway._provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend
from gpu_control.hex import (
    LOWERCASE_HEX_64_FRAGMENT,
)


logger = logging.getLogger(__name__)
# Keep the historical module constant for callers while sharing its source.
WORKER_HEARTBEAT_STALE_SECONDS = HEARTBEAT_STALE_SECONDS
ARTIFACT_TTL_SECONDS = 30 * 24 * 3600
ARTIFACT_PRUNE_INTERVAL_SECONDS = 3600
PROVIDER_EVIDENCE_POLL_INTERVAL_SECONDS = 60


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
        self.last_artifact_prune_at = 0
        self.last_provider_evidence_attempt_at = 0
        self.last_free_provider_evidence_attempt_at = 0

    def _maybe_collect_runpod_evidence(self, now: int) -> None:
        """Poll catalog only from an explicitly enabled, idle normal worker."""
        if (self.role != "worker" or not self.settings.enable_runpod_evidence or
                not self.settings.runpod_api_key or
                now - self.last_provider_evidence_attempt_at < PROVIDER_EVIDENCE_POLL_INTERVAL_SECONDS):
            return
        try:
            workloads = load_workloads()
            if not any(workload.provider == "runpod" and workload.provider_resource_id and
                       workload.provider_data_center_id for workload in workloads.values()):
                return
            self.last_provider_evidence_attempt_at = now
            payload = collect_runpod_inventory(
                workloads, runpod_evidence_client(self.settings.runpod_api_key),
                observed_at=now, expires_at=now + OBSERVATION_TTL_SECONDS,
            )
            stored = self.store.read_provider_observation("runpod")
            version = (stored["version"] if stored else 0) + 1
            self.persist_provider_observation(
                provider="runpod", source=RUNPOD_EVIDENCE_SOURCE,
                source_revision=RUNPOD_CATALOG_SPEC_REVISION,
                version=version, expires_at=now + OBSERVATION_TTL_SECONDS,
                payload=payload, observed_at=now,
            )
        except Exception:
            # Provider polling is advisory and must never interrupt queue work.
            # Avoid exception text because HTTP/provider errors may include data.
            logger.warning("RunPod capability observation was not updated")

    def persist_provider_observation(self, *, provider: str, source: str,
                                     source_revision: str, version: int,
                                     expires_at: int, payload: dict,
                                     observed_at: int | None = None) -> bool:
        """Sign and persist one bounded read-only provider observation.

        Only the normal worker role can publish observations. Recovery supervisor
        ticks intentionally have no provider collection authority.
        """
        if self.role != "worker":
            raise RuntimeError("provider observations may only be published by the worker")
        private_key = self.settings.provider_evidence_signing_key_pem
        key_id = self.settings.provider_evidence_signing_key_id
        trusted_keys = self.settings.provider_evidence_trusted_keys
        if private_key is None or not key_id:
            raise RuntimeError("provider evidence signing is not configured")
        observed_at = int(self.clock()) if observed_at is None else observed_at
        envelope = build_signed_observation(
            provider=provider,
            source=source,
            source_revision=source_revision,
            version=version,
            observed_at=observed_at,
            expires_at=expires_at,
            payload=payload,
            key_id=key_id,
            private_key_pem=private_key,
        )
        return self.store.write_provider_observation(
            envelope, trusted_keys, now=observed_at)

    def _maybe_collect_free_provider_evidence(self, now: int) -> None:
        """Publish only authenticated included-quota evidence; never execute work."""
        if (self.role != "worker" or
                now - self.last_free_provider_evidence_attempt_at < PROVIDER_EVIDENCE_POLL_INTERVAL_SECONDS):
            return
        enabled = (self.settings.enable_kaggle_evidence or
                   self.settings.enable_huggingface_space_evidence)
        if not enabled:
            return
        self.last_free_provider_evidence_attempt_at = now
        try:
            workloads = load_workloads()
        except Exception:
            logger.warning("Free-provider capability observations were not updated")
            return
        jobs = []
        if self.settings.enable_kaggle_evidence:
            jobs.append((
                "kaggle", KAGGLE_SOURCE, KAGGLE_SOURCE_REVISION,
                lambda: collect_kaggle_inventory(
                    workloads, KaggleBackend(self.settings).quota_snapshot(),
                    observed_at=now, expires_at=now + OBSERVATION_TTL_SECONDS),
            ))
        if self.settings.enable_huggingface_space_evidence:
            jobs.append((
                "huggingface_space", HF_SPACE_SOURCE, HF_SPACE_SOURCE_REVISION,
                lambda: collect_huggingface_space_inventory(
                    workloads,
                    (space_backend := HuggingFaceSpaceBackend(self.settings)).quota_snapshot(),
                    verified_space_ids=space_backend.verified_space_ids(workloads),
                    observed_at=now, expires_at=now + OBSERVATION_TTL_SECONDS),
            ))
        for provider, source, revision, collect in jobs:
            try:
                payload = collect()
                stored = self.store.read_provider_observation(provider)
                version = (stored["version"] if stored else 0) + 1
                self.persist_provider_observation(
                    provider=provider, source=source, source_revision=revision,
                    version=version, expires_at=now + OBSERVATION_TTL_SECONDS,
                    payload=payload, observed_at=now,
                )
            except Exception:
                logger.warning("%s capability observation was not updated", provider)

    def _maybe_prune_artifacts(self, now: int) -> None:
        if (not self.settings.artifact_dir or
                now - self.last_artifact_prune_at < ARTIFACT_PRUNE_INTERVAL_SECONDS):
            return
        self.last_artifact_prune_at = now
        try:
            with self.store.engine.connect() as connection:
                rows = [dict(row) for row in connection.execute(
                    select(runs.c.id, runs.c.owner, runs.c.state, runs.c.result)).mappings()]
            removed = ArtifactStore(self.settings.artifact_dir).prune(rows, now=now)
            if removed["expired_files"] or removed["orphan_files"]:
                logger.info("Artifact retention removed expired=%d orphan=%d bytes=%d",
                            removed["expired_files"], removed["orphan_files"], removed["bytes_removed"])
        except Exception:
            # Retention maintenance must not stop queue processing. Retry on the
            # next interval; artifact reads still enforce expiry and digest.
            logger.exception("Artifact retention maintenance failed")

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

    def _persist_artifacts(self, job: dict, observation: Observation) -> dict | None:
        result = observation.result
        if result is None:
            if observation.artifacts:
                raise ValueError("artifacts require a result manifest")
            return None
        if not isinstance(result, dict) or result.get("artifacts") not in (None, []):
            raise ValueError("backend artifact metadata must be generated by the gateway")
        if len(observation.artifacts) > MAX_ARTIFACTS_PER_RUN:
            raise ValueError("artifact count limit exceeded")
        if any(not isinstance(item.data, bytes) for item in observation.artifacts):
            raise ValueError("artifact payload must be bytes")
        if sum(len(item.data) for item in observation.artifacts) > MAX_RUN_ARTIFACT_BYTES:
            raise ValueError("artifact total size limit exceeded")
        artifact_ids = [item.artifact_id for item in observation.artifacts]
        if len(set(artifact_ids)) != len(artifact_ids):
            raise ValueError("artifact IDs must be unique within a run")
        if not observation.artifacts:
            return result | {"artifacts": []}
        if not self.settings.artifact_dir:
            raise ValueError("artifact storage is not configured")
        now = int(self.clock())
        artifact_store = ArtifactStore(self.settings.artifact_dir)
        metadata = [artifact_store.put(
            job["owner"], job["id"], item.artifact_id, item.data,
            media_type=item.media_type, expires_at=now + ARTIFACT_TTL_SECONDS,
        ) for item in observation.artifacts]
        return result | {"artifacts": metadata}

    @staticmethod
    def _missing_backend_result(job: dict, *, cleanup_pending: bool) -> dict:
        """Persist an explicit failure envelope so lifecycle cleanup can recover."""
        plan = job["plan"]
        cleanup_state = "pending" if cleanup_pending else "not_required"
        if plan.get("schema_version") != 2:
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
            states = ["submitting", "submit_unknown", "running"]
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
        if state not in TERMINAL:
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
            if row["lease_token"] != job["lease_token"] or row["state"] in TERMINAL:
                return
            cleanup_state = ((result or {}).get("cleanup_state", "unknown") if isinstance(result, dict)
                             else "unknown")
            if cleanup_state not in {"not_required", "pending", "complete", "unknown"}:
                cleanup_state = "unknown"
            values = dict(state=state, result=result, error=error,
                          finished_at=int(self.clock()),
                          cleanup_state=cleanup_state, record_version=record_version)
            c.execute(update(runs).where(
                runs.c.id == job["id"], runs.c.lease_token == job["lease_token"],
                runs.c.state.not_in(TERMINAL),
            ).values(**values))
            if row["slot_reserved"] and not self.store.release_finished_slot(
                    c, job["id"], job["lease_token"]):
                raise RuntimeError("Could not atomically release the current run slot")
            cleared = c.execute(update(runs).where(
                runs.c.id == job["id"], runs.c.lease_token == job["lease_token"],
            ).values(lease_until=0, lease_token=""))
            if cleared.rowcount != 1:
                raise RuntimeError("Could not clear the completed worker claim")

    def _provider_lease_cleanup_context(self, job: dict, backend, handle: dict):
        intent = job.get("submission_intent")
        if not isinstance(intent, dict) or "account_scope" not in intent:
            return None
        if intent.get("provider") != "runpod" or job.get("plan", {}).get("provider") != "runpod":
            raise RuntimeError("provider account lease identity mismatch")
        provider_job_id = getattr(backend, "provider_job_id", None)
        if not callable(provider_job_id):
            raise RuntimeError("provider adapter cannot identify the leased resource")
        resource_id = provider_job_id(handle)
        if not isinstance(resource_id, str) or not resource_id or len(resource_id) > 512:
            raise RuntimeError("provider adapter returned an invalid resource identity")
        now = int(self.clock())
        lease = self.store.read_provider_account_lease_for_run(
            run_id=job["id"], owner=job["owner"], plan_fingerprint=job["fingerprint"],
            run_lease_token=job["lease_token"], now=now, provider="runpod",
        )
        if lease is None or lease.account_scope != intent.get("account_scope") or lease.provider_job_id != resource_id:
            raise RuntimeError("provider account lease does not match the cleanup resource")
        if lease.state == "active":
            changed = self.store.transition_provider_account_lease_for_run(
                account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
                plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
                run_lease_token=job["lease_token"],
                core_plan_fingerprint=lease.core_plan_fingerprint,
                authorization_id=lease.authorization_id, expected_state="active",
                new_state="cleanup_pending", now=now, provider_job_id=resource_id,
            )
            if not changed:
                raise RuntimeError("provider lease changed before cleanup")
            lease = lease.__class__(**(lease.__dict__ | {"state": "cleanup_pending"}))
        if lease.state != "cleanup_pending":
            raise RuntimeError("provider account lease is not ready for cleanup")
        return lease, resource_id

    def finish_after_provider_cleanup(self, job: dict, state: str, result: dict,
                                     error: str, lease_context) -> bool:
        if lease_context is None:
            self.finish(job, state, result, error)
            return True
        lease, resource_id = lease_context
        state, result, error, record_version = self._terminal_record(
            job, state, result, error)
        return self.store.finish_run_after_provider_cleanup(
            account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
            run_lease_token=job["lease_token"],
            core_plan_fingerprint=lease.core_plan_fingerprint,
            authorization_id=lease.authorization_id, provider_job_id=resource_id,
            cleanup_confirmed=True, state=state, result=result, error=error,
            record_version=record_version, now=int(self.clock()), provider="runpod",
        )

    def _reserve_runpod_account_lease(self, job: dict, backend, *, attempt: int, now: int):
        """Prepare and atomically persist the exact RunPod allocation challenge."""
        if not all(callable(getattr(backend, name, None)) for name in (
                "prepare_provider_account_lease", "start_candidate_bound_with_account_lease",
                "reconcile_candidate_bound_with_account_lease", "provider_job_id")):
            return None
        credential = self.settings.runpod_api_key
        account_scope_id = self.settings.runpod_account_scope_id
        try:
            hmac_key = self.settings.provider_account_scope_hmac_key
            request = backend.prepare_provider_account_lease(job)
        except Exception:
            return None
        if (not credential or not account_scope_id or hmac_key is None or
                not isinstance(request, ProviderAccountLeaseRequest) or
                not isinstance(request.core_plan_fingerprint, str) or
                re.fullmatch(LOWERCASE_HEX_64_FRAGMENT, request.core_plan_fingerprint) is None or
                not isinstance(request.authorization_id, str) or
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", request.authorization_id) is None or
                not isinstance(request.request_challenge, dict)):
            return None
        try:
            scope = derive_provider_account_scope("runpod", account_scope_id, hmac_key)
        except (TypeError, ValueError):
            return None
        return self.store.reserve_provider_account_lease_with_submission_intent(
            provider="runpod", account_scope=scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"],
            core_plan_fingerprint=request.core_plan_fingerprint,
            authorization_id=request.authorization_id, run_lease_token=job["lease_token"],
            attempt=attempt, request_challenge=request.request_challenge, now=now,
        )

    def _load_runpod_account_lease(self, job: dict, backend, *, now: int):
        intent = job.get("submission_intent")
        if (not isinstance(intent, dict) or intent.get("provider") != "runpod" or
                "account_scope" not in intent):
            return None
        if not callable(getattr(backend, "reconcile_candidate_bound_with_account_lease", None)):
            return None
        return self.store.read_provider_account_lease_for_run(
            run_id=job["id"], owner=job["owner"], plan_fingerprint=job["fingerprint"],
            run_lease_token=job["lease_token"], now=now, provider="runpod",
        )

    def _activate_runpod_lease_for_handle(self, job: dict, backend, handle: dict, *, now: int) -> bool:
        intent = job.get("submission_intent")
        if not isinstance(intent, dict) or "account_scope" not in intent:
            return True
        lease = self._load_runpod_account_lease(job, backend, now=now)
        if lease is None:
            return False
        try:
            resource_id = backend.provider_job_id(handle)
        except Exception:
            return False
        if not isinstance(resource_id, str) or not resource_id or len(resource_id) > 512:
            return False
        if lease.state in {"active", "cleanup_pending"}:
            return lease.provider_job_id == resource_id
        if lease.state not in {"submitting", "uncertain"}:
            return False
        return self.store.transition_provider_account_lease_for_run(
            account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
            run_lease_token=job["lease_token"],
            core_plan_fingerprint=lease.core_plan_fingerprint,
            authorization_id=lease.authorization_id, expected_state=lease.state,
            new_state="active", provider_job_id=resource_id, now=now, provider="runpod",
        )

    def tick(self) -> bool:
        now = int(self.clock())
        self._maybe_prune_artifacts(now)
        job = self.claim()
        if job is None:
            self._maybe_collect_runpod_evidence(int(self.clock()))
            self._maybe_collect_free_provider_evidence(int(self.clock()))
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
        from .local_oauth import LocalOAuth
        oauth = LocalOAuth(settings, store)
        if oauth.configured():
            parser.error("owner authentication is already configured")
        token = secrets.token_urlsafe(32)
        oauth.seed_bootstrap(token, ttl_seconds=args.bootstrap_auth_ttl)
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
