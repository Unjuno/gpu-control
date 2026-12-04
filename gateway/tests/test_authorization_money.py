import ast
from decimal import Decimal
from pathlib import Path

import pytest

from gpu_gateway.canonical_usd_amount import parse_canonical_usd_amount
from gpu_gateway.credit_authorization_bridge import CreditAuthorizationError, _money
from gpu_gateway.paid_authorization_bridge import PaidAuthorizationBridgeError, _decimal


@pytest.mark.parametrize(("raw", "expected"), [
    ("0", Decimal("0")),
    ("12", Decimal("12")),
    ("0.01", Decimal("0.01")),
    ("999999999999999999999999.99", Decimal("999999999999999999999999.99")),
])
def test_parse_authorization_money_accepts_canonical_values(raw, expected):
    assert parse_canonical_usd_amount(raw) == expected


@pytest.mark.parametrize("raw", [
    None, 0, True, "", " 1", "1 ", "01", "-1", "+1", "1.001", "1e2", "NaN", "Infinity",
])
def test_parse_authorization_money_rejects_noncanonical_values(raw):
    assert parse_canonical_usd_amount(raw) is None


def test_domain_verifiers_keep_zero_and_error_policies():
    assert _money({"amount": "0"}, "amount") == Decimal("0")
    with pytest.raises(CreditAuthorizationError, match="authorization amount is invalid"):
        _money({"amount": "-1"}, "amount")
    with pytest.raises(PaidAuthorizationBridgeError, match="authorization amount must be positive"):
        _decimal("0", "amount")
    with pytest.raises(PaidAuthorizationBridgeError, match="authorization amount is invalid"):
        _decimal("1e2", "amount")


def test_signed_authorization_bridges_share_the_money_parser():
    repository_root = Path(__file__).resolve().parents[2]
    bridges = (
        repository_root / "gateway/gpu_gateway/paid_authorization_bridge.py",
        repository_root / "gateway/gpu_gateway/credit_authorization_bridge.py",
    )
    for path in bridges:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert any(
            isinstance(node, ast.ImportFrom)
            and node.module == "canonical_usd_amount"
            and any(alias.name == "parse_canonical_usd_amount" for alias in node.names)
            for node in ast.walk(tree)
        ), f"{path.name} must use the canonical authorization money parser"
        assert not any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "Decimal"
            for node in ast.walk(tree)
        ), f"{path.name} must not parse decimal strings independently"

    owner = ast.parse((repository_root / "gateway/gpu_gateway/canonical_usd_amount.py")
                      .read_text(encoding="utf-8"))
    definitions = [
        node for node in ast.walk(owner)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "parse_canonical_usd_amount"
    ]
    assert len(definitions) == 1
