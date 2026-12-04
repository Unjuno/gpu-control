import base64
import hashlib
import hmac
import json

import pytest

from canonical_json import canonical_json_bytes
from provider_adapter_auth import MAX_BODY_BYTES, authenticate_delegation


KEY = b"k" * 32
ENV = {"PROVIDER_ADAPTER_KEY_ID": "adapter-v1",
       "PROVIDER_ADAPTER_HMAC_KEY_B64": base64.b64encode(KEY).decode("ascii")}
NOW = 1_800_000_000


class ReplayStore(dict):
    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = value
        return True


def signed_envelope(**overrides):
    payload = {
        "version": 1, "key_id": "adapter-v1", "owner": "owner@example.test",
        "tool": "experiment_status", "arguments": {"run_id": "a" * 32},
        "nonce": "b" * 32, "issued_at": NOW - 1, "expires_at": NOW + 60,
    }
    payload.update(overrides)
    raw = canonical_json_bytes(payload)
    signature = hmac.new(KEY, raw, hashlib.sha256).hexdigest()
    return raw, signature


def test_authenticates_canonical_owner_bound_envelope_and_claims_nonce_once():
    raw, signature = signed_envelope()
    store = ReplayStore()

    assert authenticate_delegation(
        raw, signature, "experiment_status", store, environ=ENV, now=NOW,
    ) == ("owner@example.test", "experiment_status", {"run_id": "a" * 32})
    assert store == {"b" * 32: NOW + 60}
    with pytest.raises(FileExistsError, match="delegation_replayed"):
        authenticate_delegation(raw, signature, "experiment_status", store, environ=ENV, now=NOW)


@pytest.mark.parametrize("environ", [
    {},
    {"PROVIDER_ADAPTER_KEY_ID": "bad key", "PROVIDER_ADAPTER_HMAC_KEY_B64": base64.b64encode(KEY).decode()},
    {"PROVIDER_ADAPTER_KEY_ID": "adapter-v1", "PROVIDER_ADAPTER_HMAC_KEY_B64": "not-base64"},
    {"PROVIDER_ADAPTER_KEY_ID": "adapter-v1", "PROVIDER_ADAPTER_HMAC_KEY_B64": base64.b64encode(b"short").decode()},
])
def test_missing_or_malformed_auth_configuration_fails_closed(environ):
    raw, signature = signed_envelope()
    with pytest.raises(RuntimeError, match="adapter auth is not configured"):
        authenticate_delegation(raw, signature, "experiment_status", ReplayStore(), environ=environ, now=NOW)


def test_signature_mismatch_is_not_authenticated():
    raw, _ = signed_envelope()
    with pytest.raises(PermissionError, match="invalid_delegation"):
        authenticate_delegation(raw, "0" * 64, "experiment_status", ReplayStore(), environ=ENV, now=NOW)


def test_boolean_version_does_not_alias_integer_protocol_version():
    raw, signature = signed_envelope(version=True)
    with pytest.raises(PermissionError, match="invalid_delegation"):
        authenticate_delegation(raw, signature, "experiment_status", ReplayStore(), environ=ENV, now=NOW)


@pytest.mark.parametrize("overrides", [
    {"owner": "invalid owner"},
    {"tool": "unknown_tool"},
    {"expires_at": NOW - 1},
    {"issued_at": NOW + 61},
    {"expires_at": NOW + 121},
    {"arguments": []},
])
def test_signed_but_invalid_envelope_fields_are_rejected(overrides):
    raw, signature = signed_envelope(**overrides)
    with pytest.raises(ValueError, match="invalid_delegation"):
        authenticate_delegation(raw, signature, "experiment_status", ReplayStore(), environ=ENV, now=NOW)


def test_noncanonical_and_oversized_payloads_are_rejected_before_nonce_claim():
    payload = json.loads(signed_envelope()[0])
    raw = json.dumps(payload).encode("utf-8")
    signature = hmac.new(KEY, raw, hashlib.sha256).hexdigest()
    store = ReplayStore()
    with pytest.raises(ValueError, match="invalid_delegation"):
        authenticate_delegation(raw, signature, "experiment_status", store, environ=ENV, now=NOW)
    with pytest.raises(ValueError, match="invalid_delegation"):
        authenticate_delegation(b"x" * (MAX_BODY_BYTES + 1), "0" * 64,
                                "experiment_status", store, environ=ENV, now=NOW)
    assert not store
