"""Canonical validation and immutable projection for RunPod result payloads."""
from __future__ import annotations

import math
import re
from types import MappingProxyType
from typing import Any, Mapping

from ..completion import CompletionChallenge
from ..hex import LOWERCASE_SHA256_PATTERN
from ..json_object import JsonObjectError, load_json_object
from ..object_contracts import require_schema_version
from .runpod_errors import RunPodError


_TRAINING_RESULT_KEYS = frozenset(
    {
        "schema_version",
        "workload_id",
        "source_sha",
        "status",
        "purpose",
        "architecture",
        "tokenizer",
        "parameters",
        "device_type",
        "cuda_available",
        "gpu_name",
        "torch_version",
        "cuda_version",
        "steps",
        "batch_size",
        "seq_len",
        "tokens_processed",
        "elapsed_seconds",
        "tokens_per_second",
        "first_training_loss",
        "final_training_loss",
        "validation_history",
        "peak_vram_bytes",
        "artifacts",
    }
)


_WRAPPER_FAILURE_KEYS = frozenset(
    {
        "schema_version",
        "workload_id",
        "source_sha",
        "status",
        "failure_kind",
        "runner_exit_code",
    }
)


_VALIDATION_POINT_KEYS = frozenset({"step", "loss"})


_ARTIFACT_KEYS = frozenset({"name", "bytes", "sha256", "media_type", "transport"})


_SHA256_RE = re.compile(LOWERCASE_SHA256_PATTERN)


def parse_runpod_result_object(
    raw: bytes, label: str, *, source_kind: str = "marker",
) -> dict[str, Any]:
    if source_kind not in {"marker", "object"}:
        raise ValueError("source_kind must be marker or object")
    try:
        return load_json_object(raw, label)
    except JsonObjectError as exc:
        if exc.reason == "duplicate_field":
            message = f"{label} {source_kind} contains duplicate field: {exc.field}"
        elif exc.reason in {"non_finite_number", "non_standard_constant"}:
            message = f"{label} {source_kind} contains a non-finite number at {exc.field}"
        elif exc.reason == "not_object":
            message = f"{label} {source_kind} must contain a JSON object"
        else:
            message = f"{label} {source_kind} is not valid bounded UTF-8 JSON"
        raise RunPodError(message) from exc


def _require_actual_int(value: object, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise RunPodError(f"authenticated result {label} must be an integer >= {minimum}")
    return value


def _require_finite_number(value: object, label: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RunPodError(f"authenticated result {label} must be a finite number")
    try:
        parsed = float(value)
    except (OverflowError, ValueError) as exc:
        raise RunPodError(f"authenticated result {label} must be a finite number") from exc
    if not math.isfinite(parsed) or (positive and parsed <= 0):
        qualifier = "positive finite" if positive else "finite"
        raise RunPodError(f"authenticated result {label} must be a {qualifier} number")
    return parsed


def _require_trimmed_string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise RunPodError(f"authenticated result {label} must be a non-empty trimmed string")
    return value


def validate_runpod_result_identity(
    payload: Mapping[str, Any],
    *,
    challenge: CompletionChallenge,
    expected_workload_id: str,
) -> str:
    schema_version = payload.get("schema_version")
    require_schema_version(
        schema_version, 1, "authenticated result", error_type=RunPodError,
        error_message="authenticated result schema_version must be integer 1",
    )
    if payload.get("workload_id") != expected_workload_id:
        raise RunPodError("authenticated result workload_id does not match trusted expected workload")
    if payload.get("source_sha") != challenge.source_sha:
        raise RunPodError("authenticated result source_sha does not match completion challenge")
    status = payload.get("status")
    if not isinstance(status, str) or status not in {"pass", "fail"}:
        raise RunPodError("authenticated result status must be pass or fail")
    return status


def _validate_validation_history(value: object, *, steps: int) -> None:
    if not isinstance(value, list) or not value:
        raise RunPodError("authenticated result validation_history must be a non-empty array")
    previous_step = 0
    for item in value:
        if not isinstance(item, Mapping) or set(item) != _VALIDATION_POINT_KEYS:
            raise RunPodError("authenticated result validation_history entry fields are invalid")
        step = _require_actual_int(item.get("step"), "validation_history.step", minimum=1)
        _require_finite_number(item.get("loss"), "validation_history.loss")
        if step <= previous_step or step > steps:
            raise RunPodError("authenticated result validation_history steps are not strictly increasing within training")
        previous_step = step
    if previous_step != steps:
        raise RunPodError("authenticated result validation_history must end at the final training step")


def _validate_artifacts(value: object) -> None:
    if not isinstance(value, list) or len(value) != 1:
        raise RunPodError("authenticated result artifacts must contain exactly one checkpoint metadata entry")
    artifact = value[0]
    if not isinstance(artifact, Mapping) or set(artifact) != _ARTIFACT_KEYS:
        raise RunPodError("authenticated result checkpoint metadata fields are invalid")
    if artifact.get("name") != "canary-base.pt":
        raise RunPodError("authenticated result checkpoint name is invalid")
    _require_actual_int(artifact.get("bytes"), "artifacts.bytes", minimum=1)
    digest = artifact.get("sha256")
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        raise RunPodError("authenticated result checkpoint sha256 is invalid")
    if artifact.get("media_type") != "application/x-pytorch-checkpoint":
        raise RunPodError("authenticated result checkpoint media_type is invalid")
    if artifact.get("transport") != "container-local-only":
        raise RunPodError("authenticated result checkpoint transport must remain container-local-only")


def _validate_training_result(payload: Mapping[str, Any]) -> None:
    if set(payload) != _TRAINING_RESULT_KEYS:
        raise RunPodError("authenticated training result fields do not match Orbitune result schema v1")

    _require_trimmed_string(payload.get("purpose"), "purpose")
    _require_trimmed_string(payload.get("architecture"), "architecture")
    _require_trimmed_string(payload.get("tokenizer"), "tokenizer")
    _require_trimmed_string(payload.get("torch_version"), "torch_version")

    _require_actual_int(payload.get("parameters"), "parameters", minimum=1)
    steps = _require_actual_int(payload.get("steps"), "steps", minimum=1)
    batch_size = _require_actual_int(payload.get("batch_size"), "batch_size", minimum=1)
    seq_len = _require_actual_int(payload.get("seq_len"), "seq_len", minimum=2)
    tokens_processed = _require_actual_int(payload.get("tokens_processed"), "tokens_processed", minimum=1)
    if tokens_processed != steps * batch_size * seq_len:
        raise RunPodError("authenticated result tokens_processed does not match steps * batch_size * seq_len")
    _require_actual_int(payload.get("peak_vram_bytes"), "peak_vram_bytes", minimum=0)

    if not isinstance(payload.get("cuda_available"), bool):
        raise RunPodError("authenticated result cuda_available must be a boolean")
    device_type = payload.get("device_type")
    if not isinstance(device_type, str) or device_type not in {"cpu", "cuda"}:
        raise RunPodError("authenticated result device_type must be cpu or cuda")
    gpu_name = payload.get("gpu_name")
    if gpu_name is not None:
        _require_trimmed_string(gpu_name, "gpu_name")
    cuda_version = payload.get("cuda_version")
    if cuda_version is not None:
        _require_trimmed_string(cuda_version, "cuda_version")
    if device_type == "cuda" and payload.get("cuda_available") is not True:
        raise RunPodError("authenticated CUDA result requires cuda_available true")
    if device_type == "cuda" and gpu_name is None:
        raise RunPodError("authenticated CUDA result requires gpu_name")

    _require_finite_number(payload.get("elapsed_seconds"), "elapsed_seconds", positive=True)
    throughput = _require_finite_number(payload.get("tokens_per_second"), "tokens_per_second")
    if throughput < 0:
        raise RunPodError("authenticated result tokens_per_second must be non-negative")
    _require_finite_number(payload.get("first_training_loss"), "first_training_loss")
    _require_finite_number(payload.get("final_training_loss"), "final_training_loss")
    _validate_validation_history(payload.get("validation_history"), steps=steps)
    _validate_artifacts(payload.get("artifacts"))


def _validate_wrapper_failure_result(payload: Mapping[str, Any]) -> None:
    if set(payload) != _WRAPPER_FAILURE_KEYS:
        raise RunPodError("authenticated wrapper failure fields do not match Orbitune result schema v1")
    if payload.get("status") != "fail":
        raise RunPodError("authenticated wrapper failure must have fail status")
    if payload.get("failure_kind") != "runner-exited-without-result":
        raise RunPodError("authenticated wrapper failure_kind is invalid")
    runner_exit_code = payload.get("runner_exit_code")
    if isinstance(runner_exit_code, bool) or not isinstance(runner_exit_code, int) or not -255 <= runner_exit_code <= 255:
        raise RunPodError("authenticated wrapper runner_exit_code must be an integer between -255 and 255")


def validate_runpod_result_schema(payload: Mapping[str, Any]) -> None:
    keys = set(payload)
    if keys == _TRAINING_RESULT_KEYS:
        _validate_training_result(payload)
        return
    if keys == _WRAPPER_FAILURE_KEYS:
        _validate_wrapper_failure_result(payload)
        return
    raise RunPodError("authenticated result fields do not match a supported Orbitune result schema v1 variant")


def freeze_runpod_result_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: freeze_runpod_result_payload(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(freeze_runpod_result_payload(item) for item in value)
    return value
