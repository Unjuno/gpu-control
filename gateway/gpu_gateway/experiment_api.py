"""ChatGPT-facing experiment tool contracts and owner-scoped service facade."""
from __future__ import annotations

from pydantic import ValidationError

from .errors import GatewayError
from .experiment_api_contracts import (
    EmptyInput, SubmitInput, STATE_SUMMARY,
    envelope as _envelope,
)
from .experiment_capabilities import build_capabilities
from .scopes import EXPERIMENTS_RUN
from .experiment_prepare import prepare_experiment
from .experiment_list import list_experiments
from .service import ExperimentService, Principal
from .experiment_run_api import invoke_run_tool
from .experiment_artifact_api import read_experiment_artifact


def invoke(service: ExperimentService, principal: Principal, name: str, arguments: dict) -> dict:
    """Invoke canonical ChatGPT-facing tools without bypassing existing service gates."""
    try:
        if name == "experiment_capabilities":
            EmptyInput.model_validate(arguments)
            return build_capabilities(service, principal)

        if name == "experiment_prepare":
            return prepare_experiment(service, principal, arguments)

        if name == "experiment_submit":
            request = SubmitInput.model_validate(arguments)
            principal.require(EXPERIMENTS_RUN)
            stored = service.get(principal, request.run_id)
            if stored["fingerprint"] != request.plan_fingerprint:
                raise GatewayError("plan_changed", "The supplied fingerprint does not match the stored plan", 409)
            result = service.submit(principal, request.run_id)
            state = result["state"]
            return _envelope(status="pending", summary=STATE_SUMMARY.get(state, "実験状態を確認しました。"),
                             machine_state={"run_id": result["id"], "state": state,
                                            "plan_fingerprint": result["fingerprint"]},
                             next_actions=["experiment_status"],
                             blocker="APPROVAL_REQUIRED" if state == "awaiting_approval" else None)

        if name == "experiment_artifact":
            return read_experiment_artifact(service, principal, arguments)

        if name in {"experiment_status", "experiment_result", "experiment_cancel"}:
            return invoke_run_tool(service, principal, name, arguments)

        if name == "experiment_list":
            return list_experiments(service, principal, arguments)
        raise GatewayError("unknown_tool", "Unknown ChatGPT experiment tool", 404)
    except ValidationError:
        raise GatewayError("invalid_arguments", "Tool arguments do not match the schema", 400) from None
