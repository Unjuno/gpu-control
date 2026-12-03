"""One owner for Gateway authorization IDs and issuer identifiers."""
from pathlib import Path

from gpu_gateway.authorization_id import is_authorization_id
from gpu_gateway.authorization_issuer import (
    AUTHORIZATION_ISSUER_PATTERN,
    is_authorization_issuer,
)
from gpu_gateway.credit_authorization_bridge import _KEY_ID as CREDIT_KEY_ID
from gpu_gateway.paid_authorization_bridge import _KEY_ID as PAID_KEY_ID


def test_authorization_id_grammar_preserves_bounded_provider_ids():
    assert all(is_authorization_id(value) for value in (
        "a", "auth-1", "tenant:run:17", "x" * 128,
    ))
    assert all(not is_authorization_id(value) for value in (
        "", "-starts-with-punctuation", "contains space", "x" * 129, "a\n",
    ))


def test_authorization_issuer_grammar_is_shared_by_verifiers_and_storage():
    assert all(is_authorization_issuer(value) for value in (
        "a", "issuer-1", "Team_42", "example.org", "x" * 64,
    ))
    assert all(not is_authorization_issuer(value) for value in (
        "", "-starts-with-punctuation", "issuer id", "x" * 65, "a\n", "issuer:1",
    ))

    package = Path(__file__).parents[1] / "gpu_gateway"
    for filename in (
        "paid_authorization_bridge.py",
        "credit_authorization_bridge.py",
        "paid_authorization_store.py",
        "config.py",
    ):
        source = (package / filename).read_text(encoding="utf-8")
        assert "is_authorization_issuer" in source
        if filename != "config.py":
            assert r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}" not in source

    for filename in ("paid_authorization_bridge.py", "credit_authorization_bridge.py", "config.py"):
        source = (package / filename).read_text(encoding="utf-8")
        assert "AUTHORIZATION_ISSUER_PATTERN" in source
    assert AUTHORIZATION_ISSUER_PATTERN == r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"


def test_paid_and_credit_key_ids_share_the_authority_grammar():
    assert PAID_KEY_ID.fullmatch("paid:issuer-1:key_v2").groups() == ("issuer-1", "key_v2")
    assert CREDIT_KEY_ID.fullmatch("credit:issuer-1:key_v2").groups() == ("issuer-1", "key_v2")
    for key_id in (
        "paid::key", "paid:issuer:sub:extra", "paid:issuer id:key",
        "credit::key", "credit:issuer:sub:extra", "credit:issuer id:key",
    ):
        pattern = PAID_KEY_ID if key_id.startswith("paid:") else CREDIT_KEY_ID
        assert pattern.fullmatch(key_id) is None


def test_lease_and_paid_storage_consumers_use_the_authorization_id_owner():
    package = Path(__file__).parents[1] / "gpu_gateway"
    for filename in (
        "provider_account_lease_store.py",
        "runpod_account_lease_coordinator.py",
        "paid_authorization_store.py",
    ):
        source = (package / filename).read_text(encoding="utf-8")
        assert "is_authorization_id" in source
        assert r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}" not in source
    assert "is_authorization_id" not in (package / "store.py").read_text(encoding="utf-8")
