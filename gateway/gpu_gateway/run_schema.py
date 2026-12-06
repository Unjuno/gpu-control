"""SQLAlchemy schema owner for Gateway run and worker control rows."""
from __future__ import annotations

from sqlalchemy import (JSON, Boolean, Column, Integer, MetaData, String, Table,
                        Text, UniqueConstraint)
from .run_state import RUN_CLEANUP_STATE_UNKNOWN

metadata = MetaData()
runs = Table(
    "gateway_runs_v1", metadata,
    Column("id", String(40), primary_key=True),
    Column("owner", String(128), nullable=False),
    Column("idempotency_key", String(128), nullable=False),
    Column("request_hash", String(64), nullable=False),
    Column("fingerprint", String(64), nullable=False),
    Column("plan", JSON, nullable=False),
    Column("state", String(32), nullable=False),
    Column("created_at", Integer, nullable=False),
    Column("started_at", Integer, nullable=False, default=0),
    Column("approved_until", Integer, nullable=False, default=0),
    Column("approval_id", String(64), nullable=False, default=""),
    Column("handle", JSON, nullable=True),
    Column("result", JSON, nullable=True),
    Column("error", Text, nullable=False, default=""),
    Column("lease_until", Integer, nullable=False, default=0),
    Column("lease_token", String(64), nullable=False, default=""),
    Column("cancel_requested", Boolean, nullable=False, default=False),
    Column("slot_reserved", Boolean, nullable=False, default=False),
    # Additive v2 lifecycle fields. Existing v1 rows receive conservative values
    # through migrations; unknown historical cleanup is never promoted to complete.
    Column("record_version", Integer, nullable=False, default=1, server_default="1"),
    Column("cleanup_state", String(16), nullable=False,
           default=RUN_CLEANUP_STATE_UNKNOWN, server_default=RUN_CLEANUP_STATE_UNKNOWN),
    Column("finished_at", Integer, nullable=True),
    Column("result_manifest", JSON, nullable=True),
    Column("admission", JSON, nullable=True),
    Column("attempt", Integer, nullable=False, default=0, server_default="0"),
    Column("submission_intent", JSON, nullable=True),
    Column("last_observed_at", Integer, nullable=True),
    UniqueConstraint("owner", "idempotency_key", name="gateway_owner_request_v1"),
)
control = Table(
    "gateway_control_v1", metadata,
    Column("id", Integer, primary_key=True),
    Column("active_count", Integer, nullable=False),
    Column("worker_seen_at", Integer, nullable=False),
    Column("supervisor_seen_at", Integer, nullable=False, default=0, server_default="0"),
)
