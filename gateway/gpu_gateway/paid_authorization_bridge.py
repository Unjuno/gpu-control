"""Verify independently issued Gateway-to-RunPod paid authorizations.

This module is a pure trust-boundary check. It neither issues authorization,
creates a RunPod permit, nor performs provider I/O. The Gateway worker must
call it before submission intent and the provider adapter must repeat the
time/revocation checks immediately before allocation.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from collections.abc import Callable, Mapping

from gpu_control.execution import ApprovedExecutionPlan, ExecutionGateError
from gpu_control.hex import (
    LOWERCASE_HEX_32_64_PATTERN,
    LOWERCASE_HEX_32_PATTERN,
    LOWERCASE_HEX_40_PATTERN,
    LOWERCASE_HEX_64_PATTERN,
    LOWERCASE_SHA256_FRAGMENT,
)

from .authorization_issuer import AUTHORIZATION_ISSUER_PATTERN, is_authorization_issuer
from .contracts import PlanV2, plan_fingerprint
from .registry import candidate_plan_requires_paid_authorization
from .signed_authorization import (
    MAX_SIGNED_AUTHORIZATION_BYTES,
    SignedAuthorizationError,
    canonical_authorization_bytes,
    verify_ed25519_authorization_signature,
)


MAX_AUTHORIZATION_BYTES = MAX_SIGNED_AUTHORIZATION_BYTES
MAX_AUTHORIZATION_TTL_SECONDS = 900
RUNPOD_PAID_AUTHORIZATION_AUDIENCE = "gpu-control:runpod-paid-execution"
RUNPOD_PAID_AUTHORIZATION_SCHEMA_VERSION = 2
_FIELDS = {
    "schema_version", "issuer", "key_id", "audience", "authorization_id",
    "revocation_id", "run_id", "owner", "actor", "decision_record_id", "approval_id",
    "control_plane_sha", "gateway_plan_fingerprint", "core_plan_fingerprint",
    "provider", "resource_id", "image_digest", "runtime_seconds",
    "max_cost_usd", "authorization_reference", "policy_version", "issued_at",
    "expires_at", "signature",
}
_RUN_ID = re.compile(LOWERCASE_HEX_32_PATTERN)
_APPROVAL_ID = re.compile(LOWERCASE_HEX_32_64_PATTERN)
_SHA40 = re.compile(LOWERCASE_HEX_40_PATTERN)
_SHA64 = re.compile(LOWERCASE_HEX_64_PATTERN)
_KEY_ID = re.compile(rf"^paid:({AUTHORIZATION_ISSUER_PATTERN}):({AUTHORIZATION_ISSUER_PATTERN})$")
_TEXT = re.compile(r"^[^\x00-\x1f\x7f]{1,256}$")


class PaidAuthorizationBridgeError(ValueError):
    """A paid authorization is invalid, stale, revoked, or plan-mismatched."""


@dataclass(frozen=True)
class VerifiedPaidAuthorization:
    """Minimal verified claims safe to pass to the worker's admission gate."""

    authorization_id: str
    revocation_id: str
    issuer: str
    run_id: str
    approval_id: str
    owner: str
    actor: str
    decision_record_id: str
    gateway_plan_fingerprint: str
    core_plan_fingerprint: str
    valid_until: int
    authorization_reference: str


def _canonical(value: object) -> bytes:
    try:
        return canonical_authorization_bytes(value)
    except SignedAuthorizationError as exc:
        raise PaidAuthorizationBridgeError(str(exc)) from exc


def _required_text(envelope: Mapping, field: str) -> str:
    value = envelope.get(field)
    if not isinstance(value, str) or not _TEXT.fullmatch(value) or value != value.strip():
        raise PaidAuthorizationBridgeError(f"authorization {field} is invalid")
    return value


def _decimal(value: object, field: str) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?", value):
        raise PaidAuthorizationBridgeError(f"authorization {field} is invalid")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise PaidAuthorizationBridgeError(f"authorization {field} is invalid") from exc
    if not parsed.is_finite() or parsed <= 0:
        raise PaidAuthorizationBridgeError(f"authorization {field} must be positive")
    return parsed


def verify_paid_authorization(
    envelope: Mapping,
    trusted_keys: Mapping[str, bytes],
    *,
    expected_issuer: str,
    expected_policy_version: str,
    now: int,
    owner: str,
    actor: str,
    decision_record_id: str,
    expected_approval_id: str,
    control_plane_sha: str,
    run_id: str,
    gateway_plan: PlanV2,
    core_plan: ApprovedExecutionPlan,
    is_revoked: Callable[[str, str], bool],
) -> VerifiedPaidAuthorization:
    """Verify signature, revocation, and exact Gateway/core plan identity.

    ``is_revoked(issuer, revocation_id)`` is a required trusted lookup and must
    return a literal bool.
    Lookup errors fail closed. Expected identity values, the trusted key map,
    and revocation lookup must be supplied from server-side trusted state, never
    MCP arguments. The lookup must return current revocation state. This
    function accepts no caller-created permit and does not itself prevent
    replay; durable one-use admission belongs to the worker integration.
    """
    if type(envelope) is not dict or len(envelope) != len(_FIELDS) or set(envelope) != _FIELDS:
        raise PaidAuthorizationBridgeError("authorization fields are invalid")
    _canonical(envelope)
    if type(now) is not int or now < 0:
        raise PaidAuthorizationBridgeError("authorization verification time is invalid")
    if (type(trusted_keys) is not dict or len(trusted_keys) > 16 or
            not callable(is_revoked)):
        raise PaidAuthorizationBridgeError("authorization trust configuration is invalid")
    if (not isinstance(expected_approval_id, str) or
            not _APPROVAL_ID.fullmatch(expected_approval_id)):
        raise PaidAuthorizationBridgeError("current approval identity is invalid")
    if not isinstance(gateway_plan, PlanV2) or gateway_plan.selection_binding is None:
        raise PaidAuthorizationBridgeError("candidate-bound Gateway plan is required")
    if not candidate_plan_requires_paid_authorization(gateway_plan):
        raise PaidAuthorizationBridgeError("paid authorization is not valid for a zero-additional-cost plan")
    if not isinstance(core_plan, ApprovedExecutionPlan):
        raise PaidAuthorizationBridgeError("approved RunPod core plan is required")
    cost_evidence = gateway_plan.cost_evidence
    additional_cost = cost_evidence.additional_cost_usd
    observed_at, expires_at = cost_evidence.observed_at, cost_evidence.expires_at
    if (cost_evidence.classification != "PAID" or additional_cost is None or
            additional_cost <= 0 or additional_cost > gateway_plan.max_cost_usd or
            type(observed_at) is not int or type(expires_at) is not int or
            observed_at < 0 or observed_at > now or expires_at <= now or
            expires_at <= observed_at or not isinstance(cost_evidence.reference, str) or
            not cost_evidence.reference.strip()):
        raise PaidAuthorizationBridgeError(
            "Gateway paid cost evidence must be known, within the ceiling, and current")
    try:
        core_plan.validate_shape()
    except ExecutionGateError as exc:
        raise PaidAuthorizationBridgeError("approved RunPod core plan is invalid") from exc
    if core_plan.worst_case_cost_usd > additional_cost:
        raise PaidAuthorizationBridgeError(
            "approved RunPod worst-case cost exceeds the current Gateway cost evidence")

    issuer = _required_text(envelope, "issuer")
    key_id = _required_text(envelope, "key_id")
    if not is_authorization_issuer(issuer) or issuer != expected_issuer:
        raise PaidAuthorizationBridgeError("authorization issuer is not trusted")
    key_match = _KEY_ID.fullmatch(key_id)
    if key_match is None or key_match.group(1) != issuer:
        raise PaidAuthorizationBridgeError("authorization key ID is invalid")
    # The complete, namespaced key ID is the trust-map key. This prevents a key
    # trusted for one authority from being reused under another issuer label.
    key = trusted_keys.get(key_id)
    if not isinstance(key, bytes) or not key or len(key) > 8192:
        raise PaidAuthorizationBridgeError("authorization signing key is not trusted")
    unsigned = {name: value for name, value in envelope.items() if name != "signature"}
    try:
        verify_ed25519_authorization_signature(
            key, envelope.get("signature"), _canonical(unsigned))
    except SignedAuthorizationError as exc:
        raise PaidAuthorizationBridgeError(str(exc)) from exc

    if _required_text(envelope, "audience") != RUNPOD_PAID_AUTHORIZATION_AUDIENCE:
        raise PaidAuthorizationBridgeError("authorization audience does not match")
    if (envelope.get("schema_version") != RUNPOD_PAID_AUTHORIZATION_SCHEMA_VERSION or
            type(envelope.get("schema_version")) is not int):
        raise PaidAuthorizationBridgeError("authorization schema is unsupported")
    issued, expires = envelope.get("issued_at"), envelope.get("expires_at")
    if (type(issued) is not int or type(expires) is not int or issued < 0 or issued > now or
            expires <= now or expires <= issued or
            expires - issued > MAX_AUTHORIZATION_TTL_SECONDS):
        raise PaidAuthorizationBridgeError("authorization is expired or outside its validity window")

    text_fields = (
        "authorization_id", "revocation_id", "owner", "actor", "decision_record_id",
        "control_plane_sha", "gateway_plan_fingerprint", "core_plan_fingerprint",
        "provider", "resource_id", "image_digest", "max_cost_usd",
        "authorization_reference", "policy_version", "approval_id",
    )
    values = {field: _required_text(envelope, field) for field in text_fields}
    if values["policy_version"] != expected_policy_version:
        raise PaidAuthorizationBridgeError("authorization policy version is not current")
    if (not _RUN_ID.fullmatch(str(envelope.get("run_id", ""))) or
            envelope.get("run_id") != run_id):
        raise PaidAuthorizationBridgeError("authorization run identity does not match")
    if (values["owner"] != owner or values["actor"] != actor or
            values["decision_record_id"] != decision_record_id):
        raise PaidAuthorizationBridgeError("authorization owner or decision identity does not match")
    if (not _APPROVAL_ID.fullmatch(values["approval_id"]) or
            values["approval_id"] != expected_approval_id):
        raise PaidAuthorizationBridgeError("authorization approval identity does not match")
    if not _SHA40.fullmatch(values["control_plane_sha"]) or values["control_plane_sha"] != control_plane_sha:
        raise PaidAuthorizationBridgeError("authorization control-plane identity does not match")
    if (not _SHA64.fullmatch(values["gateway_plan_fingerprint"]) or
            values["gateway_plan_fingerprint"] != plan_fingerprint(gateway_plan)):
        raise PaidAuthorizationBridgeError("authorization Gateway plan fingerprint does not match")
    if (not _SHA64.fullmatch(values["core_plan_fingerprint"]) or
            values["core_plan_fingerprint"] != core_plan.fingerprint().removeprefix("sha256:")):
        raise PaidAuthorizationBridgeError("authorization core plan fingerprint does not match")

    binding = gateway_plan.selection_binding
    if (gateway_plan.provider != "runpod" or values["provider"] != gateway_plan.provider or
            binding.provider != gateway_plan.provider or values["resource_id"] != binding.resource_id or
            not re.fullmatch(LOWERCASE_SHA256_FRAGMENT, values["image_digest"]) or
            values["image_digest"] != gateway_plan.image_digest):
        raise PaidAuthorizationBridgeError("authorization provider, resource, or image does not match")
    requirements = gateway_plan.device_requirement
    profile, gpu_count = requirements.get("gpu_profile"), requirements.get("gpu_count")
    runtime = envelope.get("runtime_seconds")
    if (not isinstance(profile, str) or not profile or type(gpu_count) is not int or gpu_count < 1 or
            type(runtime) is not int or runtime != gateway_plan.runtime_seconds or runtime % 60 != 0 or
            core_plan.gpu_profile != profile or core_plan.gpu_count != gpu_count or
            core_plan.max_runtime_minutes != runtime // 60):
        raise PaidAuthorizationBridgeError("authorization GPU or runtime binding does not match")
    try:
        authorized_cost = _decimal(values["max_cost_usd"], "max_cost_usd")
    except PaidAuthorizationBridgeError:
        raise
    if (values["max_cost_usd"] != format(core_plan.max_cost_usd, "f") or
            authorized_cost != gateway_plan.max_cost_usd or core_plan.max_cost_usd != authorized_cost or
            core_plan.provider != gateway_plan.provider or
            core_plan.provider_resource_id != binding.resource_id or
            core_plan.target_repo != gateway_plan.repository or
            core_plan.target_sha != gateway_plan.source_sha or
            core_plan.image_digest != gateway_plan.image_digest or
            core_plan.authorization_reference != values["authorization_reference"]):
        raise PaidAuthorizationBridgeError("authorization core plan mapping does not match")
    try:
        revoked = is_revoked(issuer, values["revocation_id"])
    except Exception as exc:
        raise PaidAuthorizationBridgeError("authorization revocation status is unavailable") from exc
    if type(revoked) is not bool:
        raise PaidAuthorizationBridgeError("authorization revocation status is invalid")
    if revoked:
        raise PaidAuthorizationBridgeError("authorization has been revoked")

    return VerifiedPaidAuthorization(
        authorization_id=values["authorization_id"], revocation_id=values["revocation_id"],
        issuer=issuer, run_id=run_id, approval_id=values["approval_id"],
        owner=owner, actor=actor, decision_record_id=decision_record_id,
        gateway_plan_fingerprint=values["gateway_plan_fingerprint"],
        core_plan_fingerprint=values["core_plan_fingerprint"], valid_until=expires,
        authorization_reference=values["authorization_reference"],
    )
