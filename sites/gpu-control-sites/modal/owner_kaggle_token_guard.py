"""Verify the exact personal Kaggle write token inside a sender process."""
import re
import time

DATASET_WRITE_SCOPES = frozenset({'dataset_versions.create:*'})
KERNEL_WRITE_SCOPES = frozenset({'kernels.get:*', 'kernels.update:*', 'kernels.execute:*'})


def active_personal_token(response, *, now=None):
    """Validate a fresh Kaggle introspection response's active/expiry claims.

    Kaggle personal tokens can be active without an ``exp`` claim. Its pinned
    SDK exposes a missing claim as ``exp == 0``; inspect its underlying optional
    field to distinguish that case from an explicitly expired timestamp.
    This checks no ownership or scopes; callers must check both separately.
    """
    from kagglesdk.security.types.oauth_service import IntrospectTokenResponse
    if (getattr(response, 'active', None) is not True or
            now is not None and (type(now) is not int or now < 0)):
        return False
    if isinstance(response, IntrospectTokenResponse):
        expiration = getattr(response, '_exp', False)
        if expiration is None:
            return True
    else:
        expiration = getattr(response, 'exp', False)
    reference = int(time.time()) if now is None else now
    return type(reference) is int and type(expiration) is int and expiration > reference


def require_owner_kaggle_write_token(client, owner, token, *, required_scopes, now=None):
    """Require fresh active status, the exact personal owner and exact scopes."""
    from kagglesdk.security.types.oauth_service import IntrospectTokenRequest
    if (required_scopes not in (DATASET_WRITE_SCOPES, KERNEL_WRITE_SCOPES) or
            not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}', owner) is None or
            not isinstance(token, str) or not 1 <= len(token) <= 8192 or token != token.strip() or
            any(character.isspace() for character in token)):
        raise ValueError('kaggle_write_identity_unverified')
    request = IntrospectTokenRequest()
    request.token = token
    try:
        response = client.security.oauth_client.introspect_token(request)
        scopes = response.scope.split() if isinstance(response.scope, str) and len(response.scope) <= 8192 else []
        if (not active_personal_token(response, now=now) or response.username != owner or
                len(scopes) != len(required_scopes) or set(scopes) != required_scopes):
            raise ValueError('kaggle_write_identity_unverified')
    except Exception:
        raise ValueError('kaggle_write_identity_unverified') from None
