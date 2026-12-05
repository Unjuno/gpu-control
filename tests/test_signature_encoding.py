from __future__ import annotations

import base64

import pytest

from gpu_control.signature_encoding import (
    SignatureEncodingError,
    decode_ed25519_signature,
    encode_ed25519_signature,
)


def test_ed25519_signature_uses_canonical_unpadded_urlsafe_base64() -> None:
    signature = bytes(range(64))
    encoded = encode_ed25519_signature(signature)

    assert len(encoded) == 86
    assert "=" not in encoded
    assert decode_ed25519_signature(encoded) == signature


@pytest.mark.parametrize("value", [None, "", "A" * 85, "A" * 87, "A" * 84 + "==", "+" * 86])
def test_ed25519_signature_rejects_invalid_alphabet_or_length(value: object) -> None:
    with pytest.raises(SignatureEncodingError):
        decode_ed25519_signature(value)


def test_ed25519_signature_rejects_noncanonical_unused_base64_bits() -> None:
    encoded = encode_ed25519_signature(bytes(range(64)))
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    final_index = alphabet.index(encoded[-1])
    alternate_final = alphabet[final_index ^ 1]
    noncanonical = encoded[:-1] + alternate_final

    assert base64.urlsafe_b64decode(noncanonical + "==") == bytes(range(64))
    with pytest.raises(SignatureEncodingError, match="encoding"):
        decode_ed25519_signature(noncanonical)


def test_ed25519_signature_encoder_rejects_wrong_byte_length() -> None:
    with pytest.raises(SignatureEncodingError, match="length"):
        encode_ed25519_signature(b"short")
