"""Verify that durable provider lease and run submission intent still agree."""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping

from .provider_challenge import bind_provider_challenge


@dataclass(frozen=True)
class ProviderLeaseIdentity:
    """Identity fields that bind one run intent to one provider allocation."""

    provider: str
    account_scope: str
    run_id: str
    owner: str
    plan_fingerprint: str
    core_plan_fingerprint: str
    authorization_id: str


def submission_intent_matches_lease(
    *,
    intent: object,
    run: Mapping[str, object],
    lease: Mapping[str, object],
    identity: ProviderLeaseIdentity,
    allowed_phases: frozenset[str],
    allowed_lease_states: frozenset[str],
    lease_token: str | None = None,
) -> bool:
    """Check every persisted binding before a lease lifecycle transition.

    SQL transaction and row-lock ownership stays with the caller. This pure
    verifier owns the agreement between the run's submission intent, its
    current attempt, and the durable provider lease/challenge.
    """
    if not isinstance(intent, dict):
        return False
    attempt = intent.get("attempt")
    if type(attempt) is not int or attempt < 1 or attempt != run.get("attempt"):
        return False

    challenge = bind_provider_challenge(lease.get("request_challenge"))
    challenge_sha256 = lease.get("request_challenge_sha256")
    if challenge is None or not isinstance(challenge_sha256, str):
        return False

    fields = {
        "provider": identity.provider,
        "account_scope": identity.account_scope,
        "run_id": identity.run_id,
        "owner": identity.owner,
        "plan_fingerprint": identity.plan_fingerprint,
        "core_plan_fingerprint": identity.core_plan_fingerprint,
        "authorization_id": identity.authorization_id,
    }
    if any(intent.get(name) != value for name, value in fields.items()):
        return False
    if intent.get("phase") not in allowed_phases:
        return False
    if intent.get("provider_challenge_sha256") != challenge_sha256:
        return False

    if any(lease.get(name) != value for name, value in fields.items()):
        return False
    if challenge.sha256 != challenge_sha256:
        return False
    if lease.get("state") not in allowed_lease_states:
        return False
    if lease_token is not None and lease.get("lease_token") != lease_token:
        return False
    return True
