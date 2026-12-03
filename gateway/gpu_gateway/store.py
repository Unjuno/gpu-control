from __future__ import annotations

from contextlib import contextmanager
import re

from sqlalchemy import create_engine, insert, select, update
from sqlalchemy import text
from sqlalchemy.pool import NullPool

from .migrations import migrate
from .provider_observation_store import ProviderObservationStore
from .provider_account_lease_store import ProviderAccountLeaseStore
from .paid_authorization_store import PaidAuthorizationStore
from .run_schema import control as _control, metadata as _metadata, runs as _runs
from gpu_control.hex import (
    LOWERCASE_HEX_32_FRAGMENT,
    LOWERCASE_HEX_64_FRAGMENT,
)



class Store:
    """Durable state shared by API and workers; production never uses local files."""
    def __init__(self, url: str):
        options = {"connect_args": {"check_same_thread": False, "timeout": 10}} if url.startswith("sqlite:") else {"poolclass": NullPool}
        self.engine = create_engine(url, **options)
        self.provider_observations = ProviderObservationStore(
            self.engine, transaction=self.transaction)
        self.paid_authorization_store = PaidAuthorizationStore(self.transaction, _runs)
        self.provider_account_leases = ProviderAccountLeaseStore(
            self.engine, self.transaction, _runs, _control, self.lock_control,
            self.release_finished_slot)

    def initialize(self) -> None:
        """Explicit schema bootstrap; never performed by an HTTP request."""
        # Keep OAuth schema construction separate from run-state metadata.
        from .oauth_schema import oauth_metadata
        migrate(self.engine)
        _metadata.create_all(self.engine)
        oauth_metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            if connection.execute(select(_control.c.id).where(_control.c.id == 1)).first() is None:
                connection.execute(insert(_control).values(id=1, active_count=0, worker_seen_at=0,
                                                         supervisor_seen_at=0))

    @contextmanager
    def transaction(self):
        # BEGIN IMMEDIATE serializes local writers. PostgreSQL uses explicit row locks.
        with self.engine.connect() as connection:
            if self.engine.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            else:
                connection.begin()
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def lock_control(self, connection):
        row = connection.execute(select(_control).where(_control.c.id == 1).with_for_update()).mappings().first()
        if row is None:
            raise RuntimeError("Initialize the gateway database before using it")
        return row

    def release_finished_slot(self, connection, run_id: str, lease_token: str) -> bool:
        """Release a terminal run slot through the narrow PostgreSQL function."""
        if self.engine.dialect.name == "postgresql":
            return bool(connection.execute(text(
                "SELECT public.gpu_control_release_finished_slot(:run_id, :lease_token)"
            ), {"run_id": run_id, "lease_token": lease_token}).scalar_one())
        changed = connection.execute(update(_runs).where(
            _runs.c.id == run_id, _runs.c.lease_token == lease_token,
            _runs.c.slot_reserved.is_(True), _runs.c.state.in_(
                ["succeeded", "failed", "cancelled", "expired"]),
        ).values(slot_reserved=False)).rowcount
        if changed != 1:
            return False
        counter = connection.execute(update(_control).where(
            _control.c.id == 1, _control.c.active_count > 0,
        ).values(active_count=_control.c.active_count - 1)).rowcount
        if counter != 1:
            raise RuntimeError("Gateway active-slot counter is inconsistent")
        return True

    def read(self, run_id: str):
        with self.engine.connect() as connection:
            row = connection.execute(select(_runs).where(_runs.c.id == run_id)).mappings().first()
            return dict(row) if row else None

    def confirm_submission_dispatch(self, *, run_id: str, owner: str,
                                    plan_fingerprint: str, run_lease_token: str,
                                    attempt: int, now: int, clock=None) -> bool:
        """Claim dispatch only while the worker lease and approval remain live."""
        if (not isinstance(run_id, str) or re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_id) is None or
                not isinstance(owner, str) or not owner or len(owner) > 128 or
                not isinstance(plan_fingerprint, str) or
                re.fullmatch(LOWERCASE_HEX_64_FRAGMENT, plan_fingerprint) is None or
                not isinstance(run_lease_token, str) or
                re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_lease_token) is None or
                type(attempt) is not int or attempt < 1 or type(now) is not int or now < 0):
            return False
        with self.transaction() as connection:
            row = connection.execute(select(_runs).where(
                _runs.c.id == run_id, _runs.c.owner == owner,
                _runs.c.fingerprint == plan_fingerprint,
                _runs.c.lease_token == run_lease_token,
                _runs.c.lease_until > now, _runs.c.state == "submitting",
                _runs.c.attempt == attempt, _runs.c.cancel_requested.is_(False),
            ).with_for_update()).mappings().first()
            if row is None:
                return False
            # Read time after acquiring the row lock so work spent waiting for
            # the lock cannot make a stale lease or approval look current.
            dispatch_now = int(clock()) if clock is not None else now
            if (dispatch_now < 0 or row["lease_until"] <= dispatch_now or
                    row["approved_until"] <= dispatch_now):
                return False
            intent = row["submission_intent"]
            if (not isinstance(intent, dict) or intent.get("run_id") != run_id or
                    intent.get("owner") != owner or
                    intent.get("plan_fingerprint") != plan_fingerprint or
                    not isinstance(row["plan"], dict) or
                    intent.get("provider") != row["plan"].get("provider") or
                    type(intent.get("attempt")) is not int or intent["attempt"] != attempt or
                    type(intent.get("created_at")) is not int or intent["created_at"] < 0 or
                    intent.get("phase") != "dispatching"):
                return False
            changed = connection.execute(update(_runs).where(
                _runs.c.id == run_id, _runs.c.owner == owner,
                _runs.c.fingerprint == plan_fingerprint,
                _runs.c.lease_token == run_lease_token,
                _runs.c.lease_until > dispatch_now, _runs.c.state == "submitting",
                _runs.c.attempt == attempt, _runs.c.cancel_requested.is_(False),
            ).values(submission_intent=intent | {"phase": "provider_call_started"}))
            return changed.rowcount == 1








    def begin_submission(self, *, run_id: str, owner: str, plan_fingerprint: str,
                         run_lease_token: str, attempt: int, intent: dict) -> bool:
        """Persist a non-account-lease dispatch intent only while uncancelled."""
        if (not isinstance(intent, dict) or
                not isinstance(run_id, str) or re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_id) is None or
                not isinstance(owner, str) or not owner or len(owner) > 128 or
                not isinstance(plan_fingerprint, str) or
                re.fullmatch(LOWERCASE_HEX_64_FRAGMENT, plan_fingerprint) is None or
                intent.get("run_id") != run_id or
                intent.get("owner") != owner or intent.get("plan_fingerprint") != plan_fingerprint or
                type(intent.get("attempt")) is not int or intent["attempt"] != attempt or
                not isinstance(intent.get("provider"), str) or
                re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", intent["provider"]) is None or
                intent.get("phase") != "dispatching" or
                type(intent.get("created_at")) is not int or intent["created_at"] < 0 or
                not isinstance(run_lease_token, str) or
                re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_lease_token) is None or
                type(attempt) is not int or attempt < 1):
            return False
        with self.transaction() as connection:
            changed = connection.execute(update(_runs).where(
                _runs.c.id == run_id,
                _runs.c.owner == owner,
                _runs.c.fingerprint == plan_fingerprint,
                _runs.c.state == "submitting",
                _runs.c.cancel_requested.is_(False),
                _runs.c.lease_token == run_lease_token,
                _runs.c.attempt == attempt - 1,
            ).values(attempt=attempt, submission_intent=intent))
            return changed.rowcount == 1



    def heartbeat(self, now: int, *, role: str = "worker"):
        if role not in {"worker", "supervisor"}:
            raise ValueError("unsupported heartbeat role")
        field = _control.c.worker_seen_at if role == "worker" else _control.c.supervisor_seen_at
        with self.transaction() as connection:
            connection.execute(update(_control).where(_control.c.id == 1).values({field.key: now}))
