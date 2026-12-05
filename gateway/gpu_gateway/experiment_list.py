"""Owner-scoped, cursor-paginated experiment list read model."""
from __future__ import annotations

import base64
import binascii

from sqlalchemy import and_, or_, select

from .errors import GatewayError
from .experiment_api_contracts import ListInput, envelope as _envelope
from .scopes import EXPERIMENTS_READ
from .run_public_view import project_public_run
from .service import ExperimentService, Principal
from .store import runs
from gpu_control.canonical_json import canonical_json_bytes
from gpu_control.json_object import load_json_object


def encode_cursor(owner: str, created_at: int, run_id: str) -> str:
    raw = canonical_json_bytes({"owner": owner, "created_at": created_at, "id": run_id})
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_cursor(value: str, owner: str) -> tuple[int, str]:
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


def list_experiments(service: ExperimentService, principal: Principal, arguments: dict) -> dict:
    """Validate list filters and return one owner-bound page."""
    request = ListInput.model_validate(arguments)
    principal.require(EXPERIMENTS_READ)
    if request.created_after is not None and request.created_before is not None and request.created_after > request.created_before:
        raise GatewayError("invalid_arguments", "created_after must not be later than created_before")
    predicates = [runs.c.owner == principal.owner]
    if request.state:
        # A persisted success may be projected to failure when its signed
        # candidate result no longer verifies. Include those rows when
        # filtering public failures, then filter after verification below.
        states = (("failed", "succeeded") if request.state == "failed" else
                  (request.state,))
        predicates.append(runs.c.state.in_(states))
    if request.created_after is not None:
        predicates.append(runs.c.created_at >= request.created_after)
    if request.created_before is not None:
        predicates.append(runs.c.created_at <= request.created_before)
    if request.workload:
        predicates.append(runs.c.plan["workload"].as_string() == request.workload)
    if request.repository:
        predicates.append(runs.c.plan["repository"].as_string() == request.repository)
    if request.cursor:
        created_at, run_id = decode_cursor(request.cursor, principal.owner)
        predicates.append(or_(runs.c.created_at < created_at,
                              and_(runs.c.created_at == created_at, runs.c.id < run_id)))
    with service.store.engine.connect() as connection:
        rows = connection.execute(
            select(runs).where(*predicates).order_by(runs.c.created_at.desc(), runs.c.id.desc())
            .limit(request.limit + 1)
        ).mappings().all()
    has_more = len(rows) > request.limit
    page = rows[:request.limit]
    values = []
    for row in page:
        verified = project_public_run(
            dict(row), settings=service.settings, clock=service.clock,
        )
        if request.state is not None and verified["state"] != request.state:
            continue
        values.append({"run_id": row["id"], "state": verified["state"],
                       "created_at": row["created_at"],
                       "last_observed_at": row["last_observed_at"],
                       "workload": row["plan"].get("workload"),
                       "repository": row["plan"].get("repository"),
                       "source_sha": row["plan"].get("source_sha"),
                       "provider": row["plan"].get("provider"),
                       "cleanup_state": row["cleanup_state"]})
    next_cursor = encode_cursor(principal.owner, page[-1]["created_at"], page[-1]["id"]) if has_more and page else None
    next_actions = ["experiment_list"] if next_cursor else []
    summary = f"{len(values)}件の実験を取得しました。"
    if not values and next_cursor:
        summary = "このページに条件一致する実験はありません。next_cursorで続きを確認できます。"
    return _envelope(status="ok", summary=summary,
                     machine_state={"count": len(values)}, next_actions=next_actions,
                     experiments=values, next_cursor=next_cursor,
                     worker_last_seen_at=service.worker_heartbeat(principal))
