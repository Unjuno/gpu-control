"""Owner-scoped status, result, and cancellation tool use cases."""
from __future__ import annotations

from .experiment_api_contracts import RunInput, STATE_SUMMARY, envelope as _envelope
from .run_state import RUN_CLEANUP_STATE_UNKNOWN, TERMINAL_RUN_STATES
from .service import ExperimentService, Principal


STATUS_LOG_LIMIT = 4096


def invoke_run_tool(service: ExperimentService, principal: Principal, name: str, arguments: dict) -> dict:
    """Project one run's durable state into the public lifecycle tool response."""
    request = RunInput.model_validate(arguments)
    if name == "experiment_cancel":
        result = service.cancel(principal, request.run_id)
    else:
        result = service.get(principal, request.run_id)
    state = result["state"]
    cleanup = (service.store.read(request.run_id) or {}).get(
        "cleanup_state", RUN_CLEANUP_STATE_UNKNOWN,
    )
    if name == "experiment_result" and state not in TERMINAL_RUN_STATES:
        return _envelope(status="pending", summary="実験はまだ終了していません。",
                         machine_state={"run_id": result["id"], "state": state,
                                        "cleanup_state": cleanup,
                                        "last_observed_at": result.get("last_observed_at")},
                         next_actions=["experiment_status"], blocker=None)
    stored_result = result.get("result")
    result_omitted = (isinstance(stored_result, dict) and
                      stored_result.get("result_omitted") is True)
    payload = {"run_id": result["id"], "state": state,
               "plan_fingerprint": result["fingerprint"],
               "last_observed_at": result.get("last_observed_at"),
               "cleanup_state": cleanup,
               "result": (stored_result if name == "experiment_result" and not result_omitted else None),
               "error_code": (result.get("error") or
                              (stored_result.get("failure_code") if isinstance(stored_result, dict) else None) or
                              ("result_size_limit" if result_omitted else None))}
    if result_omitted:
        payload["result_omitted"] = True
    if name == "experiment_status":
        result_data = result.get("result")
        raw_logs = result_data.get("logs") if isinstance(result_data, dict) else None
        if isinstance(raw_logs, str):
            payload["logs"] = raw_logs[-STATUS_LOG_LIMIT:]
            payload["logs_truncated"] = len(raw_logs) > STATUS_LOG_LIMIT
        status = "ok" if state in TERMINAL_RUN_STATES else "pending"
        actions = ([] if state in TERMINAL_RUN_STATES else
                   ["experiment_status", "experiment_cancel"]
                   if service.cancellation_supported(result) else ["experiment_status"])
    elif name == "experiment_cancel":
        status, actions = "pending", ["experiment_status"] if state not in TERMINAL_RUN_STATES else []
    else:
        if result_omitted:
            return _envelope(
                status="blocked",
                summary="実験は完了しましたが、結果データはサイズ上限により取得できません。",
                machine_state=payload,
                next_actions=[],
                blocker="RESULT_OMITTED",
            )
        status = "error" if state != "succeeded" else "ok"
        actions = []
        if (result.get("result") or {}).get("simulation") is True:
            return _envelope(status="blocked", summary="このrunはsimulationです。実計算の成功には数えられません。",
                             machine_state=payload, next_actions=[], blocker="SIMULATION_RESULT")
    summary = ("実験は完了しましたが、結果データはサイズ上限により省略されました。"
               if name == "experiment_status" and result_omitted else
               STATE_SUMMARY.get(state, "実験状態を確認しました。"))
    return _envelope(status=status, summary=summary,
                     machine_state=payload, next_actions=actions,
                     blocker=payload["error_code"] if state == "failed" else None)
