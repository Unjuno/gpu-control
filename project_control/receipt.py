"""Rebuild a public Project Checks receipt from untrusted runner output."""
from __future__ import annotations

import math
import re

from gpu_control.hex import LOWERCASE_HEX_40_PATTERN, LOWERCASE_SHA256_PATTERN
from .errors import require


_HEX40 = re.compile(LOWERCASE_HEX_40_PATTERN)
_SHA256 = re.compile(LOWERCASE_SHA256_PATTERN)


def public_receipt(report, base, policy):
    """Validate an untrusted artifact and return only the public receipt schema.

    The execute job handles untrusted project code. Its artifact is therefore
    treated as untrusted input by the separate reporter even when the artifact
    came from the expected workflow.
    """
    require(isinstance(report, dict), "invalid_report")
    require(all(report.get(k) == v for k, v in base.items()), "receipt_binding_failed")
    state = report.get("state")
    require(state in {"passed", "failed"}, "invalid_report_state")
    base_keys = set(base)
    if state == "failed":
        require(set(report) == base_keys | {"state", "code"}, "unexpected_report_fields")
        code = report.get("code")
        require(isinstance(code, str) and re.fullmatch(r"[a-z_]{1,64}", code), "invalid_failure_code")
        return dict(base, state="failed", code=code)

    require(set(report) == base_keys | {"state", "source_blobs", "metrics"}, "unexpected_report_fields")
    entry = policy["workloads"].get(base["workload"])
    require(isinstance(entry, dict), "unregistered_workload")
    blobs = report.get("source_blobs")
    require(isinstance(blobs, dict) and set(blobs) == set(entry["files"]), "invalid_source_evidence")
    clean_blobs = {}
    for path, digest in blobs.items():
        require(path in entry["files"] and isinstance(digest, str) and _HEX40.fullmatch(digest),
                "invalid_source_evidence")
        clean_blobs[path] = digest

    metrics = report.get("metrics")
    require(isinstance(metrics, dict) and set(metrics) == {"values", "image_id", "elapsed_seconds"},
            "invalid_metrics")
    image_id = metrics.get("image_id")
    require(isinstance(image_id, str) and _SHA256.fullmatch(image_id), "invalid_image_evidence")
    elapsed = metrics.get("elapsed_seconds")
    require(type(elapsed) in (int, float) and math.isfinite(elapsed) and 0 <= elapsed <= 300,
            "invalid_elapsed_time")
    values = metrics.get("values")
    require(isinstance(values, dict) and len(values) <= 32, "invalid_metrics")
    clean_values = {}
    for key, value in values.items():
        require(isinstance(key, str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]{0,31}", key),
                "invalid_metric_name")
        require(type(value) in (int, float) and math.isfinite(value) and abs(value) < 1e100,
                "invalid_metric_value")
        clean_values[key] = value
    return dict(base, state="passed", source_blobs=clean_blobs,
                metrics={"values": clean_values, "image_id": image_id, "elapsed_seconds": elapsed})
