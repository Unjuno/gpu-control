from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Protocol, runtime_checkable

from ..execution import ApprovedExecutionPlan
from ..lifecycle import CleanupState, JobObservation, JobState, SubmissionReceipt
from ..results import OutputArtifact
from ..text_contract import require_control_text
from ..utc_timestamp import UtcTimestampError, format_utc_timestamp


class ProviderContractError(ValueError):
    """Raised when a provider adapter violates the control-plane contract."""


def format_provider_utc_timestamp(value: datetime, field: str) -> str:
    """Format provider-boundary UTC timestamps with the stable contract error."""
    try:
        return format_utc_timestamp(value)
    except UtcTimestampError as exc:
        if exc.reason == "not_datetime":
            raise ProviderContractError(f"{field} must be a datetime") from exc
        raise ProviderContractError(f"{field} must be timezone-aware UTC") from exc


@dataclass(frozen=True)
class ProviderSubmission:
    """Minimal untrusted response returned when a provider accepts a job."""

    provider_job_id: str


@dataclass(frozen=True)
class ProviderStatusSnapshot:
    """Provider-reported job status before control-plane correlation."""

    provider_job_id: str
    state: JobState
    status_reference: str


@dataclass(frozen=True)
class ProviderCleanupSnapshot:
    """Provider-reported cleanup state for a terminal job."""

    provider_job_id: str
    cleanup_state: CleanupState
    cleanup_reference: str


@dataclass(frozen=True)
class ProviderResultSnapshot:
    """Provider-translated bounded result metadata before result-policy validation."""

    provider_job_id: str
    log_bytes_retained: int
    logs_truncated: bool
    artifacts: tuple[OutputArtifact, ...]


@runtime_checkable
class ProviderAdapter(Protocol):
    """Narrow boundary implemented by a concrete GPU provider backend.

    Provider adapters receive only an already-approved plan or lifecycle state.
    They must not accept raw workflow/user inputs as an alternative allocation path.
    Returned provider data remains untrusted until the control-plane controller
    validates identity, transitions, and result policy.
    """

    @property
    def provider_name(self) -> str:
        """Canonical provider identifier handled by this adapter."""
        ...

    def submit(self, plan: ApprovedExecutionPlan) -> ProviderSubmission:
        """Perform one provider submission request and return its job identity."""
        ...

    def observe(self, receipt: SubmissionReceipt) -> ProviderStatusSnapshot:
        """Read current provider status for a previously submitted job."""
        ...

    def cleanup(
        self,
        receipt: SubmissionReceipt,
        terminal_observation: JobObservation,
    ) -> ProviderCleanupSnapshot:
        """Stop/delete provider resources for a terminal job."""
        ...

    def collect_results(
        self,
        receipt: SubmissionReceipt,
        lifecycle_observation: JobObservation,
    ) -> ProviderResultSnapshot:
        """Translate bounded provider result metadata without mutating provider state.

        The controller may call this either against a terminal pre-cleanup observation
        when provider evidence is ephemeral, or against a cleanup-finalized observation
        for providers whose result transport survives resource deletion.
        """
        ...


_PROVIDER_IDENTIFIER_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")


def is_canonical_provider_identifier(value: object) -> bool:
    """Return whether a provider identifier has the public canonical syntax."""
    return isinstance(value, str) and _PROVIDER_IDENTIFIER_RE.fullmatch(value) is not None


def require_adapter_provider(
    adapter: ProviderAdapter,
    *,
    expected_provider: str | None = None,
) -> str:
    """Validate an adapter's declared provider and optionally bind it to a plan."""
    try:
        provider = adapter.provider_name
    except Exception as exc:
        raise ProviderContractError("provider adapter must expose provider_name") from exc
    provider = require_control_text(
        provider,
        "provider adapter name",
        max_length=64,
        error_type=ProviderContractError,
    )
    if not is_canonical_provider_identifier(provider):
        raise ProviderContractError(
            "provider adapter name must be a canonical lowercase identifier"
        )
    if expected_provider is not None and provider != expected_provider:
        raise ProviderContractError(
            f"provider adapter {provider!r} does not match lifecycle provider "
            f"{expected_provider!r}"
        )
    return provider


def require_provider_job_id(value: object) -> str:
    """Validate the bounded provider job identifier shared by lifecycle paths."""
    return require_control_text(
        value,
        "provider_job_id",
        max_length=512,
        error_type=ProviderContractError,
    )
