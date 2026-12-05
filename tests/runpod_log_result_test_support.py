from __future__ import annotations

import base64

from gpu_control.completion import CompletionChallenge, execution_name_for
from runpod_training_result_test_support import (
    RUNPOD_TRAINING_TEST_SOURCE_SHA,
)


RUNPOD_LOG_TEST_SECRET = bytes(range(32))
RUNPOD_LOG_TEST_PLAN = "sha256:" + "1" * 64
RUNPOD_LOG_TEST_IMAGE = "sha256:" + "2" * 64
RUNPOD_LOG_TEST_NONCE = "a" * 64


def runpod_log_challenge() -> CompletionChallenge:
    return CompletionChallenge(
        key_id="paid-runpod-v2",
        nonce=RUNPOD_LOG_TEST_NONCE,
        plan_fingerprint=RUNPOD_LOG_TEST_PLAN,
        execution_name=execution_name_for(
            RUNPOD_LOG_TEST_PLAN, RUNPOD_LOG_TEST_NONCE
        ),
        source_sha=RUNPOD_TRAINING_TEST_SOURCE_SHA,
        image_digest=RUNPOD_LOG_TEST_IMAGE,
    )


def encode_runpod_log_marker(prefix: str, raw: bytes) -> str:
    return prefix + base64.urlsafe_b64encode(raw).decode("ascii")
