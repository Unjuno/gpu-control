"""Observe and project provider lifecycle operations for the fixed adapter."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from provider_adapter_contract import AdapterError, is_valid_run_id, result_envelope
from provider_runtime.provider_lifecycle_contract import (
    PUBLIC_CLEANUP_STATES,
    PROVIDER_OBSERVATION_STATES,
)
from workload_registry import WORKLOADS


def observe_provider(
    tool: str,
    arguments: object,
    *,
    backend_for: Callable[[str], Any],
) -> dict[str, Any]:
    """Own provider observation, cancellation, cleanup and result projection."""
    if (not isinstance(arguments, dict) or not is_valid_run_id(arguments.get("run_id")) or
            not isinstance(arguments.get("provider_handle"), dict)):
        raise AdapterError("invalid_arguments")
    handle = arguments["provider_handle"]
    provider = handle.get("provider")
    backend = backend_for(provider)
    if backend is None:
        raise AdapterError("provider_not_configured", 503)
    if provider == "kaggle" and "runtime_seconds" in arguments:
        runtime_seconds = arguments["runtime_seconds"]
        if (type(runtime_seconds) is not int or
                not 1 <= runtime_seconds <= WORKLOADS["kaggle_training"]["runtime_seconds"]):
            raise AdapterError("provider_handle_mismatch", 409)
        recorded_runtime = handle.get("runtime_seconds")
        if recorded_runtime is not None and recorded_runtime != runtime_seconds:
            raise AdapterError("provider_handle_mismatch", 409)
        handle = {**handle, "runtime_seconds": runtime_seconds}
    if handle.get("run_id") != arguments["run_id"]:
        raise AdapterError("provider_handle_mismatch", 409)
    if tool == "experiment_cancel":
        if provider in {"kaggle", "huggingface_space"}:
            message = ("Hugging Face ZeroGPUは実行中評価の取消を保証するAPIを提供していません。"
                       if provider == "huggingface_space" else
                       "Kaggleは信頼できる取消APIを提供していません。")
            return result_envelope(status="blocked", summary=message,
                state={"run_id": arguments["run_id"], "state": "running", "provider_handle": handle},
                next_actions=["experiment_status"], blocker="CANCELLATION_UNSUPPORTED")
        backend.cancel(handle)
        return result_envelope(status="pending", summary="取消を要求しました。",
            state={"run_id": arguments["run_id"], "state": "running", "provider_handle": handle},
            next_actions=["experiment_status"])
    completion_receipt = arguments.get("zero_gpu_receipt")
    completion_capability = arguments.get("zero_gpu_completion")
    if ((completion_receipt is not None or completion_capability is not None) and
            provider != "huggingface_space"):
        raise AdapterError("invalid_arguments")
    if provider == "huggingface_space":
        observation = backend.capture(handle, completion_receipt=completion_receipt,
            completion_capability=completion_capability)
    else:
        observation = backend.capture(handle)
    state = observation.state
    if not isinstance(state, str) or state not in PROVIDER_OBSERVATION_STATES:
        raise AdapterError("provider_observation_state_invalid", 502)
    if observation.result is not None and not isinstance(observation.result, dict):
        raise AdapterError("provider_observation_result_invalid", 502)
    result = observation.result
    if result is not None and "run_id" in result and result["run_id"] != arguments["run_id"]:
        raise AdapterError("provider_result_run_id_invalid", 502)
    if (result is not None and "cleanup_state" in result and
            (not isinstance(result["cleanup_state"], str) or
             result["cleanup_state"] not in PUBLIC_CLEANUP_STATES)):
        raise AdapterError("provider_cleanup_state_invalid", 502)
    stalled = (state == "running" and result is not None and
               result.get("lifecycle_condition") == "provider_deadline_exceeded")
    if state == "running":
        cleanup_state = result.get("cleanup_state") if result is not None else None
        state_fields = {
            "run_id": arguments["run_id"],
            "state": state,
            "provider": provider,
            "provider_handle": handle,
            "cleanup_state": (
                cleanup_state if cleanup_state in PUBLIC_CLEANUP_STATES else "unknown"
            ),
        }
        if stalled:
            state_fields.update({
                "lifecycle_condition": "provider_deadline_exceeded",
                "replacement_submission_allowed": False,
            })
        if tool == "experiment_result":
            return result_envelope(
                status="blocked",
                summary="provider実行が終端状態になり、cleanupが確認されるまで確定結果は取得できません。",
                state={**state_fields, "result_available": False},
                next_actions=["experiment_status"],
                blocker="RESULT_NOT_READY",
            )
        return result_envelope(status="blocked" if stalled else "pending",
                               summary="provider状態を確認しました。終端状態とcleanup確認前の出力は返していません。",
                               state=state_fields, next_actions=["experiment_status"],
                               **({"blocker": "PROVIDER_DEADLINE_EXCEEDED_CLEANUP_UNCONFIRMED"}
                                  if stalled else {}))
    if state != "running":
        backend.cleanup(handle)
        if not backend.is_clean(handle):
            raise AdapterError("cleanup_not_confirmed", 503)
        if result is not None:
            result = {**result, "cleanup_state": "confirmed"}
    status = ("blocked" if stalled else "ok" if state == "succeeded" else
              "error" if state in {"failed", "cancelled"} else "pending")
    actions = (
        ["experiment_result"] if state == "succeeded"
        else ["experiment_status"] if state == "running"
        else []
    )
    return result_envelope(status=status, summary="provider状態を確認しました。",
        state={"run_id": arguments["run_id"], "state": state, "provider": provider,
               "provider_handle": handle,
               **({"cleanup_state": "confirmed"} if state != "running" else {}),
               **({"result": result} if result is not None else {})},
        next_actions=actions,
        **({"blocker": "PROVIDER_DEADLINE_EXCEEDED_CLEANUP_UNCONFIRMED"} if stalled else {}),
        **({"result": result} if tool == "experiment_result" and result is not None else {}))
