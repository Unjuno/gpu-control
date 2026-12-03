"""Durable, signed provider capability observations.

This repository owns the observation table and its integrity/freshness reads.
Run state and provider-account leases remain owned by :mod:`store`.
"""
from __future__ import annotations

import hashlib
import re

from sqlalchemy import select, text

from .migrations import provider_observations
from .provider_evidence import ProviderEvidenceError


class ProviderObservationStore:
    """Persist monotonic signed snapshots and expose verified reads."""

    def __init__(self, engine, transaction):
        self.engine = engine
        self.transaction = transaction

    def write(self, envelope: dict, trusted_public_keys, *, now: int) -> bool:
        """Atomically replace one provider snapshot, refusing version rollback."""
        from .provider_evidence import _canonical, verify_signed_observation

        if not isinstance(envelope, dict):
            raise ValueError("provider observation envelope must be an object")
        try:
            envelope = verify_signed_observation(envelope, trusted_public_keys, now=now)
            serialized = _canonical(envelope)
            provider = envelope["provider"]
            version = envelope["version"]
            observed_at = envelope["observed_at"]
            expires_at = envelope["expires_at"]
            if (not isinstance(provider, str) or type(version) is not int or version < 1 or
                    re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", provider) is None or
                    type(observed_at) is not int or observed_at < 0 or
                    type(expires_at) is not int or expires_at <= observed_at):
                raise ProviderEvidenceError("provider observation storage fields are invalid")
        except KeyError as exc:
            raise ValueError("provider observation envelope is invalid") from exc
        digest_value = hashlib.sha256(serialized).hexdigest()
        values = {"version": version, "observed_at": observed_at,
                  "expires_at": expires_at, "envelope": envelope,
                  "envelope_sha256": digest_value}
        with self.transaction() as connection:
            if self.engine.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert as dialect_insert
            elif self.engine.dialect.name == "sqlite":
                from sqlalchemy.dialects.sqlite import insert as dialect_insert
            else:
                raise RuntimeError("provider observations require SQLite or PostgreSQL")
            statement = dialect_insert(provider_observations).values(
                provider=provider, **values)
            statement = statement.on_conflict_do_update(
                index_elements=[provider_observations.c.provider],
                set_=values,
                where=provider_observations.c.version < statement.excluded.version,
            )
            return connection.execute(statement).rowcount == 1

    def read(self, provider: str, *, connection=None, lock: bool = False):
        """Read a stored envelope; callers must verify signature and freshness."""
        from .provider_evidence import _canonical

        if lock and connection is None:
            raise ValueError("locking provider evidence requires the active transaction connection")
        statement = select(provider_observations).where(
            provider_observations.c.provider == provider)
        if lock and self.engine.dialect.name == "postgresql":
            row = connection.execute(text(
                "SELECT provider, version, observed_at, expires_at, envelope, envelope_sha256 "
                "FROM public.gpu_control_lock_provider_observation(:provider)"
            ), {"provider": provider}).mappings().first()
        elif lock:
            row = connection.execute(statement.with_for_update()).mappings().first()
        elif connection is not None:
            row = connection.execute(statement).mappings().first()
        else:
            with self.engine.connect() as read_connection:
                row = read_connection.execute(statement).mappings().first()
        if row is None:
            return None
        value = dict(row)
        digest_value = hashlib.sha256(_canonical(value["envelope"])).hexdigest()
        if digest_value != value["envelope_sha256"]:
            raise ProviderEvidenceError("stored provider observation digest mismatch")
        if (not isinstance(value["envelope"], dict) or
                value["envelope"].get("provider") != value["provider"] or
                value["envelope"].get("version") != value["version"] or
                value["envelope"].get("observed_at") != value["observed_at"] or
                value["envelope"].get("expires_at") != value["expires_at"]):
            raise ProviderEvidenceError("stored provider observation index fields mismatch")
        return value

    def read_verified(self, provider: str, trusted_public_keys, *, now: int,
                      minimum_version: int | None = None, connection=None,
                      lock: bool = False):
        """Return only a current envelope whose worker signature verifies."""
        from .provider_evidence import verify_signed_observation

        stored = self.read(provider, connection=connection, lock=lock)
        if stored is None:
            return None
        return verify_signed_observation(
            stored["envelope"], trusted_public_keys, now=now,
            minimum_version=minimum_version,
        )
