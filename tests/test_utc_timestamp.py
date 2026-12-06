from datetime import datetime, timezone

import pytest

from gpu_control.utc_timestamp import (
    UtcTimestampError,
    format_utc_timestamp,
    parse_iso_datetime,
    parse_utc_timestamp,
    require_utc_datetime,
)


def test_parse_and_format_normalize_utc_timestamp() -> None:
    parsed = parse_utc_timestamp("2026-11-29T04:05:06+00:00")

    assert parsed == datetime(2026, 11, 29, 4, 5, 6, tzinfo=timezone.utc)
    assert format_utc_timestamp(parsed) == "2026-11-29T04:05:06Z"


def test_whitespace_acceptance_is_an_explicit_boundary_choice() -> None:
    with pytest.raises(UtcTimestampError) as strict_error:
        parse_utc_timestamp(" 2026-11-29T04:05:06Z ")
    assert strict_error.value.reason == "surrounding_whitespace"

    assert parse_utc_timestamp(
        " 2026-11-29T04:05:06Z ", strip_whitespace=True
    ) == datetime(2026, 11, 29, 4, 5, 6, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("", "required"),
        ("not-a-timestamp", "invalid_iso8601"),
        ("2026-11-29T04:05:06", "not_aware"),
        ("2026-11-29T04:05:06+01:00", "not_utc"),
    ],
)
def test_parse_reports_stable_failure_reasons(value: str, reason: str) -> None:
    with pytest.raises(UtcTimestampError) as error:
        parse_utc_timestamp(value)

    assert error.value.reason == reason


def test_require_utc_datetime_normalizes_zero_offset_timezone() -> None:
    parsed = require_utc_datetime(datetime.fromisoformat("2026-11-29T04:05:06+00:00"))

    assert parsed.tzinfo is timezone.utc


def test_generic_iso_parser_preserves_offsets_for_epoch_conversion_contracts() -> None:
    parsed = parse_iso_datetime("2026-11-29T13:05:06+09:00")

    assert parsed.isoformat() == "2026-11-29T13:05:06+09:00"
