"""Durable, idempotent submission lifecycle for the Modal provider adapter."""
from __future__ import annotations

import hashlib
import re
import time
from typing import Any, Callable

from provider_adapter_contract import AdapterError
from mcp_result_contract import MCP_RESULT_SCHEMA_VERSION
from provider_adapter_core import provider_submission_failure_state, uncertain_submission_response


SAFE_PROVIDER_FAILURE_CODES = {
    "Kaggle worker token is not configured": "kaggle_token_not_configured",
    "Kaggle quota failed": "kaggle_quota_unavailable",
    "Kaggle quota returned invalid JSON": "kaggle_quota_invalid",
    "Kaggle quota returned an invalid object": "kaggle_quota_invalid",
    "Kaggle GPU quota is unknown or insufficient": "kaggle_quota_insufficient",
    "Kaggle latest snapshot failed": "kaggle_latest_snapshot_failed",
    "Kaggle latest snapshot returned invalid JSON": "kaggle_latest_snapshot_invalid",
    "Kaggle latest snapshot returned an invalid object": "kaggle_latest_snapshot_invalid",
    "Kaggle submission outcome unknown": "kaggle_submission_unknown",
    "Hugging Face ZeroGPU request state is unavailable": "provider_state_unavailable",
}


def submission_owner_binding(owner: str) -> str:
    return hashlib.sha256(owner.encode("utf-8")).hexdigest()


def public_submission_state(record: dict[str, Any]) -> Any:
    """Keep the adapter's internal dispatch claim behind the public run contract."""
    state = record.get("state", "queued")
    return "queued" if state == "claimed" else state


def queued_handle(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "provider": run["plan"]["provider"],
        "run_id": run["id"],
        "plan_fingerprint": run["fingerprint"],
        "transport": "modal_spawn_v1",
    }


def queued_response(run: dict[str, Any]) -> dict[str, Any]:
    provider = run["plan"]["provider"]
    return {
        "schema_version": MCP_RESULT_SCHEMA_VERSION,
        "status": "pending",
        "human_summary": ("上限付きModal GPU実験を受け付けました。"
                          if provider == "modal_gpu"
                          else "登録済み無料providerへの投入を受け付けました。"),
        "machine_state": {
            "run_id": run["id"], "state": "queued",
            "provider": provider,
            "provider_handle": queued_handle(run),
        },
        "next_allowed_actions": ["experiment_status", "experiment_cancel"],
        "blocking_reason": None,
    }


class ProviderSubmissionLifecycle:
    """Own submission claims, worker execution, timeout recovery and observation.

    The adapter supplies its durable stores, worker, Modal volume, service
    factory and clock. This keeps the lifecycle testable without initializing
    Modal while preserving those deployment-specific integrations.
    """

    def __init__(self, store, service_factory: Callable[[], Any], worker,
                 data_volume, *, clock: Callable[[], int] | None = None):
        self._store = store
        self._service_factory = service_factory
        self._worker = worker
        self._data_volume = data_volume
        self._clock = clock or (lambda: int(time.time()))

    def submit(self, owner: str, arguments: dict[str, Any]) -> dict[str, Any]:
        service = self._service_factory()
        run = service.validate_submission(owner, arguments)
        run_id = run["id"]
        binding = submission_owner_binding(owner)
        claim = {
            "schema_version": 1, "state": "claimed", "run_id": run_id,
            "provider": run["plan"]["provider"],
            "plan_fingerprint": run["fingerprint"],
            "owner_binding_sha256": binding, "claimed_at": self._clock(), "run": run,
        }
        inserted = self._store.put(run_id, claim, skip_if_exists=True)
        record = claim if inserted else self._store.get(run_id)
        if (not isinstance(record, dict) or record.get("owner_binding_sha256") != binding or
                record.get("plan_fingerprint") != run["fingerprint"] or
                record.get("provider") != run["plan"]["provider"]):
            raise AdapterError("submission_identity_conflict", 409)
        if inserted:
            try:
                self._worker.spawn(owner, arguments)
            except Exception:
                self._store.put(run_id, {**claim, "state": "uncertain",
                    "failure_stage": "worker_spawn", "error_code": "provider_submit_worker_spawn_unknown",
                    "uncertain_at": self._clock()})
                return uncertain_submission_response(run_id, run["plan"]["provider"])
        if record.get("state") == "submitted" and isinstance(record.get("response"), dict):
            return record["response"]
        if record.get("state") == "failed":
            raise AdapterError(str(record.get("error_code", "provider_operation_failed")), 503)
        if record.get("state") == "uncertain":
            return uncertain_submission_response(run_id, run["plan"]["provider"])
        return queued_response(run)

    def execute_worker(self, owner: str, arguments: dict[str, Any]) -> dict[str, Any]:
        run_id = arguments.get("run_id", "")
        failure_stage = "service_initialization"
        try:
            service = self._service_factory()
            failure_stage = "submission_validation"
            run = service.validate_submission(owner, arguments)
            failure_stage = "claim_verification"
            record = self._store.get(run_id)
            expected = {
                "owner_binding_sha256": submission_owner_binding(owner),
                "plan_fingerprint": run["fingerprint"],
            }
            if not isinstance(record, dict) or any(record.get(key) != value for key, value in expected.items()):
                raise RuntimeError("submission claim mismatch")
            self._store.put(run_id, {**record, "state": "running",
                                     "worker_started_at": self._clock()})
            failure_stage = "provider_submission"
            response = service.submit_validated(run)
            failure_stage = "submission_persistence"
            self._store.put(run_id, {**record, "state": "submitted", "response": response})
            self._data_volume.commit()
            return response
        except Exception as exc:
            from provider_adapter_contract import AdapterError as CoreAdapterError
            code = exc.code if isinstance(exc, CoreAdapterError) else SAFE_PROVIDER_FAILURE_CODES.get(
                str(exc), "provider_operation_failed")
            record = self._store.get(run_id, {})
            state = provider_submission_failure_state(failure_stage, code)
            if failure_stage in {"provider_submission", "submission_persistence"}:
                # Kaggle journals its exact source/version before push; preserve
                # it for recovery even if submission raises.
                try:
                    self._data_volume.commit()
                except Exception:
                    pass
            self._store.put(run_id, {
                **record, "state": state, "error_code": code,
                "failure_stage": failure_stage,
                "exception_type": type(exc).__name__[:64],
                **({"uncertain_at": self._clock()} if state == "uncertain" else {}),
            })
            return {"schema_version": 2, "status": "error", "code": code}

    def observe(self, owner: str, tool: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
        handle = arguments.get("provider_handle")
        if not isinstance(handle, dict) or handle.get("transport") != "modal_spawn_v1":
            return None
        run_id = arguments.get("run_id")
        record = self._store.get(run_id)
        if (not isinstance(record, dict) or
                record.get("owner_binding_sha256") != submission_owner_binding(owner) or
                record.get("plan_fingerprint") != handle.get("plan_fingerprint") or
                record.get("provider") != handle.get("provider")):
            raise AdapterError("provider_handle_mismatch", 409)
        if (record.get("state") == "failed" and
                provider_submission_failure_state(record.get("failure_stage", ""),
                                                  record.get("error_code", "")) == "uncertain"):
            record = {**record, "state": "uncertain", "uncertain_at": self._clock()}
            self._store.put(run_id, record)
        now = self._clock()
        if (record.get("state") == "claimed" and
                isinstance(record.get("claimed_at"), int) and
                now - record["claimed_at"] > 125):
            record = {**record, "state": "uncertain", "failure_stage": "worker_spawn",
                      "error_code": "provider_submit_worker_start_unknown", "uncertain_at": now}
            self._store.put(run_id, record)
        if (record.get("state") == "running" and
                isinstance(record.get("worker_started_at"), int) and
                now - record["worker_started_at"] > 125):
            record = {**record, "state": "uncertain", "failure_stage": "provider_submission",
                      "error_code": "provider_submit_worker_timeout", "uncertain_at": now}
            self._store.put(run_id, record)
        if record.get("state") == "uncertain":
            run = record.get("run")
            if (isinstance(run, dict) and run.get("id") == run_id and
                    run.get("fingerprint") == handle.get("plan_fingerprint") and
                    run.get("plan", {}).get("provider") == record.get("provider") and
                    record.get("owner_binding_sha256") == submission_owner_binding(owner)):
                try:
                    recovered = self._service_factory().reconcile_submission(run)
                except Exception:
                    recovered = None
                if isinstance(recovered, dict):
                    record = {**record, "state": "submitted", "response": recovered,
                              "reconciled_at": now}
                    self._store.put(run_id, record)
                    try:
                        self._data_volume.commit()
                    except Exception:
                        pass
            if record.get("state") == "uncertain":
                if tool == "experiment_cancel":
                    return {
                        "schema_version": MCP_RESULT_SCHEMA_VERSION, "status": "pending",
                        "human_summary": "provider受付が未確定のため、二重投入や誤った取消を避けて同じrunを照合中です。",
                        "machine_state": {"run_id": run_id, "state": "uncertain",
                                          "provider": record.get("provider"),
                                          "provider_resource_created": "unknown", "cleanup_state": "unknown"},
                        "next_allowed_actions": ["experiment_status"],
                        "blocking_reason": "SUBMISSION_OUTCOME_UNCONFIRMED",
                    }
                return uncertain_submission_response(run_id, str(record.get("provider", "unknown")))
        if record.get("state") == "failed":
            return {
                "schema_version": MCP_RESULT_SCHEMA_VERSION, "status": "error",
                "human_summary": "providerへの投入に失敗しました。",
                "machine_state": {"run_id": run_id, "state": "failed", "provider": record["provider"],
                                  "provider_resource_created": False, "cleanup_state": "confirmed"},
                "next_allowed_actions": [],
                "blocking_reason": str(record.get("error_code", "PROVIDER_OPERATION_FAILED")).upper(),
            }
        response = record.get("response")
        actual = response.get("machine_state", {}).get("provider_handle") if isinstance(response, dict) else None
        if isinstance(actual, dict):
            if actual.get("provider") == "kaggle":
                runtime_seconds = arguments.get("runtime_seconds")
                if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 1800:
                    raise AdapterError("provider_handle_mismatch", 409)
                recorded_runtime = actual.get("runtime_seconds")
                if recorded_runtime is not None and recorded_runtime != runtime_seconds:
                    raise AdapterError("provider_handle_mismatch", 409)
                actual = {**actual, "runtime_seconds": runtime_seconds}
            return self._service_factory().observe(tool, {**arguments, "provider_handle": actual})
        if tool == "experiment_cancel":
            return {
                "schema_version": MCP_RESULT_SCHEMA_VERSION, "status": "blocked",
                "human_summary": "provider投入処理中のため、状態確定後に取消を再試行してください。",
                "machine_state": {"run_id": run_id, "state": public_submission_state(record),
                                  "provider": record["provider"], "provider_handle": handle},
                "next_allowed_actions": ["experiment_status"],
                "blocking_reason": "SUBMISSION_IN_PROGRESS",
            }
        return {
            "schema_version": MCP_RESULT_SCHEMA_VERSION, "status": "pending",
            "human_summary": "provider投入処理中です。",
            "machine_state": {"run_id": run_id, "state": public_submission_state(record),
                              "provider": record["provider"], "provider_handle": handle},
            "next_allowed_actions": ["experiment_status", "experiment_cancel"],
            "blocking_reason": None,
        }
