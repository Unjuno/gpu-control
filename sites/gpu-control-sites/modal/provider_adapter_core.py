"""Stateless registered-provider protocol for the Modal adapter.

Sites/D1 owns plans, authorization and durable run state.  This module accepts
only reviewed fixed-provider manifests and returns an opaque handle that Sites
persists.  It deliberately has no database or arbitrary execution API.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Mapping

from workload_registry import WORKLOADS
from provider_catalog import PROVIDERS, PROVIDER_ROUTES
from provider_adapter_contract import (
    AdapterError, is_valid_run_id, result_envelope, validate_submission, prepare,
)
from provider_runtime.artifact_contract import PROVIDER_ARTIFACT_ID
from provider_runtime.huggingface_space_backend import ProviderStateUnavailable
from custom_training_plan import owner_training_profile_status
from owner_training_readiness_contract import OWNER_TRAINING_READINESS_FIELDS
from provider_adapter_capabilities_contract import (
    PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS,
    PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS,
)
from provider_adapter_observation import observe_provider

def provider_operation_failure_code(tool: str) -> str:
    """Keep retrieval failures distinct from execution and delegation failures."""
    if tool in {"experiment_artifact", "training_artifact", "training_checkpoint"}:
        return "artifact_retrieval_failed"
    return "provider_operation_failed"

def adapter_exception_response(error: Exception, verified_tool: str | None) -> tuple[str, int]:
    """Translate auth exceptions only before verification; bound provider errors."""
    if verified_tool is None:
        if isinstance(error, RuntimeError) and str(error) == "adapter auth is not configured":
            return "provider_not_configured", 503
        if isinstance(error, PermissionError):
            return "invalid_delegation", 401
        if isinstance(error, FileExistsError):
            return "delegation_replayed", 409
        if isinstance(error, ValueError):
            return "invalid_delegation", 400
    if isinstance(error, AdapterError):
        return error.code, error.status
    if isinstance(error, ProviderStateUnavailable):
        return "provider_state_unavailable", 503
    return provider_operation_failure_code(verified_tool or "unverified"), 503

def provider_submission_failure_state(failure_stage: str, error_code: str) -> str:
    """Classify only proven pre-submit failures as terminal.

    Once a provider submission request may have reached its service, a lost
    response is not evidence that no resource exists. Keep the run recoverable
    unless the adapter returned a stable error known to occur before submit.
    """
    if failure_stage not in {"provider_submission", "submission_persistence", "worker_spawn"}:
        return "failed"
    definitive = {
        "provider_not_configured",
        "provider_evidence_expired_or_exhausted",
        "kaggle_token_not_configured",
        "kaggle_quota_unavailable",
        "kaggle_quota_invalid",
        "kaggle_quota_insufficient",
        "kaggle_latest_snapshot_failed",
        "kaggle_latest_snapshot_invalid",
    }
    return "failed" if error_code in definitive else "uncertain"

def uncertain_submission_response(run_id: str, provider: str) -> dict[str, Any]:
    return result_envelope(
        status="pending",
        summary="provider受付結果が未確定です。同じrunの状態照会で受付記録を照合します。",
        state={"run_id": run_id, "state": "uncertain", "provider": provider,
               "submission_attempted": True, "provider_resource_created": "unknown",
               "cleanup_state": "unknown"},
        next_actions=["experiment_status"], blocker="SUBMISSION_OUTCOME_UNCONFIRMED",
    )

@dataclass
class ProviderAdapter:
    kaggle: Any
    huggingface: Any
    modal_gpu: Any = None
    clock: Any = time.time
    artifact_store: Any = None
    owner_training: Mapping[str, Any] | None = None

    def _backend(self, provider: str) -> Any:
        """Resolve a catalog route to this adapter's explicitly wired backend."""
        return {
            "kaggle": self.kaggle,
            "huggingface_space": self.huggingface,
            "modal_gpu": self.modal_gpu,
        }.get(provider)

    def capabilities(self) -> dict[str, Any]:
        owner_training = dict(self.owner_training or
            owner_training_profile_status({}, admission_enabled=False))
        adapter_workloads = [workload for workload in WORKLOADS.values()
            if workload.get("adapter_manifest") is not None and
            PROVIDER_ROUTES[workload["provider"]]["adapter_hosted"]]
        providers = []
        seen_providers = set()
        for workload in adapter_workloads:
            route_id = workload["provider"]
            if route_id in seen_providers:
                continue
            seen_providers.add(route_id)
            provider = PROVIDERS[PROVIDER_ROUTES[route_id]["provider"]]
            providers.append({
                "id": route_id,
                "configured": self._backend(route_id) is not None,
                "paid_fallback": provider.get("paid_fallback_allowed", False),
            })
        state = {"providers": providers,
            "workloads": [workload["id"] for workload in adapter_workloads],
            "owner_selected_training": owner_training}
        if (set(state) != set(PROVIDER_ADAPTER_CAPABILITY_STATE_FIELDS) or
                any(set(provider) != set(PROVIDER_ADAPTER_CAPABILITY_PROVIDER_FIELDS)
                    for provider in providers) or
                set(owner_training) != set(OWNER_TRAINING_READINESS_FIELDS)):
            raise AssertionError("provider adapter capabilities contract drift")
        return result_envelope(
            status="ok", summary="KaggleとHugging Faceの登録済み無料経路を確認しました。",
            state=state,
            next_actions=["experiment_prepare"],
        )

    def validate_submission(self, owner: str, arguments: object) -> dict[str, Any]:
        """Validate a submission without contacting an external provider."""
        now = int(self.clock())
        return validate_submission(owner, arguments, now)

    def submit_validated(self, run: Mapping[str, Any]) -> dict[str, Any]:
        """Perform the slow provider operation for an already validated run.

        The hosted adapter invokes this method in a durable background Modal
        Function.  Keeping validation separate lets the HTTP request return a
        bounded queued handle before Kaggle or Hugging Face CLI work begins.
        """
        provider = run["plan"]["provider"]
        backend = self._backend(provider)
        if backend is None:
            raise AdapterError("provider_not_configured", 503)
        handle = None
        if provider == "kaggle":
            handle = backend.reconcile(run)
        if handle is None:
            handle = backend.start(run)
        if not isinstance(handle, dict):
            raise AdapterError("provider_invalid_handle", 502)
        return result_envelope(
            status="pending", summary="登録済み無料providerへ投入しました。",
            state={"run_id": run["id"], "state": "running", "provider": provider,
                   "provider_handle": handle}, next_actions=["experiment_status", "experiment_cancel"],
        )

    def reconcile_submission(self, run: Mapping[str, Any]) -> dict[str, Any] | None:
        """Recover a provider handle after an ambiguous submission response.

        Backends must use an idempotent provider-side identity or a durable
        pre-submit journal. This method never calls ``start`` and therefore
        cannot silently create a second provider job.
        """
        provider = run.get("plan", {}).get("provider")
        backend = self._backend(provider)
        reconcile = getattr(backend, "reconcile", None)
        if not callable(reconcile):
            return None
        handle = reconcile(run)
        if handle is None:
            return None
        if (not isinstance(handle, dict) or handle.get("provider") != provider or
                handle.get("run_id") != run.get("id") or
                handle.get("plan_fingerprint") != run.get("fingerprint")):
            raise AdapterError("provider_reconciliation_handle_invalid", 502)
        return result_envelope(
            status="pending", summary="provider受付を同じrunへ復旧しました。",
            state={"run_id": run["id"], "state": "running", "provider": provider,
                   "provider_handle": handle},
            next_actions=["experiment_status", "experiment_cancel"],
        )

    def submit(self, owner: str, arguments: object) -> dict[str, Any]:
        return self.submit_validated(self.validate_submission(owner, arguments))

    def invoke(self, owner: str, tool: str, arguments: object) -> dict[str, Any]:
        if tool == "experiment_capabilities":
            if arguments != {}:
                raise AdapterError("invalid_arguments")
            return self.capabilities()
        if tool == "experiment_prepare":
            return prepare(owner, arguments)
        if tool == "experiment_submit":
            return self.submit(owner, arguments)
        if tool in {"experiment_status", "experiment_result", "experiment_cancel"}:
            return observe_provider(tool, arguments, backend_for=self._backend)
        if tool == "experiment_list":
            return result_envelope(status="ok", summary="永続run一覧はSites D1が管理します。",
                state={"count": 0}, next_actions=[], experiments=[])
        if tool == "experiment_artifact":
            if self.artifact_store is None:
                return result_envelope(status="blocked", summary="外部artifact取得経路が設定されていません。",
                    state={}, next_actions=["experiment_result"], blocker="ARTIFACT_RETRIEVAL_UNAVAILABLE")
            if (not isinstance(arguments, dict) or set(arguments) != {
                    "run_id", "artifact_id", "offset", "length", "provider_handle", "external_artifact"} or
                    arguments["artifact_id"] != PROVIDER_ARTIFACT_ID or
                    not is_valid_run_id(arguments["run_id"]) or
                    not isinstance(arguments["provider_handle"], dict) or
                    arguments["provider_handle"].get("run_id") != arguments["run_id"]):
                raise AdapterError("invalid_arguments")
            reference = arguments["external_artifact"]
            if not isinstance(reference, dict) or reference.get("run_id") != arguments["run_id"]:
                raise AdapterError("artifact_reference_mismatch", 409)
            chunk = self.artifact_store.read(
                reference, offset=arguments["offset"], max_bytes=arguments["length"])
            return result_envelope(status="ok", summary="外部artifactを固定revisionから再取得し検証しました。",
                state={"run_id": arguments["run_id"], **chunk}, next_actions=[])
        raise AdapterError("tool_not_supported", 404)
