"""Signed authorization envelopes use one bounded text predicate."""
from pathlib import Path

from gpu_gateway.authorization_text import is_authorization_text


def test_authorization_text_bounds_controls_and_outer_whitespace():
    assert all(is_authorization_text(value) for value in (
        "a", "reference:123", "日本語の説明", "x" * 256,
    ))
    assert all(not is_authorization_text(value) for value in (
        None, 1, "", " leading", "trailing ", "\ttab", "line\nbreak",
        "nul\x00", "x" * 257,
    ))

    package = Path(__file__).parents[1] / "gpu_gateway"
    for filename in ("paid_authorization_bridge.py", "credit_authorization_bridge.py"):
        source = (package / filename).read_text(encoding="utf-8")
        assert "is_authorization_text" in source
        assert r"\x00-\x1f\x7f" not in source
