from __future__ import annotations

import hashlib
import html
import secrets

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .auth_cookies import SESSION
from .config import Settings
from .errors import GatewayError
from .external_oidc import ExternalOIDC
from .local_oauth import LocalOAuth
from .local_owner_auth import LocalOwnerAuth
from .service import Principal
from .scopes import GATEWAY_SCOPES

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
        self.external_oidc = ExternalOIDC(settings, keys) if self.external else None

    def configured(self) -> bool:
        if self.external:
            return self.settings.auth_ready
        return bool(self.owner_auth and self.owner_auth.configured())

    @property
    def authorization_server(self) -> str:
        return self.settings.issuer if self.external else self.settings.public_url

    def verify(self, token: str, *, browser=False) -> Principal:
        if self.external:
            return self.external_oidc.verify(token, browser=browser)
        if self.local is None:
            raise GatewayError("invalid_token", "Invalid token audience", 401)
        claims = self.local.verify_access(token)
        scope = claims.get("scope", "")
        if not isinstance(scope, str):
            raise GatewayError("invalid_token", "Invalid scope claim", 401)
        owner = hashlib.sha256((claims["iss"] + "\x00" + claims["sub"]).encode()).hexdigest()
        return Principal(owner, frozenset(scope.split()), browser)

    def session(self, request: Request) -> dict:
        raw = request.cookies.get(SESSION, "")
        if not self.external:
            if self.owner_auth is None:
                raise GatewayError("auth_not_configured", "Authentication store is unavailable", 503)
            return self.owner_auth.session(raw)
        return self.external_oidc.session(raw)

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
        return self.external_oidc.login()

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
        return self.external_oidc.callback(request, code, state)
