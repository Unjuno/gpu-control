"""Validate and construct the fixed-provider adapter protocol contract.

This module owns canonical plan construction and validation before provider
operations. It has no network, persistence, or provider lifecycle effects.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping

from canonical_json import canonical_json_bytes
from provider_adapter_plan_contract import (
    PROVIDER_ADAPTER_PLAN_FIELDS, PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION,
)
from mcp_result_contract import MCP_RESULT_SCHEMA_VERSION, MCP_RESULT_STATUSES
from provider_runtime.artifact_parameters import is_provider_artifact_parameters
from workload_registry import WORKLOADS, KAGGLE_WORKLOAD, HF_WORKLOAD, MODAL_GPU_WORKLOAD

_RESULT_STATUSES = frozenset(MCP_RESULT_STATUSES)

MODAL_GPU_PROVIDER_USAGE_LIMIT_USD = "30.00"
MODAL_GPU_PROVIDER_USAGE_LIMIT_CENTS = 3000
REPOSITORY = WORKLOADS["kaggle_training"]["repository"]
SOURCE_SHA = WORKLOADS["kaggle_training"]["source_sha"]
GPU_CONTROL_REPOSITORY = WORKLOADS["modal_gpu_canary"]["repository"]
MODAL_GPU_SOURCE_SHA = WORKLOADS["modal_gpu_canary"]["source_sha"]
MODAL_GPU_IMAGE_DIGEST = WORKLOADS["modal_gpu_canary"]["adapter_manifest"]["image_digest"]
MODAL_GPU_PROVIDER_RESOURCE_ID = WORKLOADS["modal_gpu_canary"]["adapter_manifest"]["provider_resource_id"]
_RUN_ID = re.compile(r"^[0-9a-f]{32}$")
_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
_IDEMPOTENCY = re.compile(r"^[A-Za-z0-9_.:-]{8,128}$")
_ZERO_COST = re.compile(r"^0(?:\.0{1,6})?$")
HF_ARTIFACT_REPOSITORY = WORKLOADS["huggingface_evaluation"]["artifact_repository"]


def is_valid_run_id(value: object) -> bool:
    return isinstance(value, str) and _RUN_ID.fullmatch(value) is not None


def _is_zero_cost(value: object) -> bool:
    return isinstance(value, str) and _ZERO_COST.fullmatch(value) is not None


class AdapterError(RuntimeError):
    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def canonical(value: Any) -> bytes:
    try:
        return canonical_json_bytes(value)
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise AdapterError("invalid_arguments") from exc


def _fingerprint(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def result_envelope(*, status: str, summary: str, state: Mapping[str, Any],
                    next_actions: list[str], blocker: str | None = None,
                    **extra: Any) -> dict[str, Any]:
    if status not in _RESULT_STATUSES:
        raise AdapterError("invalid_result_status")
    return {
        "schema_version": MCP_RESULT_SCHEMA_VERSION, "status": status, "human_summary": summary,
        "machine_state": dict(state), "next_allowed_actions": next_actions,
        "blocking_reason": blocker, **extra,
    }


def _validate_prepare(arguments: object) -> dict[str, Any]:
    required = {"workload", "repository", "commit", "parameters",
                "runtime_seconds", "max_cost_usd", "idempotency_key"}
    allowed_shapes = {frozenset(required), frozenset(required | {"provider_evidence"})}
    if not isinstance(arguments, dict) or frozenset(arguments) not in allowed_shapes:
        raise AdapterError("invalid_arguments")
    if (not isinstance(arguments["idempotency_key"], str) or
            _IDEMPOTENCY.fullmatch(arguments["idempotency_key"]) is None or
            type(arguments["runtime_seconds"]) is not int or
            not isinstance(arguments["parameters"], dict)):
        raise AdapterError("invalid_arguments")
    workload = arguments["workload"]
    if workload == KAGGLE_WORKLOAD:
        if (arguments["repository"] != REPOSITORY or arguments["commit"] != SOURCE_SHA or
                "provider_evidence" in arguments or
                not _is_zero_cost(arguments["max_cost_usd"]) or
                arguments["parameters"] or not 1 <= arguments["runtime_seconds"] <=
                WORKLOADS["kaggle_training"]["runtime_seconds"]):
            raise AdapterError("invalid_arguments")
    elif workload == HF_WORKLOAD:
        parameters = arguments["parameters"]
        if (arguments["repository"] != REPOSITORY or arguments["commit"] != SOURCE_SHA or
                "provider_evidence" in arguments or
                not _is_zero_cost(arguments["max_cost_usd"]) or
                not 1 <= arguments["runtime_seconds"] <=
                WORKLOADS["huggingface_evaluation"]["runtime_seconds"] or
                not is_provider_artifact_parameters(
                    parameters, allowed_repositories=(HF_ARTIFACT_REPOSITORY,))):
            raise AdapterError("invalid_arguments")
    elif workload == MODAL_GPU_WORKLOAD:
        evidence = arguments.get("provider_evidence")
        if (arguments["repository"] != GPU_CONTROL_REPOSITORY or
                arguments["commit"] != MODAL_GPU_SOURCE_SHA or
                arguments["max_cost_usd"] != WORKLOADS["modal_gpu_canary"]["cost_ceiling_usd"] or
                arguments["parameters"] or
                arguments["runtime_seconds"] != WORKLOADS["modal_gpu_canary"]["runtime_seconds"] or
                not isinstance(evidence, dict) or
                set(evidence) != {"schema_version", "workspace", "environment", "usage_limit_usd",
                                  "credits_used_usd", "charges_usd", "gpu", "hourly_price_usd",
                                  "price_source", "verified_at", "expires_at", "evidence_id"} or
                evidence["schema_version"] != 1 or evidence["workspace"] != "unjuno" or
                evidence["environment"] != "main" or
                evidence["usage_limit_usd"] != MODAL_GPU_PROVIDER_USAGE_LIMIT_USD or
                not isinstance(evidence["credits_used_usd"], str) or
                re.fullmatch(r"(?:0|[1-9][0-9]*)\.[0-9]{2}", evidence["credits_used_usd"]) is None or
                not isinstance(evidence["charges_usd"], str) or
                re.fullmatch(r"(?:0|[1-9][0-9]*)\.[0-9]{2}", evidence["charges_usd"]) is None or
                evidence["gpu"] != "T4" or not isinstance(evidence["hourly_price_usd"], str) or
                re.fullmatch(r"0\.[0-9]{6}", evidence["hourly_price_usd"]) is None or
                float(evidence["hourly_price_usd"]) <= 0 or evidence["price_source"] != "https://modal.com/pricing" or
                type(evidence["verified_at"]) is not int or type(evidence["expires_at"]) is not int or
                evidence["verified_at"] < 0 or evidence["expires_at"] <= evidence["verified_at"] or
                evidence["expires_at"] - evidence["verified_at"] > 3600 or
                not isinstance(evidence["evidence_id"], str) or
                re.fullmatch(r"[0-9a-f]{64}", evidence["evidence_id"]) is None):
            raise AdapterError("invalid_arguments")
        evidence_body = {key: value for key, value in evidence.items() if key != "evidence_id"}
        if hashlib.sha256(canonical(evidence_body)).hexdigest() != evidence["evidence_id"]:
            raise AdapterError("invalid_arguments")
    else:
        raise AdapterError("workload_not_registered", 404)
    return arguments


def _manifest(workload: str) -> dict[str, Any]:
    for item in WORKLOADS.values():
        if item["id"] == workload and isinstance(item.get("adapter_manifest"), dict):
            return dict(item["adapter_manifest"])
    raise AdapterError("workload_not_registered", 404)


def prepare(owner: str, arguments: object) -> dict[str, Any]:
    args = _validate_prepare(arguments)
    manifest = _manifest(args["workload"])
    plan = {
        "schema_version": 2, "workload": args["workload"],
        "provider": manifest["provider"], "repository": args["repository"],
        "source_sha": args["commit"], "parameters": args["parameters"],
        "runtime_seconds": args["runtime_seconds"], "max_cost_usd": args["max_cost_usd"],
        "known_cost_usd": "0" if manifest["provider"] != "modal_gpu" else None,
        "cost_classification": "FREE_QUOTA" if manifest["provider"] != "modal_gpu" else "PAID_BOUNDED",
        "paid_fallback_allowed": False, "image_digest": manifest.get("image_digest"),
        "provider_evidence": args.get("provider_evidence"),
        "workload_manifest": manifest,
        "owner_binding_sha256": hashlib.sha256(owner.encode("utf-8")).hexdigest(),
    }
    fingerprint = _fingerprint(plan)
    run_id = hashlib.sha256(canonical({
        "version": 1, "owner": owner, "idempotency_key": args["idempotency_key"],
        "plan_fingerprint": fingerprint,
    })).hexdigest()[:32]
    return result_envelope(
        status="ok", summary=("上限付きModal GPU実験planを準備しました。" if manifest["provider"] == "modal_gpu"
                              else "無料枠だけを使う登録済み実験planを準備しました。"),
        state={"run_id": run_id, "state": "prepared", "plan_fingerprint": fingerprint},
        next_actions=["experiment_submit"], approved_plan=plan,
    )


def validate_submission(owner: str, arguments: object, now: int) -> dict[str, Any]:
    if not isinstance(arguments, dict):
        raise AdapterError("invalid_arguments")
    required = {"run_id", "plan_fingerprint", "approved_plan", "authorization"}
    if frozenset(arguments) not in {frozenset(required), frozenset(required | {"zero_gpu_completion"})}:
        raise AdapterError("invalid_arguments")
    run_id, fingerprint = arguments["run_id"], arguments["plan_fingerprint"]
    plan, authorization = arguments["approved_plan"], arguments["authorization"]
    expected_keys = set(PROVIDER_ADAPTER_PLAN_FIELDS)
    if (not is_valid_run_id(run_id) or
            not isinstance(fingerprint, str) or _FINGERPRINT.fullmatch(fingerprint) is None or
            not isinstance(plan, dict) or set(plan) != expected_keys or _fingerprint(plan) != fingerprint or
            plan.get("workload") not in {KAGGLE_WORKLOAD, HF_WORKLOAD, MODAL_GPU_WORKLOAD} or
            plan.get("workload_manifest") != _manifest(plan.get("workload")) or
            plan.get("provider") != plan["workload_manifest"]["provider"] or
            plan.get("image_digest") != plan["workload_manifest"].get("image_digest") or
            plan.get("schema_version") != PROVIDER_ADAPTER_PLAN_SCHEMA_VERSION or plan.get("paid_fallback_allowed") is not False or
            ((plan.get("provider") == "modal_gpu" and (plan.get("max_cost_usd") != WORKLOADS["modal_gpu_canary"]["cost_ceiling_usd"] or
              plan.get("known_cost_usd") is not None or plan.get("cost_classification") != "PAID_BOUNDED")) or
             (plan.get("provider") != "modal_gpu" and (not _is_zero_cost(plan.get("max_cost_usd")) or
              plan.get("known_cost_usd") != "0" or plan.get("cost_classification") != "FREE_QUOTA"))) or
            plan.get("owner_binding_sha256") != hashlib.sha256(owner.encode("utf-8")).hexdigest() or
            not isinstance(authorization, dict) or
            set(authorization) != {"authorization_id", "source", "authorized_at", "expires_at"} or
            not isinstance(authorization["authorization_id"], str) or
            re.fullmatch(r"[0-9a-f]{32}", authorization["authorization_id"]) is None or
            authorization["source"] != "chatgpt_mcp_write_confirmation" or
            type(authorization["authorized_at"]) is not int or
            type(authorization["expires_at"]) is not int or
            authorization["authorized_at"] > now or authorization["expires_at"] < now or
            authorization["expires_at"] - authorization["authorized_at"] > 600):
        raise AdapterError("plan_or_authorization_invalid", 409)
    zero_gpu_completion = arguments.get("zero_gpu_completion")
    if plan["provider"] == "huggingface_space":
        if (not isinstance(zero_gpu_completion, dict) or
                set(zero_gpu_completion) != {"request_id", "capability", "expires_at"} or
                zero_gpu_completion.get("request_id") != f"{run_id}-{fingerprint[:12]}" or
                not isinstance(zero_gpu_completion.get("capability"), str) or
                re.fullmatch(r"[0-9a-f]{64}", zero_gpu_completion["capability"]) is None or
                type(zero_gpu_completion.get("expires_at")) is not int or
                not now <= zero_gpu_completion["expires_at"] <= now + 24 * 60 * 60 + 600):
            raise AdapterError("plan_or_authorization_invalid", 409)
    elif zero_gpu_completion is not None:
        raise AdapterError("invalid_arguments")
    try:
        _validate_prepare({
            "workload": plan["workload"], "repository": plan["repository"],
            "commit": plan["source_sha"], "parameters": plan["parameters"],
            "runtime_seconds": plan["runtime_seconds"], "max_cost_usd": plan["max_cost_usd"],
            **({"provider_evidence": plan["provider_evidence"]} if plan["provider"] == "modal_gpu" else {}),
            "idempotency_key": "adapter-validation",
        })
    except AdapterError as exc:
        raise AdapterError("plan_or_authorization_invalid", 409) from exc
    if plan["provider"] == "modal_gpu":
        evidence = plan["provider_evidence"]
        if (evidence["verified_at"] > now or evidence["expires_at"] < now or
                round((float(evidence["credits_used_usd"]) + float(evidence["charges_usd"]) + 0.01) * 100) >
                MODAL_GPU_PROVIDER_USAGE_LIMIT_CENTS):
            raise AdapterError("provider_evidence_expired_or_exhausted", 409)
    return {
        "id": run_id, "fingerprint": fingerprint, "plan": plan,
        "registered_workload_manifest": plan["workload_manifest"], "started_at": now,
        **({"zero_gpu_completion": zero_gpu_completion} if zero_gpu_completion is not None else {}),
    }
