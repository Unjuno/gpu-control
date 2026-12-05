from __future__ import annotations

import pytest

from gpu_gateway._provider_runtime.kaggle_quota import remaining_gpu_seconds as _remaining_gpu_seconds


def test_current_cli_quota_json_is_parsed_conservatively():
    payload = [
        {"resource": "GPU", "used": "3.00h", "remaining": "1.25h",
         "total": "4.25h", "refreshAt": "2026-11-20T00:00:00+00:00"},
        {"resource": "TPU", "used": "0.00h", "remaining": "20.00h",
         "total": "20.00h", "refreshAt": "2026-11-20T00:00:00+00:00"},
    ]
    # 1.25h minus the CLI's half-unit (0.005h) rounding uncertainty.
    assert _remaining_gpu_seconds(payload) == 4482


@pytest.mark.parametrize("payload", [
    [], [{"resource": "GPU", "remaining": "unknown"}],
    [{"resource": "GPU", "remaining": "1.00h"},
     {"resource": "gpu", "remaining": "1.00h"}],
])
def test_current_cli_quota_json_fails_closed_when_ambiguous(payload):
    assert _remaining_gpu_seconds(payload) is None
