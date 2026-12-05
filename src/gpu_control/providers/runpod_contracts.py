"""Version-neutral trusted evidence used by RunPod's REST adapters."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import re

from ..completion import CompletionChallenge, CompletionEvidenceError
from ..execution import ApprovedExecutionPlan
from ..hex import LOWERCASE_SHA256_FRAGMENT, LOWERCASE_SHA256_PATTERN
from ..object_contracts import require_schema_version
from .runpod_errors import RunPodError


RUNPOD_CLOUDS = frozenset({"SECURE", "COMMUNITY"})


def require_runpod_cloud(value: object, *, error_message: str = "cloud must be SECURE or COMMUNITY") -> str:
    """Validate the provider's shared cloud enum without leaking TypeError."""
    if not isinstance(value, str) or value not in RUNPOD_CLOUDS:
        raise RunPodError(error_message)
    return value


def require_positive_disk_gb(
    value: object,
    *,
    error_type: type[Exception] = RunPodError,
    error_message: str = "RunPod disk_gb must be a positive integer",
) -> int:
    """Validate RunPod disk sizing consistently across adapter boundaries."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise error_type(error_message)
    return value


def require_positive_gpu_count(
    value: object,
    *,
    error_message: str = "RunPod GPU count must be a positive integer",
) -> int:
    """Validate GPU count consistently across RunPod API versions."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise RunPodError(error_message)
    return value


_SHA256_RE = re.compile(LOWERCASE_SHA256_PATTERN)
_IMAGE_REFERENCE_RE = re.compile(
    rf"^[a-z0-9.-]+(?::[0-9]+)?(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)+@{LOWERCASE_SHA256_FRAGMENT}$"
)


@dataclass(frozen=True)
class PublishedImageEvidence:
    """Trusted publication evidence for the immutable image submitted to RunPod.

    The approved plan binds image content by digest. This evidence adds a
    pullable registry location and binds it back to the exact plan fingerprint.
    It is intentionally not accepted as arbitrary workflow input.
    """

    plan_fingerprint: str
    image_reference: str
    image_digest: str
    verification_reference: str
    schema_version: int = 1

    def validate_against_plan(self, plan: ApprovedExecutionPlan) -> None:
        plan.validate_shape()
        require_schema_version(self.schema_version, 1, "published image evidence", error_type=RunPodError)
        if not isinstance(self.plan_fingerprint, str) or not _SHA256_RE.fullmatch(self.plan_fingerprint):
            raise RunPodError("published image plan_fingerprint must be a lowercase sha256 fingerprint")
        if self.plan_fingerprint != plan.fingerprint():
            raise RunPodError("published image evidence does not match the approved plan fingerprint")
        if not isinstance(self.image_digest, str) or not _SHA256_RE.fullmatch(self.image_digest):
            raise RunPodError("published image digest must be a lowercase sha256 digest")
        if self.image_digest != plan.image_digest:
            raise RunPodError("published image digest does not match the approved plan")
        if not isinstance(self.image_reference, str) or not _IMAGE_REFERENCE_RE.fullmatch(self.image_reference):
            raise RunPodError("image_reference must be an explicit registry/repository@sha256:digest reference")
        if not self.image_reference.endswith(f"@{self.image_digest}"):
            raise RunPodError("image_reference digest does not match published image digest")
        if not isinstance(self.verification_reference, str) or not self.verification_reference.strip():
            raise RunPodError("published image verification_reference is required")
        if self.verification_reference != self.verification_reference.strip():
            raise RunPodError("published image verification_reference must not contain surrounding whitespace")


@dataclass(frozen=True)
class RunPodCompletionLaunch:
    """Ephemeral trusted completion material used only while creating one Pod.

    The challenge is safe to persist separately. The secret key is intentionally
    excluded from repr/serialization and must be supplied from protected
    control-plane state. It is sent only to the digest-pinned image's root-owned
    completion wrapper. This authenticates that wrapper boundary, not the
    RunPod host or an account administrator.
    """

    challenge: CompletionChallenge
    secret_key: bytes = field(repr=False)

    def validate_against_plan(self, plan: ApprovedExecutionPlan) -> None:
        try:
            self.challenge.validate_shape()
        except CompletionEvidenceError as exc:
            raise RunPodError(str(exc)) from exc
        plan.validate_shape()
        if self.challenge.plan_fingerprint != plan.fingerprint():
            raise RunPodError("completion challenge does not match approved plan fingerprint")
        if self.challenge.source_sha != plan.target_sha:
            raise RunPodError("completion challenge source_sha does not match approved plan")
        if self.challenge.image_digest != plan.image_digest:
            raise RunPodError("completion challenge image_digest does not match approved plan")
        if not isinstance(self.secret_key, bytes) or len(self.secret_key) < 32:
            raise RunPodError("completion secret key must contain at least 32 bytes")

    def provider_environment(self, plan: ApprovedExecutionPlan) -> dict[str, str]:
        self.validate_against_plan(plan)
        return {
            "GPU_CONTROL_COMPLETION_KEY_B64": base64.b64encode(self.secret_key).decode("ascii"),
            "GPU_CONTROL_COMPLETION_KEY_ID": self.challenge.key_id,
            "GPU_CONTROL_COMPLETION_NONCE": self.challenge.nonce,
            "GPU_CONTROL_EXECUTION_NAME": self.challenge.execution_name,
            "GPU_CONTROL_PLAN_FINGERPRINT": self.challenge.plan_fingerprint,
            "GPU_CONTROL_IMAGE_DIGEST": self.challenge.image_digest,
        }
