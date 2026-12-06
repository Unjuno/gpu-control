from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import re
from typing import Any, Iterable, Mapping

from ..completion import CompletionChallenge, CompletionEvidence, CompletionEvidenceError, verify_completion
from ..lifecycle import JobState
from .runpod_errors import RunPodError
from .runpod_result_contract import (
    freeze_runpod_result_payload,
    parse_runpod_result_object,
    validate_runpod_result_identity,
    validate_runpod_result_schema,
)

RESULT_MARKER = "GPU_CONTROL_RESULT_JSON_V1:"
COMPLETION_MARKER = "GPU_CONTROL_COMPLETION_JSON_V2:"
MAX_MARKER_BYTES = 16 * 1024
MAX_SCAN_LINES = 5000
MAX_SCAN_BYTES = 512 * 1024

_WORKLOAD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_BASE64URL_RE = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")


@dataclass(frozen=True)
class AuthenticatedRunPodLogResult:
    """Exact result/completion bytes authenticated from one Pod's container logs.

    ``result_payload`` is recursively immutable. Authentication establishes that
    the exact result bytes were signed by the workload-side completion signer; it
    does not by itself establish that every scientific acceptance criterion passed.
    """

    state: JobState
    process_exit_code: int
    result_bytes: bytes
    completion_bytes: bytes
    result_payload: Mapping[str, Any]
    completion_evidence: CompletionEvidence


def _select_markers(lines: Iterable[str]) -> tuple[str, str]:
    """Scan a bounded log iterable once while retaining only marker candidates."""

    result_line: str | None = None
    completion_line: str | None = None
    scanned_lines = 0
    scanned_bytes = 0

    for line in lines:
        if not isinstance(line, str):
            raise RunPodError("RunPod container log line must be a string")
        scanned_lines += 1
        if scanned_lines > MAX_SCAN_LINES:
            raise RunPodError("RunPod container log scan exceeded bounded line count")

        remaining_bytes = MAX_SCAN_BYTES - scanned_bytes
        # UTF-8 uses at least one byte per Unicode code point. Reject an obviously
        # oversized provider line before materializing an encoded copy.
        if len(line) > remaining_bytes:
            raise RunPodError("RunPod container log scan exceeded bounded byte count")
        try:
            encoded_line = line.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise RunPodError("RunPod container log line is not valid UTF-8 text") from exc
        if len(encoded_line) > remaining_bytes:
            raise RunPodError("RunPod container log scan exceeded bounded byte count")
        scanned_bytes += len(encoded_line)

        if line.startswith(RESULT_MARKER):
            if result_line is not None:
                raise RunPodError(f"expected exactly one {RESULT_MARKER[:-1]} log marker")
            result_line = line
        elif line.startswith(COMPLETION_MARKER):
            if completion_line is not None:
                raise RunPodError(f"expected exactly one {COMPLETION_MARKER[:-1]} log marker")
            completion_line = line

    if result_line is None:
        raise RunPodError(f"expected exactly one {RESULT_MARKER[:-1]} log marker")
    if completion_line is None:
        raise RunPodError(f"expected exactly one {COMPLETION_MARKER[:-1]} log marker")
    return result_line, completion_line


def _decode_marker(line: str, marker: str) -> bytes:
    if not line.startswith(marker):
        raise RunPodError(f"expected {marker[:-1]} log marker")
    try:
        line_bytes = line.encode("ascii")
    except UnicodeEncodeError as exc:
        raise RunPodError(f"{marker[:-1]} log marker must be ASCII") from exc
    if len(line_bytes) > MAX_MARKER_BYTES:
        raise RunPodError(f"{marker[:-1]} log marker exceeds bounded encoded size")

    encoded = line[len(marker):]
    if not encoded:
        raise RunPodError(f"{marker[:-1]} log marker payload is empty")
    if not _BASE64URL_RE.fullmatch(encoded):
        raise RunPodError(f"{marker[:-1]} log marker is not valid base64url")
    try:
        raw = base64.b64decode(encoded.encode("ascii"), altchars=b"-_", validate=True)
    except Exception as exc:
        raise RunPodError(f"{marker[:-1]} log marker is not valid base64url") from exc
    if base64.urlsafe_b64encode(raw).decode("ascii") != encoded:
        raise RunPodError(f"{marker[:-1]} log marker is not valid base64url")
    return raw


def _validated_process_exit_code(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RunPodError("trusted process_exit_code must be an integer")
    if not 0 <= value <= 255:
        raise RunPodError("trusted process_exit_code must be between 0 and 255")
    return value


def _validated_expected_workload_id(value: object) -> str:
    if not isinstance(value, str) or not _WORKLOAD_ID_RE.fullmatch(value):
        raise RunPodError("trusted expected_workload_id is invalid")
    return value


def authenticate_runpod_log_result(
    lines: Iterable[str],
    *,
    challenge: CompletionChallenge,
    secret_key: bytes,
    process_exit_code: int,
    expected_workload_id: str,
) -> AuthenticatedRunPodLogResult:
    """Authenticate one exact bounded Orbitune result/completion marker pair.

    This function performs no network or provider calls. The caller must supply
    complete bounded container-log lines from the exact provider execution,
    a trusted process exit code for that same execution, and the workload id from
    trusted control-plane state. An authenticated result marker alone can never
    establish successful execution.
    """

    challenge.validate_shape()
    trusted_exit_code = _validated_process_exit_code(process_exit_code)
    trusted_workload_id = _validated_expected_workload_id(expected_workload_id)
    result_line, completion_line = _select_markers(lines)
    result_bytes = _decode_marker(result_line, RESULT_MARKER)
    completion_bytes = _decode_marker(completion_line, COMPLETION_MARKER)
    result_payload = parse_runpod_result_object(result_bytes, "result")
    completion_payload = parse_runpod_result_object(completion_bytes, "completion")

    try:
        evidence = CompletionEvidence.from_dict(completion_payload)
        result_sha256 = "sha256:" + hashlib.sha256(result_bytes).hexdigest()
        verify_completion(
            challenge,
            evidence,
            secret_key=secret_key,
            expected_result_sha256=result_sha256,
        )
    except CompletionEvidenceError as exc:
        raise RunPodError(str(exc)) from exc

    status = validate_runpod_result_identity(
        result_payload,
        challenge=challenge,
        expected_workload_id=trusted_workload_id,
    )
    validate_runpod_result_schema(result_payload)

    if status == "pass":
        if trusted_exit_code != 0:
            raise RunPodError("authenticated pass result disagrees with nonzero process exit code")
        state = JobState.SUCCEEDED
    else:
        if trusted_exit_code == 0:
            raise RunPodError("authenticated fail result disagrees with zero process exit code")
        state = JobState.FAILED

    frozen_payload = freeze_runpod_result_payload(result_payload)
    assert isinstance(frozen_payload, Mapping)
    return AuthenticatedRunPodLogResult(
        state=state,
        process_exit_code=trusted_exit_code,
        result_bytes=result_bytes,
        completion_bytes=completion_bytes,
        result_payload=frozen_payload,
        completion_evidence=evidence,
    )
