from datetime import datetime, timezone

import pytest

from gpu_control.providers.runpod_current_pricing import (
    _parse_utc as parse_current_pricing_utc,
)
from gpu_control.providers.runpod_pricing import _parse_utc as parse_catalog_pricing_utc
from gpu_control.providers.runpod_reconciliation import (
    _parse_utc as parse_reconciliation_utc,
)
from gpu_control.providers.runpod_time import format_utc, parse_utc, require_utc
from gpu_control.providers.runpod_v2 import RunPodV2Error


def test_runpod_time_round_trips_utc_and_normalizes_z() -> None:
    parsed = parse_utc(
        "2026-11-29T01:02:03+00:00",
        "observed_at_utc",
        empty_message="{field} is required",
        whitespace_message="{field} must be trimmed",
        invalid_message="{field} must be ISO 8601",
    )

    assert parsed == datetime(2026, 11, 29, 1, 2, 3, tzinfo=timezone.utc)
    assert format_utc(parsed, "observed_at_utc") == "2026-11-29T01:02:03Z"


def test_runpod_time_rejects_non_utc_and_untrimmed_values() -> None:
    with pytest.raises(RunPodV2Error, match="observed_at_utc must be UTC"):
        require_utc(
            datetime.fromisoformat("2026-11-29T01:02:03+01:00"),
            "observed_at_utc",
        )

    with pytest.raises(RunPodV2Error, match="observed_at_utc must be trimmed"):
        parse_utc(
            " 2026-11-29T01:02:03Z",
            "observed_at_utc",
            empty_message="{field} is required",
            whitespace_message="{field} must be trimmed",
            invalid_message="{field} must be ISO 8601",
        )


def test_runpod_timestamp_callers_keep_their_existing_error_contracts() -> None:
    with pytest.raises(
        RunPodV2Error,
        match="verified_at_utc must be a non-empty trimmed UTC timestamp",
    ):
        parse_current_pricing_utc(" 2026-11-29T01:02:03Z", "verified_at_utc")

    with pytest.raises(RunPodV2Error, match="valid_until_utc must be an ISO 8601 timestamp"):
        parse_catalog_pricing_utc("not-a-timestamp", "valid_until_utc")

    with pytest.raises(RunPodV2Error, match="checked_at_utc must be a non-empty trimmed timestamp"):
        parse_reconciliation_utc("2026-11-29T01:02:03Z ", "checked_at_utc")
