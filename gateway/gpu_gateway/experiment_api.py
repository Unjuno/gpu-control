"""ChatGPT-facing experiment tool contracts and owner-scoped service facade."""
from __future__ import annotations

import base64
import binascii

from pydantic import ValidationError
from sqlalchemy import and_, or_, select

from .errors import GatewayError
from .experiment_api_contracts import (
    ArtifactInput, EmptyInput, ListInput, RunInput, SubmitInput, STATE_SUMMARY, envelope as _envelope,
)
from .artifacts import ArtifactStore
from .experiment_capabilities import build_capabilities
from .scopes import EXPERIMENTS_READ, EXPERIMENTS_RUN
from .experiment_prepare import prepare_experiment
from .service import ExperimentService, Principal
from .store import runs
from .run_state import (
    RUN_CLEANUP_SETTLED_STATES,
    RUN_CLEANUP_STATE_UNKNOWN,
    TERMINAL_RUN_STATES,
)
from gpu_control.canonical_json import canonical_json_bytes
from gpu_control.json_object import load_json_object


STATUS_LOG_LIMIT = 4096


def _cursor_encode(owner: str, created_at: int, run_id: str) -> str:
    raw = canonical_json_bytes({"owner": owner, "created_at": created_at, "id": run_id})
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _cursor_decode(value: str, owner: str) -> tuple[int, str]:
    try:
        if not isinstance(value, str) or len(value) > 512:
            raise ValueError()
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        data = load_json_object(raw, "experiment cursor", max_bytes=512)
        if (not isinstance(data, dict) or set(data) != {"owner", "created_at", "id"} or
                data["owner"] != owner or type(data["created_at"]) is not int or
                not isinstance(data["id"], str) or not data["id"]):
            raise ValueError()
        return data["created_at"], data["id"]
    except (ValueError, TypeError, UnicodeDecodeError, binascii.Error):
        raise GatewayError("invalid_cursor", "The experiment list cursor is invalid", 400) from None


def _list(service: ExperimentService, principal: Principal, request: ListInput) -> dict:
    principal.require(EXPERIMENTS_READ)
    if request.created_after is not None and request.created_before is not None and request.created_after > request.created_before:
        raise GatewayError("invalid_arguments", "created_after must not be later than created_before")
    predicates = [runs.c.owner == principal.owner]
    if request.state:
        predicates.append(runs.c.state == request.state)
    if request.created_after is not None:
        predicates.append(runs.c.created_at >= request.created_after)
    if request.created_before is not None:
        predicates.append(runs.c.created_at <= request.created_before)
    if request.workload:
        predicates.append(runs.c.plan["workload"].as_string() == request.workload)
    if request.repository:
        predicates.append(runs.c.plan["repository"].as_string() == request.repository)
    if request.cursor:
        created_at, run_id = _cursor_decode(request.cursor, principal.owner)
        predicates.append(or_(runs.c.created_at < created_at,
                              and_(runs.c.created_at == created_at, runs.c.id < run_id)))
    with service.store.engine.connect() as connection:
        rows = connection.execute(
            select(runs).where(*predicates).order_by(runs.c.created_at.desc(), runs.c.id.desc())
            .limit(request.limit + 1)
        ).mappings().all()
    has_more = len(rows) > request.limit
    page = rows[:request.limit]
    values = [{"run_id": row["id"], "state": row["state"], "created_at": row["created_at"],
               "last_observed_at": row["last_observed_at"],
               "workload": row["plan"].get("workload"),
               "repository": row["plan"].get("repository"),
               "source_sha": row["plan"].get("source_sha"),
               "provider": row["plan"].get("provider"),
               "cleanup_state": row["cleanup_state"]}
              for row in page]
    next_cursor = _cursor_encode(principal.owner, page[-1]["created_at"], page[-1]["id"]) if has_more and page else None
    return _envelope(status="ok", summary=f"{len(values)}件の実験を取得しました。",
                     machine_state={"count": len(values)}, next_actions=[],
                     experiments=values, next_cursor=next_cursor,
                     worker_last_seen_at=service.list(principal)["worker_last_seen_at"])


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
            request = ArtifactInput.model_validate(arguments)
            principal.require(EXPERIMENTS_READ)
            run = service.get(principal, request.run_id)
            if run["state"] not in TERMINAL_RUN_STATES:
                return _envelope(status="pending", summary="成果物は実験とcleanupが完了してから取得できます。",
                                 machine_state={"run_id": request.run_id},
                                 next_actions=["experiment_status"], blocker="ARTIFACT_NOT_READY")
            stored = service.store.read(request.run_id)
            if stored is None or stored["cleanup_state"] not in RUN_CLEANUP_SETTLED_STATES:
                raise GatewayError("artifact_unavailable", "Experiment cleanup is not confirmed", 409)
            result = run.get("result")
            manifests = result.get("artifacts", []) if isinstance(result, dict) else []
            manifest = next((item for item in manifests
                             if isinstance(item, dict) and item.get("artifact_id") == request.artifact_id), None)
            if manifest is None:
                raise GatewayError("not_found", "Artifact not found", 404)
            now = int(service.clock())
            expiry = manifest.get("expires_at")
            if type(expiry) is int and expiry <= now:
                raise GatewayError("artifact_expired", "Artifact retention period has expired", 410)
            try:
                chunk = ArtifactStore(service.settings.artifact_dir).get(
                    principal.owner, request.run_id, request.artifact_id,
                    offset=request.offset, length=request.length,
                    expected_sha256=manifest["sha256"], expected_size=manifest["size_bytes"])
            except (OSError, ValueError, KeyError):
                raise GatewayError("artifact_unavailable", "Artifact is missing or failed integrity verification", 410) from None
            next_offset = request.offset + len(chunk)
            return _envelope(status="ok", summary="成果物の一部を取得しました。",
                             machine_state={"run_id": request.run_id, "artifact_id": request.artifact_id,
                                            "offset": request.offset, "next_offset": next_offset,
                                            "complete": next_offset >= manifest["size_bytes"],
                                            "sha256": manifest["sha256"], "size_bytes": manifest["size_bytes"],
                                            "media_type": manifest["media_type"],
                                            "data_base64": base64.b64encode(chunk).decode("ascii")},
                             next_actions=[])

        if name in {"experiment_status", "experiment_result", "experiment_cancel"}:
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

        if name == "experiment_list":
            request = ListInput.model_validate(arguments)
            return _list(service, principal, request)
        raise GatewayError("unknown_tool", "Unknown ChatGPT experiment tool", 404)
    except ValidationError:
        raise GatewayError("invalid_arguments", "Tool arguments do not match the schema", 400) from None
