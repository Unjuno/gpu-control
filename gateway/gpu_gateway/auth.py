from __future__ import annotations

import hashlib
import html
import json
import math
import secrets
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from jwt.exceptions import PyJWKClientConnectionError

from .config import Settings
from .errors import GatewayError
from .local_oauth import LocalOAuth
from .local_owner_auth import LocalOwnerAuth
from .service import Principal
from .scopes import GATEWAY_SCOPES

SESSION = "gpu_gateway_session"
LOGIN_STATE = "gpu_gateway_login"
MAX_OIDC_TOKEN_RESPONSE_BYTES = 65536


def _read_bounded_oauth_json(response) -> dict:
    """Read a small, uncompressed OAuth JSON response without buffering it all."""
    headers = response.headers
    content_encoding = headers.get("content-encoding", "identity").lower()
    if content_encoding not in ("", "identity"):
        raise ValueError("compressed OAuth responses are not accepted")
    content_length = headers.get("content-length")
    if content_length is not None:
        try:
            length = int(content_length)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid OAuth response length") from exc
        if length < 0 or length > MAX_OIDC_TOKEN_RESPONSE_BYTES:
            raise ValueError("OAuth response exceeds the byte limit")

    body = bytearray()
    for chunk in response.iter_raw():
        if len(body) + len(chunk) > MAX_OIDC_TOKEN_RESPONSE_BYTES:
            raise ValueError("OAuth response exceeds the byte limit")
        body.extend(chunk)

    def unique_object(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate OAuth JSON key")
            value[key] = item
        return value

    def reject_constant(_value):
        raise ValueError("non-finite OAuth JSON number")

    def finite_float(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError("non-finite OAuth JSON number")
        return parsed

    try:
        result = json.loads(bytes(body).decode("utf-8"),
                            object_pairs_hook=unique_object,
                            parse_constant=reject_constant,
                            parse_float=finite_float)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid OAuth JSON response") from exc
    if not isinstance(result, dict):
        raise ValueError("OAuth response must be a JSON object")
    return result


class BoundedJWKClient(jwt.PyJWKClient):
    """Use the configured JWKS URI without redirects or unbounded response reads."""

    def fetch_data(self):
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                with client.stream(
                    "GET", self.uri,
                    headers={**self.headers, "Accept-Encoding": "identity"},
                ) as response:
                    response.raise_for_status()
                    jwk_set = _read_bounded_oauth_json(response)
        except (httpx.HTTPError, OSError, TimeoutError, ValueError):
            raise PyJWKClientConnectionError("Failed to fetch a bounded OIDC JWKS response") from None

        if self.jwk_set_cache is not None:
            self.jwk_set_cache.put(jwk_set)
        return jwk_set


def _safe_next(value: str | None) -> str:
    return value if isinstance(value, str) and value.startswith("/") and not value.startswith("//") and "\x00" not in value else "/"


class Auth:
    """External OIDC resource server or built-in single-owner OAuth 2.1.

    External OIDC remains supported when GATEWAY_OIDC_ISSUER is configured.
    Otherwise the gateway uses its durable local OAuth server. Provider API
    credentials never enter either authentication path.
    """

    def __init__(self, settings: Settings, store=None, keys=None):
        self.settings = settings
        self.external = bool(settings.issuer)
        self.owner_auth = None if self.external else (LocalOwnerAuth(store) if store is not None else None)
        self.local = None if self.external or store is None else LocalOAuth(settings, store, self.owner_auth)
        self.keys = keys or (
            BoundedJWKClient(settings.jwks_url, cache_keys=True, lifespan=300, timeout=5)
            if self.external and settings.jwks_url else None
        )
        self.fernet = Fernet(settings.cookie_key.encode()) if self.external and settings.cookie_key else None

    def configured(self) -> bool:
        if self.external:
            return self.settings.auth_ready
        return bool(self.owner_auth and self.owner_auth.configured())

    @property
    def authorization_server(self) -> str:
        return self.settings.issuer if self.external else self.settings.public_url

    def decode(self, token: str, audience: str) -> dict:
        if not self.external:
            if self.local is None or audience != self.settings.resource:
                raise GatewayError("invalid_token", "Invalid token audience", 401)
            return self.local.verify_access(token)
        if not self.settings.auth_ready or self.keys is None:
            raise GatewayError("auth_not_configured", "Configure OIDC and the owner allowlist", 503)
        try:
            if len(token) > 16384:
                raise ValueError()
            key = self.keys.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token, key, algorithms=["RS256", "ES256"],
                audience=audience, issuer=self.settings.issuer,
                options={"require": ["iss", "sub", "aud", "exp", "iat"]},
            )
            if claims["sub"] not in self.settings.allowed_subjects:
                raise ValueError()
            return claims
        except (jwt.PyJWTError, ValueError, TypeError, KeyError):
            raise GatewayError("invalid_token", "Invalid or unauthorized access token", 401)

    def verify(self, token: str, *, browser=False) -> Principal:
        claims = self.decode(token, self.settings.resource)
        scope = claims.get("scope", "")
        if not isinstance(scope, str):
            raise GatewayError("invalid_token", "Invalid scope claim", 401)
        owner = hashlib.sha256((claims["iss"] + "\x00" + claims["sub"]).encode()).hexdigest()
        return Principal(owner, frozenset(scope.split()), browser)

    def seal(self, value: dict) -> str:
        if not self.external or self.fernet is None:
            raise GatewayError("web_auth_not_configured", "External OIDC cookie sealing is not configured", 503)
        return self.fernet.encrypt(json.dumps(value).encode()).decode()

    def unseal(self, value: str, ttl: int) -> dict:
        try:
            if not self.external or self.fernet is None:
                raise ValueError()
            return json.loads(self.fernet.decrypt(value.encode(), ttl=ttl))
        except (InvalidToken, ValueError, TypeError, KeyError):
            raise GatewayError("invalid_session", "Sign in again", 401)

    def session(self, request: Request) -> dict:
        raw = request.cookies.get(SESSION, "")
        if not self.external:
            if self.owner_auth is None:
                raise GatewayError("auth_not_configured", "Authentication store is unavailable", 503)
            return self.owner_auth.session(raw)
        return self.unseal(raw, 3600)

    def authenticate(self, request: Request, *, mutation=False, browser_only=False) -> Principal:
        origin = request.headers.get("origin")
        if origin is not None and origin != self.settings.public_url:
            raise GatewayError("invalid_origin", "Origin is not allowed", 403)
        authorization = request.headers.get("authorization", "")
        if authorization:
            if browser_only or not authorization.startswith("Bearer "):
                raise GatewayError("browser_approval_required", "Use the authenticated Web approval page", 403)
            return self.verify(authorization[7:])
        session = self.session(request)
        if mutation:
            csrf = request.headers.get("x-csrf-token", "")
            if origin != self.settings.public_url or not csrf or not secrets.compare_digest(csrf, session.get("csrf", "")):
                raise GatewayError("csrf_failed", "Browser request failed CSRF validation", 403)
        if not self.external:
            claims = {"iss": self.settings.public_url, "sub": session["sub"]}
            owner = hashlib.sha256((claims["iss"] + "\x00" + claims["sub"]).encode()).hexdigest()
            return Principal(owner, frozenset(GATEWAY_SCOPES), True)
        return self.verify(session["access_token"], browser=True)

    def _login_html(self, next_path: str, error: str = "") -> HTMLResponse:
        err = f"<p role='alert'>{html.escape(error)}</p>" if error else ""
        value = html.escape(_safe_next(next_path), quote=True)
        return HTMLResponse(
            "<!doctype html><html lang='ja'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>GPU Control Login</title><body><main style='max-width:32rem;margin:4rem auto;font-family:system-ui'>"
            "<h1>GPU Control</h1><p>所有者パスワードでログインしてください。</p>" + err +
            "<form method='post' action='/auth/login'><input type='hidden' name='next' value='" + value + "'>"
            "<label>パスワード <input name='password' type='password' minlength='12' required autocomplete='current-password'></label>"
            "<button type='submit'>ログイン</button></form></main></body></html>",
            headers={"Cache-Control": "no-store"},
        )

    def _setup_html(self, token: str, error: str = "") -> HTMLResponse:
        err = f"<p role='alert'>{html.escape(error)}</p>" if error else ""
        value = html.escape(token, quote=True)
        return HTMLResponse(
            "<!doctype html><html lang='ja'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>GPU Control Setup</title><body><main style='max-width:32rem;margin:4rem auto;font-family:system-ui'>"
            "<h1>初期認証設定</h1><p>このgateway専用の所有者パスワードを設定します。</p>" + err +
            "<form method='post' action='/auth/setup'><input type='hidden' name='token' value='" + value + "'>"
            "<label>新しいパスワード <input name='password' type='password' minlength='12' required autocomplete='new-password'></label>"
            "<button type='submit'>設定</button></form></main></body></html>",
            headers={"Cache-Control": "no-store"},
        )

    def login(self, request: Request | None = None):
        if not self.external:
            return self._login_html(_safe_next(request.query_params.get("next") if request else "/"))
        if not self.settings.web_auth_ready:
            raise GatewayError("web_auth_not_configured", "Configure OIDC browser client and cookie key", 503)
        state, nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        import base64
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = {
            "response_type": "code", "client_id": self.settings.client_id,
            "redirect_uri": self.settings.public_url + "/auth/callback",
            "scope": "openid " + " ".join(GATEWAY_SCOPES), "resource": self.settings.resource,
            "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
        }
        response = RedirectResponse(self.settings.authorization_endpoint + "?" + urlencode(query), 303)
        response.set_cookie(
            LOGIN_STATE, self.seal({"state": state, "nonce": nonce, "verifier": verifier}),
            httponly=True, secure=self.settings.public_url.startswith("https:"),
            samesite="lax", max_age=600, path="/auth",
        )
        return response

    def login_password(self, password: str, next_path: str, source_hash: str) -> RedirectResponse:
        if self.external or self.owner_auth is None:
            raise GatewayError("invalid_auth_mode", "Password login is unavailable", 404)
        session = self.owner_auth.login(password, source_hash)
        response = RedirectResponse(_safe_next(next_path), 303)
        response.set_cookie(
            SESSION, session.token, httponly=True, secure=self.settings.public_url.startswith("https:"),
            samesite="lax", max_age=12 * 3600, path="/",
        )
        return response

    def setup(self, token: str, password: str | None = None):
        if self.external or self.owner_auth is None:
            raise GatewayError("invalid_auth_mode", "Local setup is unavailable", 404)
        if password is None:
            return self._setup_html(token)
        self.owner_auth.bootstrap_admin(token, password)
        return RedirectResponse("/auth/login", 303)

    def logout(self, request: Request) -> None:
        if not self.external and self.owner_auth is not None:
            self.owner_auth.logout(request.cookies.get(SESSION, ""))

    def callback(self, request: Request, code: str, state: str) -> RedirectResponse:
        if not self.external:
            raise GatewayError("invalid_auth_mode", "OIDC callback is unavailable", 404)
        pending = self.unseal(request.cookies.get(LOGIN_STATE, ""), 600)
        if not state or not secrets.compare_digest(state, pending["state"]):
            raise GatewayError("invalid_oauth_state", "OAuth state validation failed", 400)
        payload = {
            "grant_type": "authorization_code", "code": code,
            "redirect_uri": self.settings.public_url + "/auth/callback",
            "client_id": self.settings.client_id, "code_verifier": pending["verifier"],
            "resource": self.settings.resource,
        }
        basic = (self.settings.client_id, self.settings.client_secret) if self.settings.client_secret else None
        try:
            with httpx.Client(timeout=10, follow_redirects=False) as client:
                with client.stream(
                    "POST", self.settings.token_endpoint, data=payload, auth=basic,
                    headers={"Accept-Encoding": "identity"},
                ) as response:
                    response.raise_for_status()
                    tokens = _read_bounded_oauth_json(response)
            identity = self.decode(tokens["id_token"], self.settings.client_id)
            if identity.get("nonce") != pending["nonce"]:
                raise ValueError()
            claims = self.decode(tokens["access_token"], self.settings.resource)
            if claims["sub"] != identity["sub"]:
                raise ValueError()
            self.verify(tokens["access_token"], browser=True)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise GatewayError("oauth_exchange_failed", "OAuth exchange failed; verify client, resource and scopes", 401)
        result = RedirectResponse("/", 303)
        result.delete_cookie(LOGIN_STATE, path="/auth")
        sealed = self.seal({"access_token": tokens["access_token"], "csrf": secrets.token_urlsafe(32)})
        if len(sealed) > 3800:
            raise GatewayError("token_too_large", "Configure opaque server-side sessions for this identity provider", 503)
        result.set_cookie(
            SESSION, sealed, httponly=True, secure=self.settings.public_url.startswith("https:"),
            samesite="lax", max_age=3600, path="/",
        )
        return result
