"""Validate and bound terminal provider records before persistence."""
from __future__ import annotations

import json
from typing import Any

from .contracts import (
    PlanV2,
    ResultV2,
    validate_candidate_gpu_success,
    validate_result_binding,
)
from .run_state import TERMINAL_RUN_STATES


def normalize_terminal_record(
    job: dict[str, Any],
    state: str,
    result: Any = None,
    error: str = "",
    *,
    max_output_bytes: int,
) -> tuple[str, Any, str, int]:
    """Validate result identity and size without persisting or releasing state."""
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
                core = {
                    key: value for key, value in result.items()
                    if key in ResultV2.model_fields
                }
                extras = {
                    key: value for key, value in result.items()
                    if key not in ResultV2.model_fields
                }
                if set(extras) - allowed_extra:
                    raise ValueError("unexpected result fields")
                validated_plan = PlanV2.model_validate_json(json.dumps(job["plan"], allow_nan=False))
                validated_result = ResultV2.model_validate_json(json.dumps(core, allow_nan=False))
                validate_result_binding(validated_plan, job["fingerprint"], validated_result)
                if state == "succeeded" and (
                    validated_result.exit_code != 0 or
                    validated_result.simulation or
                    validated_result.provider == "local_cpu" and
                    validated_result.gpu_used is not False
                ):
                    raise ValueError("terminal result does not prove local CPU success")
                if state == "succeeded" and validated_plan.selection_binding is not None:
                    validate_candidate_gpu_success(validated_result)
                result = validated_result.model_dump(mode="json") | extras
            except (ValueError, TypeError, json.JSONDecodeError):
                state, error = "failed", "result_integrity_failed"
                result = {"failure_code": "result_integrity_failed"}
    if result is not None:
        raw = json.dumps(result, allow_nan=False).encode()
        if len(raw) > max_output_bytes * 3:
            result = {"result_omitted": True, "reason": "result_size_limit"}
    return state, result, error, record_version
