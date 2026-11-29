from __future__ import annotations

import base64
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import re
from typing import Any, Callable, Mapping, TYPE_CHECKING
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request

from ..completion import CompletionChallenge, CompletionEvidenceError
from ..execution import ApprovedExecutionPlan, ExecutionGateError
from ..human_authorization import LiveExecutionPermit
from ..http_security import open_no_redirect, read_bounded
from ..json_object import JsonObjectError, load_json_object
from ..lifecycle import JobState
from .runpod_live_gate import require_runpod_live_allocation_enabled, validate_runpod_create_authorization
from ..hex import (
    LOWERCASE_SHA256_FRAGMENT,
    LOWERCASE_SHA256_PATTERN,
)


if TYPE_CHECKING:
    from .runpod_network_volume import RunPodNetworkVolumeEvidence


RUNPOD_V2_BASE_URL = "https://api.runpod.io/v2"
_SHA256_RE = re.compile(LOWERCASE_SHA256_PATTERN)
_IMAGE_REFERENCE_RE = re.compile(
    rf"^[a-z0-9.-]+(?::[0-9]+)?(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)+@{LOWERCASE_SHA256_FRAGMENT}$"
)
_ALLOWED_CLOUDS = {"SECURE", "COMMUNITY"}
_MAX_API_RESPONSE_BYTES = 2 * 1024 * 1024
_MAX_ACCOUNT_PODS = 256
_MAX_LIST_POD_PAGES = 32


class RunPodV2Error(RuntimeError):
    """Raised when the RunPod API v2 boundary is malformed or unsafe."""


@dataclass(frozen=True)
class PublishedImageEvidence:
    """Trusted publication evidence for the immutable image submitted to RunPod.

    The approved plan binds the image content by digest. This evidence adds the
    pullable registry location and binds it back to the exact approved-plan
    fingerprint. It is intentionally not accepted as arbitrary workflow input.
    """

    plan_fingerprint: str
    image_reference: str
    image_digest: str
    verification_reference: str
    schema_version: int = 1

    def validate_against_plan(self, plan: ApprovedExecutionPlan) -> None:
        plan.validate_shape()
        if self.schema_version != 1:
            raise RunPodV2Error("unsupported published image evidence schema_version")
        if not isinstance(self.plan_fingerprint, str) or not _SHA256_RE.fullmatch(self.plan_fingerprint):
            raise RunPodV2Error("published image plan_fingerprint must be a lowercase sha256 fingerprint")
        if self.plan_fingerprint != plan.fingerprint():
            raise RunPodV2Error("published image evidence does not match the approved plan fingerprint")
        if not isinstance(self.image_digest, str) or not _SHA256_RE.fullmatch(self.image_digest):
            raise RunPodV2Error("published image digest must be a lowercase sha256 digest")
        if self.image_digest != plan.image_digest:
            raise RunPodV2Error("published image digest does not match the approved plan")
        if not isinstance(self.image_reference, str) or not _IMAGE_REFERENCE_RE.fullmatch(self.image_reference):
            raise RunPodV2Error("image_reference must be an explicit registry/repository@sha256:digest reference")
        if not self.image_reference.endswith(f"@{self.image_digest}"):
            raise RunPodV2Error("image_reference digest does not match published image digest")
        if not isinstance(self.verification_reference, str) or not self.verification_reference.strip():
            raise RunPodV2Error("published image verification_reference is required")
        if self.verification_reference != self.verification_reference.strip():
            raise RunPodV2Error("published image verification_reference must not contain surrounding whitespace")


@dataclass(frozen=True)
class RunPodCompletionLaunch:
    """Ephemeral trusted completion material used only while creating one Pod.

    The challenge is safe to persist separately. The secret key is intentionally
    excluded from repr/serialization and must be supplied from protected
    control-plane state. It is sent only to the digest-pinned image's root-owned
    completion wrapper. That wrapper must remove it from its own environment
    before starting the fixed unprivileged training process. This authenticates
    the boundary between the trusted wrapper and training code; it does not
    attest the RunPod host or an account administrator.
    """

    challenge: CompletionChallenge
    secret_key: bytes = field(repr=False)

    def validate_against_plan(self, plan: ApprovedExecutionPlan) -> None:
        try:
            self.challenge.validate_shape()
        except CompletionEvidenceError as exc:
            raise RunPodV2Error(str(exc)) from exc
        plan.validate_shape()
        if self.challenge.plan_fingerprint != plan.fingerprint():
            raise RunPodV2Error("completion challenge does not match approved plan fingerprint")
        if self.challenge.source_sha != plan.target_sha:
            raise RunPodV2Error("completion challenge source_sha does not match approved plan")
        if self.challenge.image_digest != plan.image_digest:
            raise RunPodV2Error("completion challenge image_digest does not match approved plan")
        if not isinstance(self.secret_key, bytes) or len(self.secret_key) < 32:
            raise RunPodV2Error("completion secret key must contain at least 32 bytes")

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


def build_create_pod_payload(
    plan: ApprovedExecutionPlan,
    image: PublishedImageEvidence,
    *,
    disk_gb: int = 20,
    cloud: str = "SECURE",
    completion: RunPodCompletionLaunch | None = None,
) -> dict[str, object]:
    """Build the minimal RunPod v2 create-pod body from trusted inputs only."""

    try:
        plan.validate_shape()
    except ExecutionGateError as exc:
        raise RunPodV2Error(str(exc)) from exc
    if plan.provider != "runpod":
        raise RunPodV2Error("RunPod v2 payload requires a runpod approved plan")
    image.validate_against_plan(plan)
    if isinstance(disk_gb, bool) or not isinstance(disk_gb, int) or disk_gb < 1:
        raise RunPodV2Error("disk_gb must be a positive integer")
    if cloud not in _ALLOWED_CLOUDS:
        raise RunPodV2Error("cloud must be SECURE or COMMUNITY")

    name = f"gpu-control-{plan.fingerprint()[7:19]}"
    environment = None
    if completion is not None:
        environment = completion.provider_environment(plan)
        name = completion.challenge.execution_name

    payload: dict[str, object] = {
        "name": name,
        "image": image.image_reference,
        "gpu": {
            "id": plan.provider_resource_id,
            "count": plan.gpu_count,
        },
        "disk": disk_gb,
        "cloud": cloud,
        "globalNetworking": False,
    }
    if environment is not None:
        payload["env"] = environment
    return payload


def _require_mapping(payload: object, label: str) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise RunPodV2Error(f"{label} must be a JSON object")
    return payload


def _parse_positive_decimal(value: object, field: str) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise RunPodV2Error(f"{field} must be a decimal number") from exc
    if not parsed.is_finite() or parsed <= 0:
        raise RunPodV2Error(f"{field} must be finite and positive")
    return parsed


def validate_created_pod(
    plan: ApprovedExecutionPlan,
    image: PublishedImageEvidence,
    pod: Mapping[str, Any],
    *,
    completion: RunPodCompletionLaunch | None = None,
    expected_network_volume: RunPodNetworkVolumeEvidence | None = None,
) -> str:
    """Validate RunPod's create response before it becomes lifecycle identity."""

    image.validate_against_plan(plan)
    if completion is not None:
        completion.validate_against_plan(plan)
        if pod.get("name") != completion.challenge.execution_name:
            raise RunPodV2Error("RunPod create response name does not match pre-create execution identity")
    pod_id = pod.get("id")
    if not isinstance(pod_id, str) or not pod_id.strip():
        raise RunPodV2Error("RunPod create response is missing pod id")
    if pod.get("image") != image.image_reference:
        raise RunPodV2Error("RunPod create response image does not match published image")
    if expected_network_volume is not None:
        expected_network_volume.validate_shape()
        if pod.get("cloud") != "SECURE":
            raise RunPodV2Error("RunPod Network Volume result transport requires SECURE cloud")
        if pod.get("dataCenterId") != expected_network_volume.data_center_id:
            raise RunPodV2Error("RunPod Pod datacenter does not match the trusted network volume")
        mounts = _require_mapping(pod.get("mounts"), "RunPod Pod mounts")
        if "persistent" in mounts or "global" in mounts:
            raise RunPodV2Error("RunPod Pod has conflicting storage mounts for the network volume")
        network_mounts = mounts.get("network")
        if not isinstance(network_mounts, list) or len(network_mounts) != 1:
            raise RunPodV2Error("RunPod Pod network volume mount is missing or ambiguous")
        network_mount = _require_mapping(network_mounts[0], "RunPod Pod network volume mount")
        if network_mount.get("volumeId") != expected_network_volume.network_volume_id:
            raise RunPodV2Error("RunPod Pod network volume id does not match trusted evidence")
        if network_mount.get("path") != expected_network_volume.mount_path:
            raise RunPodV2Error("RunPod Pod network volume mount path does not match trusted evidence")
    gpu = _require_mapping(pod.get("gpu"), "RunPod create response gpu")
    if gpu.get("id") != plan.provider_resource_id or gpu.get("count") != plan.gpu_count:
        raise RunPodV2Error("RunPod create response GPU identity does not match approved plan")
    hourly_cost = _parse_positive_decimal(pod.get("cost"), "RunPod create response cost")
    if hourly_cost > plan.verified_hourly_price_usd:
        raise RunPodV2Error("RunPod create response cost exceeds verified approved price")
    translate_pod_status(pod)
    return pod_id.strip()


def translate_pod_status(pod: Mapping[str, Any]) -> JobState:
    """Translate only unambiguous RunPod v2 states into control-plane states."""

    status = pod.get("status")
    if status in {"PROVISIONING", "STARTING"}:
        return JobState.SUBMITTED
    if status == "RUNNING":
        return JobState.RUNNING
    if status == "ERROR":
        return JobState.FAILED
    if status == "TERMINATED":
        return JobState.CANCELLED
    if status == "EXITED":
        raise RunPodV2Error(
            "RunPod EXITED is ambiguous; workload completion evidence is required before assigning a terminal outcome"
        )
    raise RunPodV2Error("RunPod pod status is unknown or missing")


class RunPodV2HttpClient:
    """Small fixed-origin HTTP client for RunPod REST API v2.

    The class is not wired to any CLI or workflow. Tests inject an opener so CI
    never contacts RunPod. The production default origin is fixed to prevent an
    API key from being redirected to an arbitrary host.
    """

    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 10.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise RunPodV2Error("RunPod API key is required")
        if api_key != api_key.strip() or any(character.isspace() for character in api_key):
            raise RunPodV2Error("RunPod API key must not contain whitespace")
        if timeout <= 0:
            raise RunPodV2Error("RunPod HTTP timeout must be positive")
        self._api_key = api_key
        self._timeout = timeout
        if opener is not None and not callable(opener):
            raise RunPodV2Error("RunPod HTTP opener must be callable")
        self._opener = opener or open_no_redirect

    def _request(
        self,
        method: str,
        path: str,
        *,
        expected_status: int,
        body: Mapping[str, Any] | None = None,
        plan: ApprovedExecutionPlan | None = None,
        live_permit: LiveExecutionPermit | None = None,
    ) -> dict[str, Any] | None:
        if not path.startswith("/") or path.startswith("//"):
            raise RunPodV2Error("RunPod API path must be an absolute single-origin path")
        normalized_path = path.split("?", 1)[0]
        secret_bearing_create = (
            method.upper() == "POST"
            and normalized_path == "/pods"
            and isinstance(body, Mapping)
            and isinstance(body.get("env"), Mapping)
            and "GPU_CONTROL_COMPLETION_KEY_B64" in body["env"]
        )
        if method.upper() == "POST" and (
            normalized_path == "/pods" or normalized_path.endswith("/action")
        ):
            require_runpod_live_allocation_enabled()
        if (
            method.upper() == "POST"
            and normalized_path.endswith("/action")
            and isinstance(body, Mapping)
            and isinstance(body.get("action"), str)
            and body.get("action") in {"start", "restart"}
        ):
            raise RunPodV2Error(
                "RunPod start/restart is disabled until an authorized owned-Pod lifecycle path exists"
            )
        if method.upper() == "POST" and normalized_path == "/pods":
            if plan is None or live_permit is None:
                raise RunPodV2Error("RunPod create requires an approved plan and issued live permit")
            try:
                validate_runpod_create_authorization(plan, live_permit)
            except ValueError as exc:
                raise RunPodV2Error(str(exc)) from exc
        data = None
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": "gpu-control",
        }
        if body is not None:
            data = json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(f"{RUNPOD_V2_BASE_URL}{path}", data=data, headers=headers, method=method)
        try:
            with self._opener(request, timeout=self._timeout) as response:
                status = getattr(response, "status", None)
                raw = read_bounded(response, max_bytes=_MAX_API_RESPONSE_BYTES)
        except HTTPError as exc:
            detail = ""
            try:
                payload = load_json_object(
                    read_bounded(exc, max_bytes=_MAX_API_RESPONSE_BYTES),
                    "RunPod API error response",
                    max_bytes=_MAX_API_RESPONSE_BYTES,
                )
                if (
                    not secret_bearing_create
                    and isinstance(payload, dict)
                    and isinstance(payload.get("detail"), str)
                ):
                    detail = f": {payload['detail']}"
            except (JsonObjectError, OSError, ValueError):
                pass
            raise RunPodV2Error(f"RunPod API returned HTTP {exc.code}{detail}") from exc
        except URLError as exc:
            raise RunPodV2Error("RunPod API could not be reached") from exc
        except ValueError as exc:
            raise RunPodV2Error(f"RunPod API response was rejected: {exc}") from exc

        if status != expected_status:
            raise RunPodV2Error(f"RunPod API returned unexpected HTTP status {status}")
        if expected_status == 204:
            if raw not in {b"", None}:
                raise RunPodV2Error("RunPod 204 response unexpectedly contained a body")
            return None
        try:
            payload = load_json_object(
                raw,
                "RunPod API response",
                max_bytes=_MAX_API_RESPONSE_BYTES,
            )
        except JsonObjectError as exc:
            if exc.reason == "not_object":
                raise RunPodV2Error("RunPod API returned a non-object JSON response") from exc
            raise RunPodV2Error("RunPod API returned invalid JSON") from exc
        return payload

    def list_gpu_types(self, *, cloud: str = "SECURE", count: int = 1) -> dict[str, Any]:
        if cloud not in _ALLOWED_CLOUDS:
            raise RunPodV2Error("cloud must be SECURE or COMMUNITY")
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise RunPodV2Error("count must be a positive integer")
        path = f"/catalog/gpus?include=AVAILABILITY&product=POD&count={count}&cloud={quote(cloud)}"
        payload = self._request("GET", path, expected_status=200)
        assert payload is not None
        if not isinstance(payload.get("gpus"), list):
            raise RunPodV2Error("RunPod GPU catalog response is missing gpus")
        return payload

    def list_pods(self) -> dict[str, Any]:
        """Return the complete bounded v2 account Pod list.

        RunPod v2 uses cursor pagination. Occupancy and reconciliation must never
        mistake a partial page for an empty account, so malformed pages and
        inventories beyond the local 256-Pod evidence bound fail closed.
        """

        pods: list[Any] = []
        seen_ids: set[str] = set()
        seen_cursors: set[str] = set()
        cursor: str | None = None
        page_count = 0
        while True:
            page_count += 1
            if page_count > _MAX_LIST_POD_PAGES:
                raise RunPodV2Error("RunPod List Pods pagination exceeds bounded page count")
            remaining = _MAX_ACCOUNT_PODS - len(pods)
            if remaining < 1:
                raise RunPodV2Error("RunPod account Pod inventory exceeds bounded Pod count")
            query: dict[str, str | int] = {"limit": remaining}
            if cursor is not None:
                query["cursor"] = cursor
            path = f"/pods?{urlencode(query)}"
            page = self._request("GET", path, expected_status=200)
            assert page is not None
            raw_pods = page.get("pods")
            if not isinstance(raw_pods, list):
                raise RunPodV2Error("RunPod List Pods response is missing pods")
            if len(raw_pods) > remaining:
                raise RunPodV2Error("RunPod List Pods page exceeds requested bound")
            for pod in raw_pods:
                if not isinstance(pod, Mapping):
                    raise RunPodV2Error("RunPod List Pods entry must be a JSON object")
                pod_id = pod.get("id")
                if not isinstance(pod_id, str) or not pod_id.strip() or pod_id != pod_id.strip():
                    raise RunPodV2Error("RunPod List Pods id is invalid")
                if pod_id in seen_ids:
                    raise RunPodV2Error("RunPod List Pods response contains duplicate Pod ids")
                seen_ids.add(pod_id)
            pods.extend(raw_pods)

            pagination = page.get("pagination")
            if not isinstance(pagination, Mapping):
                raise RunPodV2Error("RunPod List Pods response is missing pagination metadata")
            has_next = pagination.get("hasNextPage")
            next_cursor = pagination.get("nextCursor")
            if type(has_next) is not bool:
                raise RunPodV2Error("RunPod List Pods pagination hasNextPage must be a boolean")
            if not has_next:
                if next_cursor is not None:
                    raise RunPodV2Error("RunPod List Pods has a cursor despite having no next page")
                return {"pods": pods}
            if len(pods) >= _MAX_ACCOUNT_PODS:
                raise RunPodV2Error("RunPod account Pod inventory exceeds bounded Pod count")
            if not isinstance(next_cursor, str) or not next_cursor or next_cursor != next_cursor.strip():
                raise RunPodV2Error("RunPod List Pods nextCursor is invalid")
            if next_cursor in seen_cursors:
                raise RunPodV2Error("RunPod List Pods pagination cursor repeated")
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    def create_pod(
        self,
        payload: Mapping[str, Any],
        *,
        plan: ApprovedExecutionPlan | None = None,
        live_permit: LiveExecutionPermit | None = None,
    ) -> dict[str, Any]:
        require_runpod_live_allocation_enabled()
        if plan is None or live_permit is None:
            raise RunPodV2Error("RunPod create requires an approved plan and issued live permit")
        try:
            validate_runpod_create_authorization(plan, live_permit)
        except ValueError as exc:
            raise RunPodV2Error(str(exc)) from exc
        result = self._request(
            "POST",
            "/pods",
            expected_status=201,
            body=payload,
            plan=plan,
            live_permit=live_permit,
        )
        assert result is not None
        return result

    def get_pod(self, pod_id: str) -> dict[str, Any]:
        encoded = self._pod_id(pod_id)
        result = self._request("GET", f"/pods/{encoded}", expected_status=200)
        assert result is not None
        return result

    def terminate_pod(self, pod_id: str) -> None:
        encoded = self._pod_id(pod_id)
        self._request("DELETE", f"/pods/{encoded}", expected_status=204)

    def transition_pod(self, pod_id: str, action: str) -> dict[str, Any] | None:
        if action not in {"start", "stop", "restart", "terminate"}:
            raise RunPodV2Error("unsupported RunPod pod action")
        if action in {"start", "restart"}:
            raise RunPodV2Error(
                "RunPod start/restart is disabled until an authorized owned-Pod lifecycle path exists"
            )
        encoded = self._pod_id(pod_id)
        expected_status = 204 if action == "terminate" else 200
        return self._request(
            "POST",
            f"/pods/{encoded}/action",
            expected_status=expected_status,
            body={"action": action},
        )

    @staticmethod
    def _pod_id(value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise RunPodV2Error("RunPod pod id is required")
        if value != value.strip() or any(character.isspace() for character in value):
            raise RunPodV2Error("RunPod pod id must not contain whitespace")
        return quote(value, safe="")
