from __future__ import annotations

import html
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from .auth import Auth, SCOPES, SESSION
from .client_ip import resolve_login_source
from .errors import GatewayError


def create_auth_router(settings, auth: Auth | None, *, ready, inputs) -> APIRouter:
    router = APIRouter()

    @router.get("/.well-known/oauth-protected-resource")
    @router.get("/.well-known/oauth-protected-resource/mcp")
    def metadata():
        ready()
        return {"resource": settings.resource, "authorization_servers": [auth.authorization_server],
                "scopes_supported": list(SCOPES), "bearer_methods_supported": ["header"]}

    @router.get("/auth/login")
    def login(request: Request):
        ready()
        return auth.login(request)

    @router.post("/auth/login")
    async def login_post(request: Request):
        ready()
        values = await inputs.form_body(request)
        source_hash = resolve_login_source(request, settings) if auth.local is not None else ""
        return await run_in_threadpool(
            auth.login_password, values.get("password", ""), values.get("next", "/"), source_hash,
        )

    @router.get("/auth/setup")
    def setup(token: str = ""):
        ready()
        return auth.setup(token)

    @router.post("/auth/setup")
    async def setup_post(request: Request):
        ready()
        values = await inputs.form_body(request)
        return auth.setup(values.get("token", ""), values.get("password", ""))

    @router.get("/auth/callback")
    def callback(request: Request, code: str, state: str):
        ready()
        return auth.callback(request, code, state)

    @router.get("/.well-known/oauth-authorization-server")
    def oauth_discovery():
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        return auth.local.discovery()

    @router.post("/oauth/register")
    async def oauth_register(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        try:
            return JSONResponse(
                auth.local.register_client(await inputs.json_body(request)),
                status_code=201, headers={"Cache-Control": "no-store"})
        except GatewayError as exc:
            return JSONResponse({"error": exc.code, "error_description": exc.message}, exc.status, headers={"Cache-Control":"no-store"})

    @router.get("/oauth/authorize")
    def oauth_authorize(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        if not auth.configured():
            raise GatewayError("auth_not_configured", "Complete owner authentication setup first", 503)
        session_token = request.cookies.get(SESSION, "")
        try:
            auth.local.session(session_token)
        except GatewayError:
            next_path = request.url.path + ("?" + request.url.query if request.url.query else "")
            return RedirectResponse("/auth/login?" + urlencode({"next": next_path}), 303)
        query_items = request.query_params.multi_items()
        if len({key for key, _ in query_items}) != len(query_items):
            raise GatewayError("invalid_request", "Duplicate OAuth parameters are not allowed", 400)
        params = dict(query_items)
        if {"csrf", "decision"}.intersection(params):
            raise GatewayError("invalid_request", "Reserved consent form parameters are not allowed", 400)
        details = auth.local.authorization_details(params, session_token)
        csrf = auth.local.session(session_token)["csrf"]
        labels = {
            "experiments:read": "View experiment plans, status, results and artifacts",
            "experiments:run": "Prepare and submit registered experiments",
            "experiments:cancel": "Cancel your experiments",
            "offline_access": "Keep this connection active with refresh tokens",
        }
        scope_rows = "".join(
            "<li>" + html.escape(labels[scope]) + " (<code>" + html.escape(scope) + "</code>)</li>"
            for scope in details["scope"].split()
        )
        hidden = "".join(
            "<input type='hidden' name='" + html.escape(key, quote=True) + "' value='" +
            html.escape(str(value), quote=True) + "'>"
            for key, value in params.items()
        )
        page = (
            "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta name='referrer' content='no-referrer'><title>Authorize GPU Control</title>"
            "<body><main style='max-width:40rem;margin:4rem auto;font-family:system-ui'>"
            "<h1>Authorize connection</h1><p><strong>" + html.escape(details["client_name"]) +
            "</strong> requests access to your GPU Control account.</p><p>Requested permissions:</p><ul>" + scope_rows +
            "</ul><p>Redirect destination: <code>" + html.escape(details["redirect_uri"]) + "</code></p>"
            "<form method='post' action='/oauth/authorize'>" + hidden +
            "<input type='hidden' name='csrf' value='" + html.escape(csrf, quote=True) + "'>"
            "<button name='decision' value='approve' type='submit'>Approve</button> "
            "<button name='decision' value='deny' type='submit'>Deny</button></form></main></body></html>"
        )
        return HTMLResponse(page, headers={"Cache-Control": "no-store"})

    @router.post("/oauth/authorize")
    async def oauth_authorize_submit(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        if not auth.configured():
            raise GatewayError("auth_not_configured", "Complete owner authentication setup first", 503)
        if request.headers.get("origin") != settings.public_url:
            raise GatewayError("invalid_origin", "Origin is not allowed", 403)
        values = await inputs.form_body(request)
        csrf = values.pop("csrf", "")
        decision = values.pop("decision", "")
        session_token = request.cookies.get(SESSION, "")
        session = auth.local.session(session_token)
        if not isinstance(csrf, str) or not secrets.compare_digest(csrf, session["csrf"]):
            raise GatewayError("csrf_failed", "OAuth authorization confirmation failed CSRF validation", 403)
        params = values
        details = auth.local.authorization_details(params, session_token)
        if decision == "deny":
            query = {"error": "access_denied"}
            if details["state"]:
                query["state"] = details["state"]
            separator = "&" if "?" in details["redirect_uri"] else "?"
            response = RedirectResponse(details["redirect_uri"] + separator + urlencode(query), 303)
            response.headers["Cache-Control"] = "no-store"
            return response
        if decision != "approve":
            raise GatewayError("invalid_request", "Choose whether to approve this connection", 400)
        code = auth.local.authorize(params, session_token, csrf, decision)
        query = {"code": code}
        if details["state"]:
            query["state"] = details["state"]
        separator = "&" if "?" in details["redirect_uri"] else "?"
        response = RedirectResponse(details["redirect_uri"] + separator + urlencode(query), 303)
        response.headers["Cache-Control"] = "no-store"
        return response

    @router.post("/oauth/token")
    async def oauth_token(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        try:
            return JSONResponse(auth.local.token(await inputs.form_body(request)), headers={"Cache-Control": "no-store"})
        except GatewayError as exc:
            return JSONResponse({"error": exc.code, "error_description": exc.message}, exc.status, headers={"Cache-Control":"no-store"})

    @router.post("/oauth/revoke")
    async def oauth_revoke(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        try:
            auth.local.revoke(await inputs.form_body(request))
            return Response(status_code=200, headers={
                "Cache-Control": "no-store", "Pragma": "no-cache",
            })
        except GatewayError as exc:
            return JSONResponse({"error": exc.code, "error_description": exc.message}, exc.status,
                                headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    @router.get("/api/session")
    def session(request: Request):
        ready()
        principal = auth.authenticate(request, browser_only=True)
        return {"owner": principal.owner, "scopes": sorted(principal.scopes), "csrf": auth.session(request)["csrf"]}

    @router.post("/auth/logout")
    def logout(request: Request):
        ready()
        auth.authenticate(request, mutation=True, browser_only=True)
        auth.logout(request)
        response = JSONResponse({"signed_out": True})
        response.delete_cookie(SESSION, path="/")
        return response

    return router
