"""Verify the exact personal Kaggle write token inside a sender process."""
import re
import time
from datetime import timedelta
from urllib.parse import urlsplit

DATASET_WRITE_SCOPES = frozenset({'dataset_versions.create:*'})
KERNEL_WRITE_SCOPES = frozenset({'kernels.get:*', 'kernels.update:*', 'kernels.execute:*'})
EPHEMERAL_ADMIN_SCOPE = frozenset({'resources.admin:*'})
MAX_EPHEMERAL_ADMIN_SECONDS = 900


class KaggleTokenRateLimited(Exception):
    """A fixed, bounded signal; never include a provider response or token."""
    def __init__(self, retry_after_seconds=120, operation='unknown'):
        super().__init__('kaggle_token_rate_limited')
        self.retry_after_seconds = (retry_after_seconds if type(retry_after_seconds) is int and
                                    1 <= retry_after_seconds <= 3600 else 120)
        self.operation = operation if operation in ('introspect', 'generate') else 'unknown'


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


def is_trusted_ephemeral_admin(response, owner, *, now=None):
    """Check a short-lived *broad* role for a credential-isolated worker.

    This is not a resource-scoped or read-only credential. Its use is safe only
    behind a fixed sender/reader that never runs repository code and limits
    provider operations. Never expose this token to a notebook or MCP client.
    """
    current = int(time.time()) if now is None else now
    expiration = getattr(response, 'exp', None)
    scope = getattr(response, 'scope', None)
    return (type(current) is int and current >= 0 and getattr(response, 'active', None) is True and
            getattr(response, 'username', None) == owner and isinstance(scope, str) and
            scope.split() == ['resources.admin:*'] and type(expiration) is int and
            current < expiration <= current + MAX_EPHEMERAL_ADMIN_SECONDS + 5)


def _guard_issuer_session(client):
    """Permit only fixed Kaggle token operations, with bounded network waits."""
    import requests
    http = client.http_client()
    http._init_session()
    session = http._session
    session.trust_env = False
    session.mount('https://', requests.adapters.HTTPAdapter(max_retries=0))
    original = session.send

    def send(request, **kwargs):
        try:
            parsed = urlsplit(request.url)
            valid = (request.method == 'POST' and parsed.scheme == 'https' and
                parsed.hostname == 'api.kaggle.com' and parsed.port in (None, 443) and
                not parsed.username and not parsed.password and not parsed.query and not parsed.fragment and
                parsed.path in {'/v1/security.OAuthService/IntrospectToken',
                                '/v1/users.AccountService/GenerateAccessToken'})
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValueError('kaggle_token_target_invalid')
        kwargs.update(timeout=(5, 5), allow_redirects=False, proxies={})
        response = original(request, **kwargs)
        if response.status_code == 429:
            raw_retry = getattr(response, 'headers', {}).get('retry-after', '')
            retry = int(raw_retry) if isinstance(raw_retry, str) and raw_retry.isascii() and raw_retry.isdigit() and len(raw_retry) <= 4 else 120
            response.close()
            operation = 'generate' if parsed.path.endswith('/GenerateAccessToken') else 'introspect'
            raise KaggleTokenRateLimited(min(3600, max(1, retry)), operation)
        if not 200 <= response.status_code < 300:
            response.close()
            raise ValueError('kaggle_token_request_failed')
        return response

    session.send = send


def mint_trusted_ephemeral_admin(root_token, owner, ttl_seconds, *, client_factory=None, clock=time.time,
                                  include_expiration=False):
    """Mint an expiring Kaggle role for fixed credential-isolated operations.

    The token is sensitive and may only enter the trusted adapter's ephemeral
    process cache or a per-call Modal Secret. Parent and child identity, role
    and the child's concrete expiry are checked. ``include_expiration`` returns
    that verified expiry alongside the token for the in-process cache.
    Exceptions never contain provider responses or either token.
    """
    from kagglesdk.kaggle_client import KaggleClient
    from kagglesdk.kaggle_env import KaggleEnv
    from kagglesdk.security.types.authentication import AuthorizationRoleScope, AuthorizationScope
    from kagglesdk.security.types.oauth_service import IntrospectTokenRequest
    from kagglesdk.users.types.account_service import ApiVersion, GenerateAccessTokenRequest

    if (not isinstance(owner, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}', owner) is None or
            not isinstance(root_token, str) or not 1 <= len(root_token) <= 8192 or
            root_token != root_token.strip() or any(ch.isspace() for ch in root_token) or
            type(ttl_seconds) is not int or not 60 <= ttl_seconds <= MAX_EPHEMERAL_ADMIN_SECONDS or
            not callable(clock) or type(include_expiration) is not bool):
        raise ValueError('kaggle_ephemeral_token_unavailable')
    factory = client_factory or (lambda token: KaggleClient(env=KaggleEnv.PROD, api_token=token, verbose=False))
    try:
        with factory(root_token) as client:
            _guard_issuer_session(client)
            request = IntrospectTokenRequest()
            request.token = root_token
            parent = client.security.oauth_client.introspect_token(request)
            now = int(clock())
            if (not active_personal_token(parent, now=now) or parent.username != owner or
                    not isinstance(parent.scope, str) or parent.scope.split() != ['resources.admin:*']):
                raise ValueError('invalid_parent')
            role = AuthorizationRoleScope()
            role.name = 'resources.admin'
            scope = AuthorizationScope()
            scope.role = role
            scope.resource_id = -1
            generate = GenerateAccessTokenRequest()
            generate.api_version = ApiVersion.API_VERSION_V1
            generate.expiration_duration = timedelta(seconds=ttl_seconds)
            generate.authorization_scopes = [scope]
            issued = client.users.account_client.generate_access_token(generate)
            child = issued.token
            if (not isinstance(child, str) or not 1 <= len(child) <= 8192 or child == root_token or
                    child != child.strip() or any(ch.isspace() for ch in child) or
                    type(issued.expires_in) is not int or not 30 <= issued.expires_in <= ttl_seconds):
                raise ValueError('invalid_child')
            request.token = child
            verified = client.security.oauth_client.introspect_token(request)
            now = int(clock())
            if (not is_trusted_ephemeral_admin(verified, owner, now=now) or
                    not now + 15 < verified.exp <= now + ttl_seconds + 5):
                raise ValueError('invalid_child')
            return (child, verified.exp) if include_expiration else child
    except KaggleTokenRateLimited as error:
        raise KaggleTokenRateLimited(error.retry_after_seconds, error.operation) from None
    except Exception:
        raise ValueError('kaggle_ephemeral_token_unavailable') from None


def require_owner_kaggle_write_token(client, owner, token, *, required_scopes, now=None,
                                     allow_trusted_ephemeral_admin=False):
    """Require the exact owner and scopes, or an explicitly isolated short-lived role."""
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
        scoped = (active_personal_token(response, now=now) and response.username == owner and
                  len(scopes) == len(required_scopes) and set(scopes) == required_scopes)
        ephemeral = (allow_trusted_ephemeral_admin is True and
                     is_trusted_ephemeral_admin(response, owner, now=now))
        if not scoped and not ephemeral:
            raise ValueError('kaggle_write_identity_unverified')
    except Exception:
        raise ValueError('kaggle_write_identity_unverified') from None
