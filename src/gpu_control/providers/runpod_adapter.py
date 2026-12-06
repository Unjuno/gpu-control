from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
from typing import Callable

from ..execution import ApprovedExecutionPlan
from ..human_authorization import HumanAuthorizationError, LiveExecutionPermit
from ..lifecycle import CleanupState, JobObservation, JobState, SubmissionReceipt
from ..results import ArtifactDisposition, OutputArtifact
from .base import (
    ProviderCleanupSnapshot,
    ProviderResultSnapshot,
    ProviderStatusSnapshot,
    ProviderSubmission,
)
from .runpod_network_volume import (
    AuthenticatedRunPodVolumeResult,
    RunPodNetworkVolumeEvidence,
    RunPodNetworkVolumeS3Client,
    collect_runpod_network_volume_result,
)
from .runpod_network_volume_payload import bind_network_volume_to_create_payload
from .runpod_occupancy import RunPodAccountOccupancyEvidence
from .runpod_pricing import RunPodCatalogPricingEvidence
from .runpod_v2_pricing import build_priced_create_pod_payload, validate_created_pod_with_pricing
from .runpod_reconciliation import (
    RunPodPodInventoryEvidence,
    cleanup_reconciled,
    reconcile_ambiguous_create,
)
from .runpod_live_gate import require_runpod_live_allocation_enabled
from .runpod_clock import utc_now
from .runpod_client import RunPodClient
from .runpod_errors import RunPodError
from .runpod_contracts import (
    PublishedImageEvidence,
    RunPodCompletionLaunch,
    require_positive_disk_gb,
)
from .runpod_status import translate_runpod_status


class RunPodAdapterError(RuntimeError):
    """Raised when the live-provider adapter cannot preserve the control-plane contract."""


@dataclass(frozen=True)
class RunPodAdapter:
    """Shared RunPod lifecycle with exact authorization and durable result transport.

    A configured network volume is injected only from trusted control-plane evidence.
    When RunPod reports ``EXITED``, the provider status is deliberately insufficient:
    the adapter authenticates result/completion-v3 files from the fixed-origin volume
    S3 transport and derives terminal success/failure from the signed process exit code.
    Without that transport, EXITED remains rejected.
    """

    client: RunPodClient
    approved_plan: ApprovedExecutionPlan
    published_image: PublishedImageEvidence
    catalog_pricing: RunPodCatalogPricingEvidence
    occupancy_probe: Callable[[ApprovedExecutionPlan], RunPodAccountOccupancyEvidence]
    live_permit: LiveExecutionPermit
    inventory_probe: Callable[[ApprovedExecutionPlan], RunPodPodInventoryEvidence] | None = None
    completion_launch: RunPodCompletionLaunch | None = None
    network_volume: RunPodNetworkVolumeEvidence | None = None
    result_client: RunPodNetworkVolumeS3Client | None = None
    expected_workload_id: str | None = None
    disk_gb: int = 20
    clock: Callable[[], datetime] = utc_now

    def __post_init__(self) -> None:
        if not callable(self.clock):
            raise RunPodAdapterError("RunPod adapter clock must be callable")
        if not isinstance(self.live_permit, LiveExecutionPermit):
            raise RunPodAdapterError("RunPod adapter requires a validated live execution permit")
        try:
            self.approved_plan.validate_shape()
            self.published_image.validate_against_plan(self.approved_plan)
            self.catalog_pricing.validate_against_plan(self.approved_plan)
            self.live_permit.validate_for_plan(self.approved_plan, now_utc=self.clock())
            if self.completion_launch is not None:
                self.completion_launch.validate_against_plan(self.approved_plan)
            if self.network_volume is not None:
                self.network_volume.validate_shape()
                if self.catalog_pricing.cloud != "SECURE":
                    raise RunPodError("RunPod Network Volume result transport requires SECURE cloud")
        except (ValueError, RunPodError, HumanAuthorizationError) as exc:
            raise RunPodAdapterError(str(exc)) from exc
        if self.approved_plan.provider != "runpod":
            raise RunPodAdapterError("RunPod adapter requires a runpod approved plan")
        if not callable(self.occupancy_probe):
            raise RunPodAdapterError("RunPod adapter requires an account occupancy probe")
        if self.inventory_probe is not None and not callable(self.inventory_probe):
            raise RunPodAdapterError("RunPod inventory_probe must be callable when configured")
        require_positive_disk_gb(
            self.disk_gb,
            error_type=RunPodAdapterError,
            error_message="RunPod adapter disk_gb must be a positive integer",
        )
        if self.result_client is not None:
            if self.network_volume is None:
                raise RunPodAdapterError("RunPod result client requires trusted network-volume evidence")
            if self.result_client.network_volume_evidence != self.network_volume:
                raise RunPodAdapterError("RunPod result client is bound to a different network volume")
            if self.completion_launch is None:
                raise RunPodAdapterError("RunPod result client requires an authenticated completion launch")
            if not isinstance(self.expected_workload_id, str) or not self.expected_workload_id.strip():
                raise RunPodAdapterError("RunPod result client requires a trusted workload id")
        elif self.expected_workload_id is not None:
            raise RunPodAdapterError("RunPod expected_workload_id requires a result client")

    @property
    def provider_name(self) -> str:
        return "runpod"

    def _require_plan_identity(self, plan: ApprovedExecutionPlan, *, now_utc: datetime | None = None) -> None:
        try:
            plan.validate_shape()
            checked_at = self.clock() if now_utc is None else now_utc
            self.live_permit.validate_for_plan(plan, now_utc=checked_at)
            self.catalog_pricing.validate_fresh(now_utc=checked_at)
        except (ValueError, HumanAuthorizationError, RunPodError) as exc:
            raise RunPodAdapterError(str(exc)) from exc
        if plan.fingerprint() != self.approved_plan.fingerprint():
            raise RunPodAdapterError("RunPod adapter received a different approved plan")

    def _require_receipt_identity(self, receipt: SubmissionReceipt) -> None:
        try:
            receipt.validate_shape()
        except ValueError as exc:
            raise RunPodAdapterError(str(exc)) from exc
        if receipt.provider != self.provider_name:
            raise RunPodAdapterError("RunPod receipt provider mismatch")
        if receipt.plan_fingerprint != self.approved_plan.fingerprint():
            raise RunPodAdapterError("RunPod receipt plan fingerprint mismatch")
        if receipt.provider_resource_id != self.approved_plan.provider_resource_id:
            raise RunPodAdapterError("RunPod receipt GPU identity mismatch")
        if receipt.image_digest != self.approved_plan.image_digest:
            raise RunPodAdapterError("RunPod receipt image digest mismatch")

    def _probe_before_create(self, plan: ApprovedExecutionPlan) -> RunPodAccountOccupancyEvidence:
        try:
            evidence = self.occupancy_probe(plan)
            if not isinstance(evidence, RunPodAccountOccupancyEvidence):
                raise RunPodError("RunPod occupancy probe returned an invalid evidence type")
            evidence.validate_before_create(plan, now_utc=self.clock())
            return evidence
        except (RunPodError, ValueError) as exc:
            raise RunPodAdapterError(str(exc)) from exc

    def _probe_after_create(self, plan: ApprovedExecutionPlan, pod_id: str) -> None:
        evidence = self.occupancy_probe(plan)
        if not isinstance(evidence, RunPodAccountOccupancyEvidence):
            raise RunPodError("RunPod occupancy probe returned an invalid evidence type")
        evidence.validate_after_create(plan, expected_pod_id=pod_id, now_utc=self.clock())

    def _probe_inventory(self, plan: ApprovedExecutionPlan) -> RunPodPodInventoryEvidence:
        if self.inventory_probe is None:
            raise RunPodAdapterError("RunPod reconciliation inventory is not configured")
        try:
            evidence = self.inventory_probe(plan)
            if not isinstance(evidence, RunPodPodInventoryEvidence):
                raise RunPodError("RunPod inventory probe returned an invalid evidence type")
            evidence.validate_against_plan(plan, now_utc=self.clock())
            return evidence
        except (RunPodError, ValueError) as exc:
            raise RunPodAdapterError(str(exc)) from exc

    def _validate_pod_with_pricing(
        self,
        plan: ApprovedExecutionPlan,
        pod: dict[str, object],
        *,
        expected_network_volume: RunPodNetworkVolumeEvidence | None = None,
    ) -> str:
        """Validate the normalized client response using the active API contract."""

        return validate_created_pod_with_pricing(
            plan,
            self.published_image,
            self.catalog_pricing,
            pod,
            completion=self.completion_launch,
            expected_network_volume=expected_network_volume,
        )

    def _collect_authenticated_volume_result(self) -> AuthenticatedRunPodVolumeResult:
        if self.result_client is None or self.completion_launch is None or self.expected_workload_id is None:
            raise RunPodAdapterError(
                "RunPod EXITED remains ambiguous without configured authenticated network-volume result transport"
            )
        try:
            return collect_runpod_network_volume_result(
                self.result_client,
                challenge=self.completion_launch.challenge,
                secret_key=self.completion_launch.secret_key,
                expected_workload_id=self.expected_workload_id,
            )
        except (RunPodError, ValueError) as exc:
            raise RunPodAdapterError(str(exc)) from exc

    def _require_authenticated_result_transport(self) -> None:
        """Require the complete signer and durable-result path before allocation."""
        if (
            self.inventory_probe is None
            or self.completion_launch is None
            or self.network_volume is None
            or self.result_client is None
            or not isinstance(self.expected_workload_id, str)
            or not self.expected_workload_id.strip()
        ):
            raise RunPodAdapterError(
                "RunPod submission requires reconciliation inventory, the root signer, "
                "and authenticated network-volume result transport"
            )

    def _prove_pod_released(self, pod_id: str) -> None:
        evidence = self._probe_inventory(self.approved_plan)
        try:
            released = cleanup_reconciled(
                evidence,
                self.approved_plan,
                pod_id,
                now_utc=self.clock(),
            )
        except (RunPodError, ValueError) as exc:
            raise RunPodAdapterError("RunPod Pod release reconciliation evidence is invalid") from exc
        if not released:
            raise RunPodAdapterError("RunPod Pod remains active after ambiguous terminate request")

    def _terminate_invalid_created_pod(self, pod_id: str, cause: Exception) -> None:
        try:
            self.client.terminate_pod(pod_id)
        except RunPodError as cleanup_error:
            if self.inventory_probe is None:
                raise RunPodAdapterError(
                    "RunPod post-create validation failed and compensating termination also failed"
                ) from cleanup_error
            try:
                self._prove_pod_released(pod_id)
            except RunPodAdapterError as reconciliation_error:
                raise RunPodAdapterError(
                    "RunPod post-create validation failed and the invalid Pod could not be proven released"
                ) from reconciliation_error
            raise RunPodAdapterError(
                "RunPod post-create validation failed; invalid Pod release was reconciled"
            ) from cause
        raise RunPodAdapterError(
            "RunPod post-create validation failed; the returned Pod was terminated"
        ) from cause

    def _reconcile_create_failure(self, plan: ApprovedExecutionPlan, create_error: RunPodError) -> ProviderSubmission:
        if self.completion_launch is None or self.inventory_probe is None:
            raise create_error
        try:
            evidence = self._probe_inventory(plan)
            candidate_id = reconcile_ambiguous_create(
                evidence,
                plan,
                self.completion_launch.challenge,
                now_utc=self.clock(),
            )
            candidate = self.client.get_pod(candidate_id)
            validated_id = self._validate_pod_with_pricing(
                plan, candidate, expected_network_volume=self.network_volume
            )
            if validated_id != candidate_id:
                raise RunPodError("RunPod reconciled Pod id changed during validation")
            self._probe_after_create(plan, validated_id)
        except RunPodAdapterError:
            raise
        except (RunPodError, ValueError) as reconciliation_error:
            raise RunPodAdapterError(
                "RunPod create outcome is ambiguous and could not be reconciled to one trusted execution"
            ) from reconciliation_error
        return ProviderSubmission(provider_job_id=validated_id)

    def submit(self, plan: ApprovedExecutionPlan) -> ProviderSubmission:
        """Submit exactly once after exact authorization and account checks pass."""

        require_runpod_live_allocation_enabled()
        self._require_authenticated_result_transport()
        self._require_plan_identity(plan)
        occupancy_evidence = self._probe_before_create(plan)
        payload = build_priced_create_pod_payload(
            plan,
            self.published_image,
            self.catalog_pricing,
            disk_gb=self.disk_gb,
            completion=self.completion_launch,
        )
        if self.network_volume is not None:
            payload = bind_network_volume_to_create_payload(payload, self.network_volume)

        # Recheck volatile authorization, price, and occupancy after all preparation
        # and immediately before the provider allocation request.
        create_checked_at = self.clock()
        self._require_plan_identity(plan, now_utc=create_checked_at)
        try:
            occupancy_evidence.validate_before_create(plan, now_utc=create_checked_at)
        except (RunPodError, ValueError) as exc:
            raise RunPodAdapterError(str(exc)) from exc

        try:
            pod = self.client.create_pod(payload, plan=plan, live_permit=self.live_permit)
        except RunPodError as create_error:
            return self._reconcile_create_failure(plan, create_error)

        pod_id = pod.get("id") if isinstance(pod, dict) else None
        try:
            validated_id = self._validate_pod_with_pricing(
                plan, pod, expected_network_volume=self.network_volume
            )
        except RunPodError as validation_error:
            if isinstance(pod_id, str) and pod_id.strip():
                self._terminate_invalid_created_pod(pod_id.strip(), validation_error)
            raise RunPodAdapterError(
                "RunPod post-create validation failed before a trustworthy Pod id was available"
            ) from validation_error

        try:
            self._probe_after_create(plan, validated_id)
        except Exception as occupancy_error:
            self._terminate_invalid_created_pod(validated_id, occupancy_error)
        return ProviderSubmission(provider_job_id=validated_id)

    def observe(self, receipt: SubmissionReceipt) -> ProviderStatusSnapshot:
        self._require_receipt_identity(receipt)
        pod = self.client.get_pod(receipt.provider_job_id)
        pod_id = pod.get("id") if isinstance(pod, dict) else None
        if pod_id != receipt.provider_job_id:
            raise RunPodAdapterError("RunPod status response Pod id does not match submission receipt")
        try:
            if pod.get("status") == "EXITED":
                # Reuse the ordinary identity/cloud/price validator without claiming
                # that EXITED itself is RUNNING. Status interpretation happens only
                # after exact durable completion evidence is authenticated below.
                identity_view = dict(pod)
                identity_view["status"] = "RUNNING"
                self._validate_pod_with_pricing(
                    self.approved_plan,
                    identity_view,
                    expected_network_volume=self.network_volume,
                )
                authenticated = self._collect_authenticated_volume_result()
                state = authenticated.state
                status_reference = (
                    f"runpod-v2:pod:{receipt.provider_job_id}:authenticated-volume:"
                    f"{authenticated.completion_evidence.result_sha256}"
                )
            else:
                self._validate_pod_with_pricing(
                    self.approved_plan,
                    pod,
                    expected_network_volume=self.network_volume,
                )
                state = translate_runpod_status(pod)
                status_reference = f"runpod-v2:pod:{receipt.provider_job_id}:status"
        except RunPodError as exc:
            raise RunPodAdapterError(str(exc)) from exc
        return ProviderStatusSnapshot(
            provider_job_id=receipt.provider_job_id,
            state=state,
            status_reference=status_reference,
        )

    def cleanup(
        self,
        receipt: SubmissionReceipt,
        terminal_observation: JobObservation,
    ) -> ProviderCleanupSnapshot:
        self._require_receipt_identity(receipt)
        if terminal_observation.provider_job_id != receipt.provider_job_id:
            raise RunPodAdapterError("RunPod cleanup observation job id mismatch")
        if terminal_observation.plan_fingerprint != receipt.plan_fingerprint:
            raise RunPodAdapterError("RunPod cleanup observation plan fingerprint mismatch")
        if not terminal_observation.terminal:
            raise RunPodAdapterError("RunPod cleanup requires a terminal observation")
        try:
            self.client.terminate_pod(receipt.provider_job_id)
            cleanup_reference = f"runpod-v2:pod:{receipt.provider_job_id}:terminated"
        except RunPodError as cleanup_error:
            if self.inventory_probe is None:
                raise cleanup_error
            try:
                self._prove_pod_released(receipt.provider_job_id)
            except RunPodAdapterError as reconciliation_error:
                raise RunPodAdapterError(
                    "RunPod cleanup failed and the exact Pod could not be proven released"
                ) from reconciliation_error
            cleanup_reference = f"runpod-v2:pod:{receipt.provider_job_id}:reconciled-released"
        return ProviderCleanupSnapshot(
            provider_job_id=receipt.provider_job_id,
            cleanup_state=CleanupState.COMPLETED,
            cleanup_reference=cleanup_reference,
        )

    def collect_results(
        self,
        receipt: SubmissionReceipt,
        lifecycle_observation: JobObservation,
    ) -> ProviderResultSnapshot:
        self._require_receipt_identity(receipt)
        if not lifecycle_observation.finalized:
            raise RunPodAdapterError("RunPod result collection requires finalized lifecycle state")
        if lifecycle_observation.state not in {JobState.SUCCEEDED, JobState.FAILED}:
            raise RunPodAdapterError("RunPod authenticated result collection requires succeeded or failed state")
        authenticated = self._collect_authenticated_volume_result()
        if authenticated.state is not lifecycle_observation.state:
            raise RunPodAdapterError("RunPod collected result state does not match finalized lifecycle state")
        result_digest = "sha256:" + hashlib.sha256(authenticated.result_bytes).hexdigest()
        completion_digest = "sha256:" + hashlib.sha256(authenticated.completion_bytes).hexdigest()
        artifacts = (
            OutputArtifact(
                name="result.json",
                sha256=result_digest,
                size_bytes=len(authenticated.result_bytes),
                media_type="application/json",
                reference=f"{authenticated.collection_reference}:result.json",
                disposition=ArtifactDisposition.COLLECTED,
            ),
            OutputArtifact(
                name="completion-v3.json",
                sha256=completion_digest,
                size_bytes=len(authenticated.completion_bytes),
                media_type="application/json",
                reference=f"{authenticated.collection_reference}:completion-v3.json",
                disposition=ArtifactDisposition.COLLECTED,
            ),
        )
        return ProviderResultSnapshot(
            provider_job_id=receipt.provider_job_id,
            log_bytes_retained=0,
            logs_truncated=False,
            artifacts=artifacts,
        )


# Preserve the original public REST-v2 constructor and exception as identity-
# preserving aliases while giving the shared lifecycle its canonical name.
RunPodV2Adapter = RunPodAdapter
RunPodV2AdapterError = RunPodAdapterError
