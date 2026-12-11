"""Verify the exact personal Kaggle write token inside a sender process."""
import re
import time

DATASET_WRITE_SCOPES = frozenset({'dataset_versions.create:*'})
KERNEL_WRITE_SCOPES = frozenset({'kernels.get:*', 'kernels.update:*', 'kernels.execute:*'})


def require_owner_kaggle_write_token(client, owner, token, *, required_scopes, now=None):
    """Fail before any provider write if identity, expiry or scope is unclear."""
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
        if (response.active is not True or response.username != owner or type(response.exp) is not int or
                response.exp <= (int(time.time()) if now is None else now) or
                len(scopes) != len(required_scopes) or set(scopes) != required_scopes):
            raise ValueError('kaggle_write_identity_unverified')
    except Exception:
        raise ValueError('kaggle_write_identity_unverified') from None
