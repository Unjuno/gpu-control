"""Canonical USD amount syntax has one shared Gateway owner."""
from decimal import Decimal
from pathlib import Path

from gpu_gateway.canonical_usd_amount import parse_canonical_usd_amount


def test_canonical_usd_amount_parser_preserves_exact_decimal_grammar():
    valid = {
        "0": Decimal("0"), "0.0": Decimal("0.0"), "0.01": Decimal("0.01"),
        "1": Decimal("1"), "10.25": Decimal("10.25"), "1000000.99": Decimal("1000000.99"),
    }
    invalid = (None, 1, "", "00", "01.00", ".5", "1.", "1.000", "-1", "+1", "1e2", " 1", "1\n")

    assert {text: parse_canonical_usd_amount(text) for text in valid} == valid
    assert all(parse_canonical_usd_amount(text) is None for text in invalid)

    package = Path(__file__).parents[1] / "gpu_gateway"
    duplicate = r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?"
    for filename in ("paid_authorization_bridge.py", "credit_authorization_bridge.py"):
        source = (package / filename).read_text(encoding="utf-8")
        assert "parse_canonical_usd_amount" in source
        assert duplicate not in source
