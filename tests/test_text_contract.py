from __future__ import annotations

import pytest

from gpu_control.text_contract import require_bounded_text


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
        require_bounded_text(value, "field", max_length=5, error_type=RuntimeError)


def test_bounded_text_returns_the_original_valid_value() -> None:
    assert require_bounded_text("value", "field", max_length=5, error_type=RuntimeError) == "value"
