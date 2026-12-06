from __future__ import annotations

import base64
import hashlib
import json
import sys

import pytest

from gpu_control.completion import sign_completion
from gpu_control import json_object
from gpu_control.providers.runpod_log_results import (
    COMPLETION_MARKER,
    RESULT_MARKER,
    authenticate_runpod_log_result,
)
from gpu_control.providers.runpod_v2 import RunPodV2Error
from runpod_training_result_test_support import RUNPOD_TRAINING_TEST_WORKLOAD_ID
from runpod_log_result_test_support import (
    RUNPOD_LOG_TEST_SECRET,
    encode_runpod_log_marker,
    runpod_log_challenge,
)


def completion_marker_for(result_bytes: bytes) -> str:
    evidence = sign_completion(
        runpod_log_challenge(),
        result_sha256="sha256:" + hashlib.sha256(result_bytes).hexdigest(),
        secret_key=RUNPOD_LOG_TEST_SECRET,
    )
    completion_bytes = json.dumps(
        evidence.to_dict(), sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return encode_runpod_log_marker(COMPLETION_MARKER, completion_bytes)


def authenticate(result_line: str, completion_line: str):  # type: ignore[no-untyped-def]
    return authenticate_runpod_log_result(
        (result_line, completion_line),
        challenge=runpod_log_challenge(),
        secret_key=RUNPOD_LOG_TEST_SECRET,
        process_exit_code=0,
        expected_workload_id=RUNPOD_TRAINING_TEST_WORKLOAD_ID,
    )


def test_json_integer_digit_limit_is_normalized_to_runpod_error() -> None:
    raw = b'{"schema_version":' + (b"9" * 5000) + b'}'
    with pytest.raises(RunPodV2Error, match="bounded UTF-8 JSON"):
        authenticate(encode_runpod_log_marker(RESULT_MARKER, raw), completion_marker_for(raw))


@pytest.mark.skipif(sys.version_info[:2] != (3, 11), reason="real decoder recursion reproducer is Python 3.11-specific")
def test_python311_excessive_json_nesting_is_normalized_to_runpod_error() -> None:
    raw = b'{"nested":' + (b"[" * 1100) + b"0" + (b"]" * 1100) + b"}"
    encoded_marker = encode_runpod_log_marker(RESULT_MARKER, raw)
    assert len(encoded_marker.encode("ascii")) < 16 * 1024
    with pytest.raises(RunPodV2Error, match="bounded UTF-8 JSON"):
        authenticate(encoded_marker, completion_marker_for(raw))


def test_json_recursion_error_is_normalized_on_every_supported_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_recursion(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RecursionError("synthetic decoder recursion")

    monkeypatch.setattr(json_object.json, "loads", raise_recursion)
    with pytest.raises(RunPodV2Error, match="bounded UTF-8 JSON"):
        authenticate(RESULT_MARKER + "e30=", COMPLETION_MARKER + "e30=")


def test_unencodable_provider_log_text_is_normalized_to_runpod_error() -> None:
    valid_result = b"{}"
    with pytest.raises(RunPodV2Error, match="valid UTF-8 text"):
        authenticate_runpod_log_result(
            (
                "\ud800",
                encode_runpod_log_marker(RESULT_MARKER, valid_result),
                completion_marker_for(valid_result),
            ),
            challenge=runpod_log_challenge(),
            secret_key=RUNPOD_LOG_TEST_SECRET,
            process_exit_code=0,
            expected_workload_id=RUNPOD_TRAINING_TEST_WORKLOAD_ID,
        )


def test_standard_base64_alphabet_is_not_accepted_as_base64url() -> None:
    # 0xfbff encodes with '+' and '/' in the standard alphabet but '-' and '_'
    # in the URL-safe alphabet. The parser accepts only the producer's URL-safe form.
    raw = b"\xfb\xff"
    standard = base64.b64encode(raw).decode("ascii")
    assert "+" in standard or "/" in standard
    with pytest.raises(RunPodV2Error, match="not valid base64url"):
        authenticate(RESULT_MARKER + standard, completion_marker_for(raw))


def test_noncanonical_base64url_padding_is_rejected() -> None:
    raw = b"{}"
    canonical = base64.urlsafe_b64encode(raw).decode("ascii")
    assert canonical.endswith("=")
    without_padding = canonical.rstrip("=")
    with pytest.raises(RunPodV2Error, match="not valid base64url"):
        authenticate(RESULT_MARKER + without_padding, completion_marker_for(raw))
