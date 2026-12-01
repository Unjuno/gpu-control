"""Authorization issuer IDs share one grammar across verification and storage."""
from pathlib import Path

from gpu_gateway.authorization_issuer import is_authorization_issuer


def test_authorization_issuer_grammar_is_shared_by_all_current_consumers():
    assert all(is_authorization_issuer(value) for value in (
        "a", "issuer-1", "Team_42", "example.org", "x" * 64,
    ))
    assert all(not is_authorization_issuer(value) for value in (
        "", "-starts-with-punctuation", "issuer id", "x" * 65, "a\n",
    ))

    package = Path(__file__).parents[1] / "gpu_gateway"
    for filename, owner in (
        ("paid_authorization_bridge.py", "is_authorization_issuer"),
        ("credit_authorization_bridge.py", "is_authorization_issuer"),
        ("paid_authorization_store.py", "is_authorization_issuer"),
    ):
        source = (package / filename).read_text(encoding="utf-8")
        assert owner in source
        assert r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}" not in source
