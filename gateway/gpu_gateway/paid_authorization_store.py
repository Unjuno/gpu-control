"""Durable storage boundary for verified paid authorization envelopes."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from typing import Callable

from sqlalchemy import insert, select, update

from gpu_control.hex import (
    LOWERCASE_HEX_32_64_FRAGMENT,
    LOWERCASE_HEX_32_FRAGMENT,
    LOWERCASE_HEX_64_FRAGMENT,
)

from .migrations import paid_authorizations
from .paid_authorization_bridge import VerifiedPaidAuthorization


def _authorization_now(value) -> int:
    """Resolve a timestamp or trusted clock callback fail-closed."""
    current = value() if callable(value) else value
    if type(current) is not int or current < 0:
        raise ValueError("paid authorization clock value is invalid")
    return current


class PaidAuthorizationStore:
    """Persist and reload envelopes against the run's exact live approval.

    The supplied transaction factory is the same one used by ``Store``. The
    run row remains the serialization lock shared with approval changes and
    worker reads; this module owns only the paid-authorization persistence
    contract.
    """

    def __init__(self, transaction: Callable, run_table):
        if not callable(transaction) or run_table is None:
            raise ValueError("paid authorization storage dependencies are invalid")
        self.transaction = transaction
        self.run_table = run_table

    def persist_verified(self, *, run_id: str, owner: str,
                         plan_fingerprint: str, approval_id: str,
                         envelope: dict, verified,
                         now) -> bool:
        """Persist an already verified envelope against the current approval.

        Signature, authority, revocation, and plan verification must happen
        before this method. Identity and live approval are checked again under
        the run-row lock; this is not an HTTP/MCP input API.
        """
        if (not isinstance(run_id, str) or re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_id) is None or
                not isinstance(owner, str) or not owner or len(owner) > 128 or
                not isinstance(plan_fingerprint, str) or
                re.fullmatch(LOWERCASE_HEX_64_FRAGMENT, plan_fingerprint) is None or
                not isinstance(approval_id, str) or
                re.fullmatch(LOWERCASE_HEX_32_64_FRAGMENT, approval_id) is None or
                not (callable(now) or (type(now) is int and now >= 0)) or type(envelope) is not dict):
            raise ValueError("paid authorization persistence binding is invalid")
        initial_now = _authorization_now(now)
        if type(verified) is not VerifiedPaidAuthorization:
            raise ValueError("paid authorization must be returned by the trusted verifier")
        if verified.approval_id != approval_id:
            return False
        authorization_id = verified.authorization_id
        issuer = verified.issuer
        if (not isinstance(authorization_id, str) or
                re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", authorization_id) is None or
                not isinstance(issuer, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", issuer) is None or
                verified.run_id != run_id or verified.owner != owner or
                envelope.get("approval_id") != approval_id or
                verified.gateway_plan_fingerprint != plan_fingerprint or
                verified.valid_until <= initial_now or
                envelope.get("authorization_id") != authorization_id or envelope.get("issuer") != issuer or
                envelope.get("run_id") != run_id or envelope.get("owner") != owner or
                envelope.get("gateway_plan_fingerprint") != plan_fingerprint or
                envelope.get("core_plan_fingerprint") != verified.core_plan_fingerprint or
                envelope.get("revocation_id") != verified.revocation_id or
                envelope.get("actor") != verified.actor or
                envelope.get("decision_record_id") != verified.decision_record_id or
                envelope.get("authorization_reference") != verified.authorization_reference or
                envelope.get("expires_at") != verified.valid_until):
            raise ValueError("verified paid authorization does not match persistence binding")
        try:
            encoded = json.dumps(envelope, ensure_ascii=True, sort_keys=True,
                                 separators=(",", ":"), allow_nan=False).encode("ascii")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise ValueError("paid authorization envelope is not finite JSON") from exc
        if len(encoded) > 16_384:
            raise ValueError("paid authorization envelope exceeds the size limit")
        envelope_sha256 = hashlib.sha256(encoded).hexdigest()
        with self.transaction() as connection:
            run = connection.execute(select(self.run_table).where(
                self.run_table.c.id == run_id,
                self.run_table.c.owner == owner,
            ).with_for_update()).mappings().first()
            locked_now = _authorization_now(now)
            if (run is None or run["state"] != "approved" or run["approval_id"] != approval_id or
                    run["fingerprint"] != plan_fingerprint or run["approved_until"] <= locked_now or
                    verified.valid_until <= locked_now):
                return False
            # Keep the run row as the common lock so API approval writes and
            # worker SELECT-only reads retain the existing privilege boundary.
            old = connection.execute(select(paid_authorizations).where(
                paid_authorizations.c.run_id == run_id)).mappings().first()
            values = dict(run_id=run_id, owner=owner, plan_fingerprint=plan_fingerprint,
                          approval_id=approval_id, authorization_id=authorization_id,
                          issuer=issuer, envelope=envelope,
                          envelope_sha256=envelope_sha256, created_at=locked_now)
            if old is None:
                connection.execute(insert(paid_authorizations).values(**values))
            elif old["approval_id"] != approval_id:
                connection.execute(update(paid_authorizations).where(
                    paid_authorizations.c.run_id == run_id,
                    paid_authorizations.c.approval_id == old["approval_id"],
                ).values(**{key: value for key, value in values.items() if key != "run_id"}))
            elif (old["authorization_id"] != authorization_id or
                  old["envelope_sha256"] != envelope_sha256):
                return False
        return True

    def read_current(self, *, run_id: str, owner: str,
                     plan_fingerprint: str, approval_id: str,
                     now) -> dict | None:
        """Read an unexpired envelope bound to the exact live run approval.

        Callers must still verify issuer signature and revocation before any
        consequential boundary.
        """
        if (not isinstance(run_id, str) or re.fullmatch(LOWERCASE_HEX_32_FRAGMENT, run_id) is None or
                not isinstance(owner, str) or not owner or len(owner) > 128 or
                not isinstance(plan_fingerprint, str) or
                re.fullmatch(LOWERCASE_HEX_64_FRAGMENT, plan_fingerprint) is None or
                not isinstance(approval_id, str) or
                re.fullmatch(LOWERCASE_HEX_32_64_FRAGMENT, approval_id) is None or
                not (callable(now) or (type(now) is int and now >= 0))):
            raise ValueError("paid authorization read binding is invalid")
        with self.transaction() as connection:
            run = connection.execute(select(self.run_table).where(
                self.run_table.c.id == run_id,
                self.run_table.c.owner == owner,
            ).with_for_update()).mappings().first()
            locked_now = _authorization_now(now)
            # Worker.claim atomically moves a queued run to submitting before
            # pre-intent authorization validation. Keep that exact live approval
            # usable in that state, while refusing recovery/terminal states.
            if (run is None or run["state"] not in {"approved", "submitting"} or
                    run["cancel_requested"] is not False or
                    run["approval_id"] != approval_id or
                    run["fingerprint"] != plan_fingerprint or
                    type(run["approved_until"]) is not int or run["approved_until"] <= locked_now):
                return None
            row = connection.execute(select(paid_authorizations).where(
                paid_authorizations.c.run_id == run_id,
                paid_authorizations.c.owner == owner,
                paid_authorizations.c.plan_fingerprint == plan_fingerprint,
                paid_authorizations.c.approval_id == approval_id,
            )).mappings().first()
        if row is None or type(row["envelope"]) is not dict:
            return None
        envelope = row["envelope"]
        checked_at = _authorization_now(now)
        if (envelope.get("authorization_id") != row["authorization_id"] or
                envelope.get("issuer") != row["issuer"] or
                envelope.get("run_id") != run_id or envelope.get("owner") != owner or
                envelope.get("gateway_plan_fingerprint") != plan_fingerprint or
                type(envelope.get("expires_at")) is not int or envelope["expires_at"] <= checked_at):
            return None
        try:
            encoded = json.dumps(envelope, ensure_ascii=True, sort_keys=True,
                                 separators=(",", ":"), allow_nan=False).encode("ascii")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
            return None
        if (len(encoded) > 16_384 or
                not secrets.compare_digest(hashlib.sha256(encoded).hexdigest(), row["envelope_sha256"])):
            return None
        return {"authorization_id": row["authorization_id"], "issuer": row["issuer"],
                "envelope": envelope, "envelope_sha256": row["envelope_sha256"]}
