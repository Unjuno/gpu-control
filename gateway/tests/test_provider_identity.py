"""Gateway-owned provider identity grammar and source ownership."""

from pathlib import Path

from gpu_gateway.provider_identity import is_gateway_provider_id


def test_gateway_provider_identifier_has_one_exact_lexical_owner():
    assert all(is_gateway_provider_id(value) for value in (
        "a", "runpod", "huggingface_space", "provider-2", "x" * 32,
    ))
    assert all(not is_gateway_provider_id(value) for value in (
        "", "1provider", "Provider", "with.dot", "provider id", "x" * 33,
    ))

    gateway_package = Path(__file__).parents[1] / "gpu_gateway"
    consumers = {
        "provider_evidence.py": "is_gateway_provider_id",
        "provider_account_scope.py": "is_gateway_provider_id",
        "provider_observation_store.py": "is_gateway_provider_id",
        "provider_account_lease_store.py": "is_gateway_provider_id",
        "store.py": "is_gateway_provider_id",
        "candidate_receipts.py": "GATEWAY_PROVIDER_ID_PATTERN",
        "contracts.py": "GATEWAY_PROVIDER_ID_FIELD_PATTERN",
        "workload_config.py": "GATEWAY_PROVIDER_ID_FIELD_PATTERN",
        "config.py": "GATEWAY_PROVIDER_ID_PATTERN",
    }
    duplicate = r"[a-z][a-z0-9_-]{0,31}"
    for filename, owner in consumers.items():
        source = (gateway_package / filename).read_text(encoding="utf-8")
        assert owner in source
        assert duplicate not in source
