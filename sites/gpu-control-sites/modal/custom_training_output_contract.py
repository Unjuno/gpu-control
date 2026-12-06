"""Canonical output manifest contracts for owner-run training."""
import hashlib
import math
import re
from provider_runtime.lowercase_hex import is_lowercase_hex


MAX_ARTIFACTS = 14
MAX_ARTIFACT_BYTES = 256 * 1024 * 1024
MAX_METRICS_BYTES = 8 * 1024
MAX_METRIC_VALUES = 64


def valid_artifact_path(value):
    if not isinstance(value, str) or not value.startswith("artifacts/") or "*" in value:
        return False
    parts = value.split("/")
    return len(parts) >= 2 and all(
        part not in {"", ".", ".."} and re.fullmatch(r"[A-Za-z0-9_.-]+", part) is not None
        for part in parts
    )


def artifact_id(path):
    if not valid_artifact_path(path):
        raise ValueError("invalid_artifact_path")
    return hashlib.sha256(path.encode("utf-8")).hexdigest()


def valid_artifact_manifest(value):
    return (
        isinstance(value, dict) and set(value) == {"artifact_id", "path", "size_bytes", "sha256"}
        and valid_artifact_path(value.get("path"))
        and isinstance(value.get("artifact_id"), str)
        and value["artifact_id"] == artifact_id(value["path"])
        and type(value.get("size_bytes")) is int
        and 1 <= value["size_bytes"] <= MAX_ARTIFACT_BYTES
        and isinstance(value.get("sha256"), str)
        and is_lowercase_hex(value["sha256"], 64)
    )


def valid_artifact_manifests(value):
    if not isinstance(value, list) or len(value) > MAX_ARTIFACTS:
        return False
    seen = set()
    for item in value:
        if not valid_artifact_manifest(item) or item["artifact_id"] in seen:
            return False
        seen.add(item["artifact_id"])
    return True


def valid_metric_values(value):
    if not isinstance(value, dict) or not 1 <= len(value) <= MAX_METRIC_VALUES:
        return False
    for key, item in value.items():
        if (not isinstance(key, str) or re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", key) is None or
                not (type(item) in {int, float, bool} or
                     isinstance(item, str) and len(item.encode("utf-8")) <= 256) or
                type(item) is float and not math.isfinite(item)):
            return False
    return True


def valid_metrics_manifest(value):
    return (
        isinstance(value, dict) and value.get("filename") == "metrics.json"
        and type(value.get("size_bytes")) is int
        and 1 <= value["size_bytes"] <= MAX_METRICS_BYTES
        and isinstance(value.get("sha256"), str)
        and is_lowercase_hex(value["sha256"], 64)
        and valid_metric_values(value.get("values"))
    )
