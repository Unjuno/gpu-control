"""Configuration contracts for the shared trusted Ed25519 key-ring parser."""

import json
import re

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key

from gpu_gateway.config import Settings


_KEYRINGS = (
    ("provider_evidence_public_keys_json", "provider_evidence_trusted_keys",
     "provider evidence", "worker-2026-01"),
    ("candidate_receipt_public_keys_json", "candidate_receipt_trusted_keys",
     "candidate receipt", "provider:runpod:receipt-v1"),
    ("paid_authorization_public_keys_json", "paid_authorization_trusted_keys",
     "paid authorization", "paid:org-authority:worker-2026-01"),
    ("credit_authorization_public_keys_json", "credit_authorization_trusted_keys",
     "credit authorization", "credit:org-authority:worker-2026-01"),
)


def _public_pem(private_key=None):
    key = private_key or Ed25519PrivateKey.generate()
    return key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


@pytest.mark.parametrize("field,property_name,domain,key_id", _KEYRINGS)
def test_trusted_ed25519_keyring_accepts_domain_valid_key_ids(field, property_name, domain, key_id):
    pem = _public_pem()
    settings = Settings(**{field: json.dumps({key_id: pem})})

    assert getattr(settings, property_name) == {key_id: pem.encode("ascii")}


@pytest.mark.parametrize("field,property_name,domain,key_id", _KEYRINGS)
def test_trusted_ed25519_keyring_preserves_domain_error_messages(
        field, property_name, domain, key_id):
    settings = Settings(**{field: "{"})
    with pytest.raises(ValueError, match=re.escape(
            f"{domain} public-key configuration is invalid JSON")):
        getattr(settings, property_name)

    settings = Settings(**{field: json.dumps({"invalid key id": _public_pem()})})
    with pytest.raises(ValueError, match=re.escape(f"{domain} public-key entry is invalid")):
        getattr(settings, property_name)

    settings = Settings(**{field: json.dumps({key_id: "not a PEM"})})
    with pytest.raises(ValueError, match=re.escape(f"{domain} public key is invalid PEM")):
        getattr(settings, property_name)

    rsa_key = generate_private_key(public_exponent=65537, key_size=2048)
    settings = Settings(**{field: json.dumps({key_id: _public_pem(rsa_key)})})
    with pytest.raises(ValueError, match=re.escape(f"{domain} public key must be Ed25519")):
        getattr(settings, property_name)


def test_trusted_ed25519_keyring_rejects_more_than_sixteen_entries_before_parsing():
    settings = Settings(provider_evidence_public_keys_json=json.dumps({
        f"key-{index}": "unused" for index in range(17)
    }))

    with pytest.raises(ValueError, match="provider evidence public-key configuration must be an object of at most 16 keys"):
        settings.provider_evidence_trusted_keys


def test_trusted_ed25519_keyring_accepts_sixteen_entries():
    pem = _public_pem()
    entries = {f"worker-{index}": pem for index in range(16)}
    settings = Settings(provider_evidence_public_keys_json=json.dumps(entries))

    assert settings.provider_evidence_trusted_keys == {
        key_id: pem.encode("ascii") for key_id in entries
    }


@pytest.mark.parametrize("field,property_name,domain,key_id", _KEYRINGS)
def test_trusted_ed25519_keyring_rejects_non_ascii_pem(field, property_name, domain, key_id):
    settings = Settings(**{field: json.dumps({key_id: "é"})})

    with pytest.raises(ValueError, match=re.escape(f"{domain} public key is invalid PEM")):
        getattr(settings, property_name)


@pytest.mark.parametrize("field,property_name,domain,key_id", _KEYRINGS)
def test_trusted_ed25519_keyring_rejects_pem_above_size_limit(field, property_name, domain, key_id):
    settings = Settings(**{field: json.dumps({key_id: "x" * 8193})})

    with pytest.raises(ValueError, match=re.escape(f"{domain} public-key entry is invalid")):
        getattr(settings, property_name)
