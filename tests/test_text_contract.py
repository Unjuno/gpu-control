from __future__ import annotations

import pytest

from gpu_control.text_contract import require_control_text, require_nonempty_canonical_text


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (None, "field is required"),
        ("", "field is required"),
        (" value ", "surrounding whitespace"),
        ("value-too-long", "maximum length 5"),
        ("x\x00", "control characters"),
        ("x\x7f", "control characters"),
    ],
)
def test_bounded_text_rejects_noncanonical_or_unsafe_values(value: object, message: str) -> None:
    with pytest.raises(RuntimeError, match=message):
        require_control_text(value, "field", max_length=5, error_type=RuntimeError)


def test_bounded_text_returns_the_original_valid_value() -> None:
    assert require_control_text("value", "field", max_length=5, error_type=RuntimeError) == "value"


def test_text_can_be_validated_without_inventing_a_length_limit() -> None:
    value = "x" * 10_000
    assert require_control_text(value, "field", error_type=RuntimeError) == value


def test_nonempty_canonical_text_preserves_shared_legacy_error_contract() -> None:
    assert require_nonempty_canonical_text("value", "field", error_type=ValueError) == "value"
    with pytest.raises(ValueError, match="^field must be nonempty canonical text$"):
        require_nonempty_canonical_text(" value ", "field", error_type=ValueError)
