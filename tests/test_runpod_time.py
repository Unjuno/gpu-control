import ast
from datetime import datetime, timezone
from pathlib import Path

import pytest

from gpu_control.providers.runpod_clock import utc_now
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


def test_runpod_clock_returns_aware_utc() -> None:
    value = utc_now()

    assert value.tzinfo is timezone.utc
    assert value.utcoffset().total_seconds() == 0


def test_runpod_clock_has_one_default_owner() -> None:
    root = Path(__file__).resolve().parents[1] / "src/gpu_control/providers"
    consumers = (
        "runpod_adapter.py",
        "runpod_v1_adapter.py",
        "runpod_v2_current_adapter.py",
        "runpod_network_volume.py",
        "runpod_live_gate.py",
    )
    for name in consumers:
        path = root / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert not any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_utc_now"
            for node in ast.walk(tree)
        ), path
        assert any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_clock"
            and any(alias.name == "utc_now" for alias in node.names)
            for node in ast.walk(tree)
        ), path


def test_runpod_time_callers_do_not_keep_fixed_argument_forwarders() -> None:
    root = Path(__file__).resolve().parents[1] / "src/gpu_control/providers"
    callers = (
        "runpod_current_pricing.py",
        "runpod_pricing.py",
        "runpod_occupancy.py",
        "runpod_reconciliation.py",
    )
    forbidden_functions = {"_format_utc", "_iso"}
    forbidden_aliases = {"_utc", "_require_utc"}
    for name in callers:
        path = root / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert not any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in forbidden_functions
            for node in ast.walk(tree)
        ), path
        assert not any(
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id in forbidden_aliases
                for target in node.targets
            )
            for node in ast.walk(tree)
        ), path
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module == "runpod_time"
            for alias in node.names
        }
        assert {"format_utc", "parse_utc"} <= imports, path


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
