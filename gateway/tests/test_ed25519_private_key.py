"""Contracts for the Gateway's single Ed25519 private-key parser."""

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key

from gpu_gateway.ed25519_private_key import load_ed25519_private_key


def _pem(key):
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def test_loads_ed25519_private_key():
    expected = Ed25519PrivateKey.generate()
    loaded = load_ed25519_private_key(
        _pem(expected),
        invalid_pem_message="invalid pem",
        invalid_type_message="invalid type",
    )
    assert isinstance(loaded, Ed25519PrivateKey)
    assert loaded.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    ) == expected.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )


def test_invalid_pem_uses_domain_error_and_retains_cause():
    with pytest.raises(ValueError, match="^invalid pem$") as error:
        load_ed25519_private_key(
            b"not a PEM key",
            invalid_pem_message="invalid pem",
            invalid_type_message="invalid type",
        )
    assert isinstance(error.value.__cause__, ValueError)


def test_non_ed25519_pem_uses_domain_type_error():
    key = generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(ValueError, match="^invalid type$"):
        load_ed25519_private_key(
            _pem(key),
            invalid_pem_message="invalid pem",
            invalid_type_message="invalid type",
        )
