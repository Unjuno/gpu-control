"""Build safe public run views and verify persisted candidate results."""

import json
from typing import Callable

from .candidate_receipts import verify_candidate_receipt
from .config import Settings
from .contracts import (
    PlanV2,
    ResultV2,
    plan_fingerprint,
    validate_candidate_gpu_success,
    validate_result_binding,
)

_PUBLIC_RUN_FIELDS = (
    "id", "state", "created_at", "fingerprint", "plan", "result",
    "error", "cancel_requested", "approved_until", "last_observed_at",
)


def project_public_run(
    row: dict,
    *,
    settings: Settings,
    clock: Callable[[], float],
) -> dict:
    """Redact internal run fields and revalidate candidate success evidence."""
    public = {key: row.get(key) for key in _PUBLIC_RUN_FIELDS}
    plan_data, result_data = row.get("plan"), row.get("result")
    if (row.get("state") != "succeeded" or not isinstance(plan_data, dict) or
            plan_data.get("selection_binding") is None):
        return public
    try:
        plan = PlanV2.model_validate_json(json.dumps(plan_data, allow_nan=False))
        if not isinstance(result_data, dict):
            raise ValueError("candidate result is missing")
        core = {key: value for key, value in result_data.items()
                if key in ResultV2.model_fields}
        result = ResultV2.model_validate_json(json.dumps(core, allow_nan=False))
        fingerprint = plan_fingerprint(plan)
        if row.get("fingerprint") != fingerprint:
            raise ValueError("candidate plan fingerprint changed")
        validate_result_binding(plan, fingerprint, result)
        validate_candidate_gpu_success(result)
        verify_candidate_receipt(
            result_data.get("candidate_receipt"),
            settings.candidate_receipt_trusted_keys,
            now=int(clock()), plan=plan, fingerprint=fingerprint,
            run_id=row["id"], result=result_data, require_current=False,
        )
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        public.update(state="failed", error="result_integrity_failed",
                      result={"failure_code": "result_integrity_failed"})
    return public
