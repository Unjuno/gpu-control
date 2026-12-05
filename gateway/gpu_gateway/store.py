from __future__ import annotations

from contextlib import contextmanager
import re

from sqlalchemy import String, cast, create_engine, insert, or_, select, text, update
from sqlalchemy.pool import NullPool
from .migrations import migrate
from .run_schema import metadata as _metadata, runs as _runs, control as _control

# Public aliases keep existing Gateway imports stable; schema definitions live in run_schema.
metadata, runs, control = _metadata, _runs, _control
from .provider_identity import is_gateway_provider_id
from .run_state import TERMINAL_RUN_STATES
from gpu_control.hex import (
    LOWERCASE_HEX_32_FRAGMENT,
    LOWERCASE_HEX_64_FRAGMENT,
)


def _unset_json_value(column):
    """Match both SQL NULL and JSON null on SQLite and PostgreSQL."""
    return or_(column.is_(None), cast(column, String) == "null")




class Store:
    """Durable state shared by API and workers; production never uses local files."""
    def __init__(self, url: str):
        options = {"connect_args": {"check_same_thread": False, "timeout": 10}} if url.startswith("sqlite:") else {"poolclass": NullPool}
        self.engine = create_engine(url, **options)
        from .provider_observation_store import ProviderObservationStore
        self.provider_observations = ProviderObservationStore(self.engine, self.transaction)
        from .paid_authorization_store import PaidAuthorizationStore
        self.paid_authorization_store = PaidAuthorizationStore(self.transaction, runs)
        from .provider_account_lease_store import ProviderAccountLeaseStore
        self.provider_account_leases = ProviderAccountLeaseStore(
            self.engine, self.transaction, runs, self.lock_control,
            self.release_finished_slot)

    def initialize(self) -> None:
        """Explicit schema bootstrap; never performed by an HTTP request."""
        # Keep OAuth schema construction separate from run-state metadata.
        from .oauth_schema import oauth_metadata
        migrate(self.engine)
        metadata.create_all(self.engine)
        oauth_metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            if connection.execute(select(control.c.id).where(control.c.id == 1)).first() is None:
                connection.execute(insert(control).values(id=1, active_count=0, worker_seen_at=0,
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
        row = connection.execute(select(control).where(control.c.id == 1).with_for_update()).mappings().first()
        if row is None:
            raise RuntimeError("Initialize the gateway database before using it")
        return row

    def release_finished_slot(self, connection, run_id: str, lease_token: str) -> bool:
        """Release a terminal run slot through the narrow PostgreSQL function."""
        if self.engine.dialect.name == "postgresql":
            return bool(connection.execute(text(
                "SELECT public.gpu_control_release_finished_slot(:run_id, :lease_token)"
            ), {"run_id": run_id, "lease_token": lease_token}).scalar_one())
        changed = connection.execute(update(runs).where(
            runs.c.id == run_id, runs.c.lease_token == lease_token,
            runs.c.slot_reserved.is_(True), runs.c.state.in_(TERMINAL_RUN_STATES),
        ).values(slot_reserved=False)).rowcount
        if changed != 1:
            return False
        counter = connection.execute(update(control).where(
            control.c.id == 1, control.c.active_count > 0,
        ).values(active_count=control.c.active_count - 1)).rowcount
        if counter != 1:
            raise RuntimeError("Gateway active-slot counter is inconsistent")
        return True

    def read(self, run_id: str):
        with self.engine.connect() as connection:
            row = connection.execute(select(runs).where(runs.c.id == run_id)).mappings().first()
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
            row = connection.execute(select(runs).where(
                runs.c.id == run_id, runs.c.owner == owner,
                runs.c.fingerprint == plan_fingerprint,
                runs.c.lease_token == run_lease_token,
                runs.c.lease_until > now, runs.c.state == "submitting",
                runs.c.attempt == attempt, runs.c.cancel_requested.is_(False),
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
            changed = connection.execute(update(runs).where(
                runs.c.id == run_id, runs.c.owner == owner,
                runs.c.fingerprint == plan_fingerprint,
                runs.c.lease_token == run_lease_token,
                runs.c.lease_until > dispatch_now, runs.c.state == "submitting",
                runs.c.attempt == attempt, runs.c.cancel_requested.is_(False),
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
                not is_gateway_provider_id(intent.get("provider")) or
                intent.get("phase") != "dispatching" or
                type(intent.get("created_at")) is not int or intent["created_at"] < 0 or
                not isinstance(run_lease_token, str) or
                re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_lease_token) is None or
                type(attempt) is not int or attempt < 1):
            return False
        with self.transaction() as connection:
            changed = connection.execute(update(runs).where(
                runs.c.id == run_id,
                runs.c.owner == owner,
                runs.c.fingerprint == plan_fingerprint,
                runs.c.state == "submitting",
                runs.c.cancel_requested.is_(False),
                runs.c.lease_token == run_lease_token,
                runs.c.attempt == attempt - 1,
            ).values(attempt=attempt, submission_intent=intent))
            return changed.rowcount == 1




    def heartbeat(self, now: int, *, role: str = "worker"):
        if role not in {"worker", "supervisor"}:
            raise ValueError("unsupported heartbeat role")
        field = control.c.worker_seen_at if role == "worker" else control.c.supervisor_seen_at
        with self.transaction() as connection:
            connection.execute(update(control).where(control.c.id == 1).values({field.key: now}))
