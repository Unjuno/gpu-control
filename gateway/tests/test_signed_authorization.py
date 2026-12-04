import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from gpu_gateway.signed_authorization import (
    MAX_SIGNED_AUTHORIZATION_BYTES,
    SignedAuthorizationError,
    canonical_authorization_bytes,
    verify_ed25519_authorization_signature,
)


def _public_pem(private_key):
    return private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def test_canonical_authorization_is_bounded_flat_scalar_json():
    assert canonical_authorization_bytes({
        "z": None, "a": True, "n": -1, "text": "ok",
    }) == b'{"a":true,"n":-1,"text":"ok","z":null}'

    for invalid in (
        [], {1: "bad key"}, {"nested": []}, {"number": 1.5},
        {"text": "x" * 257}, {"integer": 1 << 64},
        {"payload": "x" * MAX_SIGNED_AUTHORIZATION_BYTES},
    ):
        with pytest.raises(SignedAuthorizationError):
            canonical_authorization_bytes(invalid)


def test_shared_ed25519_boundary_accepts_valid_signature_and_rejects_bad_inputs():
    private_key = Ed25519PrivateKey.generate()
    message = b'{"run_id":"test"}'
    signature = base64.urlsafe_b64encode(private_key.sign(message)).rstrip(b"=").decode()

    verify_ed25519_authorization_signature(_public_pem(private_key), signature, message)

    with pytest.raises(SignedAuthorizationError, match="public key is invalid"):
        verify_ed25519_authorization_signature(b"not a PEM key", signature, message)
    with pytest.raises(SignedAuthorizationError, match="signature encoding"):
        verify_ed25519_authorization_signature(_public_pem(private_key), "!", message)
    with pytest.raises(SignedAuthorizationError, match="signature verification"):
        verify_ed25519_authorization_signature(
            _public_pem(private_key), signature, message + b"tampered")
