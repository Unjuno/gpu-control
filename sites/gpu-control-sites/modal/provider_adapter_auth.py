"""Authenticate one canonical, owner-bound Sites delegation envelope."""
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import time

from canonical_json import canonical_json_bytes


MAX_BODY_BYTES = 64 * 1024
MAX_CLOCK_SKEW_SECONDS = 60
MAX_LIFETIME_SECONDS = 120
TOOLS = re.compile(
    r"^(?:experiment_(?:capabilities|prepare|submit|status|result|artifact|cancel|list)|"
    r"runpod_queue_request|training_(?:submit|status|cancel|checkpoint|artifact))$"
)
OWNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}$")
NONCE = re.compile(r"^[0-9a-f]{32}$")


def authenticate_delegation(raw, signature, expected_tool, replay_store, *, environ=None, now=None):
    """Verify the signed envelope and atomically claim its nonce once.

    ``replay_store`` must implement ``put(nonce, expires, skip_if_exists=True)``.
    The function returns only the authenticated owner, tool and argument object.
    """
    if (not isinstance(raw, bytes) or not raw or len(raw) > MAX_BODY_BYTES or
            not isinstance(signature, str) or re.fullmatch(r"[0-9a-f]{64}", signature) is None):
        raise ValueError("invalid_delegation")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_delegation") from exc
    required = {
        "version", "key_id", "owner", "tool", "arguments", "nonce", "issued_at", "expires_at",
    }
    if (not isinstance(payload, dict) or canonical_json_bytes(payload) != raw or
            set(payload) != required):
        raise ValueError("invalid_delegation")

    environ = os.environ if environ is None else environ
    key_id = environ.get("PROVIDER_ADAPTER_KEY_ID", "")
    encoded = environ.get("PROVIDER_ADAPTER_HMAC_KEY_B64", "")
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", key_id) is None:
        raise RuntimeError("adapter auth is not configured")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise RuntimeError("adapter auth is not configured") from exc
    if not 32 <= len(key) <= 4096:
        raise RuntimeError("adapter auth is not configured")

    if (payload["version"] != 1 or payload["key_id"] != key_id or
            type(payload["version"]) is not int or not hmac.compare_digest(
                hmac.new(key, raw, hashlib.sha256).hexdigest(), signature)):
        raise PermissionError("invalid_delegation")

    owner, tool, arguments = payload["owner"], payload["tool"], payload["arguments"]
    nonce, issued, expires = payload["nonce"], payload["issued_at"], payload["expires_at"]
    now = int(time.time()) if now is None else now
    if (not isinstance(owner, str) or OWNER.fullmatch(owner) is None or
            not isinstance(tool, str) or TOOLS.fullmatch(tool) is None or tool != expected_tool or
            not isinstance(arguments, dict) or not isinstance(nonce, str) or NONCE.fullmatch(nonce) is None or
            type(issued) is not int or type(expires) is not int or issued > now + MAX_CLOCK_SKEW_SECONDS or
            expires < now or expires <= issued or expires - issued > MAX_LIFETIME_SECONDS or
            issued < now - MAX_LIFETIME_SECONDS - MAX_CLOCK_SKEW_SECONDS):
        raise ValueError("invalid_delegation")
    if not replay_store.put(nonce, expires, skip_if_exists=True):
        raise FileExistsError("delegation_replayed")
    return owner, tool, arguments
