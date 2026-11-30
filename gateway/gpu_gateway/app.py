from __future__ import annotations

import json
import html
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .auth import Auth, SCOPES, SESSION
from .config import Settings
from .workload_config import load_workloads
from .client_ip import resolve_login_source
from .errors import GatewayError
from .readiness import gateway_readiness_response
from .protocol import tools
from .mcp_transport import handle_mcp_request
from .sites_delegation import consume_submit_authorization, principal_for, verify_and_claim
from .service import ExperimentService
from .store import Store

STATIC = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None, *, service=None, auth=None) -> FastAPI:
    configuration_error = False
    try:
        settings = settings or Settings.from_env()
        settings.validate()
        settings.validate_api_security()
        if service is None:
            store = Store(settings.database_url)
            service = ExperimentService(store, settings, load_workloads())
        else:
            store = service.store
        auth = auth or Auth(settings, store=store)
    except (ValueError, TypeError):
        # Health/UI can explain missing deployment configuration without exposing secrets.
        configuration_error = True
    app = FastAPI(title="GPU Control Gateway", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service, app.state.auth = service, auth

    @app.middleware("http")
    async def headers(request: Request, call_next):
        try:
            response = await call_next(request)
        except SQLAlchemyError:
            response = JSONResponse({"code": "database_unavailable", "message": "Initialize/configure the durable gateway database"}, 503)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if request.url.path.startswith(("/api", "/mcp", "/auth", "/oauth", "/internal/sites/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(GatewayError)
    async def gateway_error(request, exc):
        headers = dict(exc.headers)
        if exc.status in {401, 403} and settings:
            challenge = f'Bearer resource_metadata="{settings.public_url}/.well-known/oauth-protected-resource/mcp"'
            if exc.code == "insufficient_scope":
                challenge += ', error="insufficient_scope", scope="' + exc.message.removeprefix("Required scope: ") + '"'
            headers["WWW-Authenticate"] = challenge
        return JSONResponse({"code": exc.code, "message": exc.message}, exc.status, headers=headers)

    def ready():
        if configuration_error or service is None or auth is None:
            raise GatewayError("configuration_required", "The Gateway is not configured", 503)

    async def raw_body(request):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > settings.max_request_bytes:
                raise GatewayError("request_too_large", "Request exceeds size limit", 413)
        return bytes(data)

    def parse_json_body(data):
        try:
            def reject_constant(_):
                raise ValueError()
            def pairs(values):
                result = {}
                for key, value in values:
                    if key in result: raise ValueError()
                    result[key] = value
                return result
            return json.loads(data, parse_constant=reject_constant, object_pairs_hook=pairs)
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise GatewayError("invalid_json", "Valid JSON with unique keys is required", 400)

    async def body(request):
        if not request.headers.get("content-type", "").startswith("application/json"):
            raise GatewayError("content_type", "application/json is required", 415)
        return parse_json_body(await raw_body(request))

    async def form(request):
        if not request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
            raise GatewayError("content_type", "application/x-www-form-urlencoded is required", 415)
        try:
            parsed = parse_qs((await raw_body(request)).decode("utf-8"), keep_blank_values=True, strict_parsing=True)
        except (UnicodeDecodeError, ValueError):
            raise GatewayError("invalid_form", "Valid form data is required", 400)
        if any(len(values) != 1 for values in parsed.values()):
            raise GatewayError("invalid_form", "Duplicate form fields are not allowed", 400)
        return {key: values[0] for key, values in parsed.items()}

    @app.get("/healthz")
    def health():
        return {"service": "gpu-control-gateway", "configured": not configuration_error,
                "auth_configured": bool(not configuration_error and auth and auth.configured()),
                "auth_mode": "external_oidc" if auth and auth.external else "local_oauth",
                "gpu_started_by_health_check": False}

    @app.get("/readyz")
    def readiness():
        return gateway_readiness_response(
            configuration_error=configuration_error, service=service,
            auth=auth, settings=settings)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/.well-known/oauth-protected-resource")
    @app.get("/.well-known/oauth-protected-resource/mcp")
    def metadata():
        ready()
        return {"resource": settings.resource, "authorization_servers": [auth.authorization_server],
                "scopes_supported": list(SCOPES), "bearer_methods_supported": ["header"]}

    @app.get("/auth/login")
    def login(request: Request):
        ready()
        return auth.login(request)

    @app.post("/auth/login")
    async def login_post(request: Request):
        ready()
        values = await form(request)
        source_hash = resolve_login_source(request, settings) if auth.local is not None else ""
        return await run_in_threadpool(
            auth.login_password, values.get("password", ""), values.get("next", "/"), source_hash,
        )

    @app.get("/auth/setup")
    def setup(token: str = ""):
        ready()
        return auth.setup(token)

    @app.post("/auth/setup")
    async def setup_post(request: Request):
        ready()
        values = await form(request)
        return auth.setup(values.get("token", ""), values.get("password", ""))

    @app.get("/auth/callback")
    def callback(request: Request, code: str, state: str):
        ready()
        return auth.callback(request, code, state)

    @app.get("/.well-known/oauth-authorization-server")
    def oauth_discovery():
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        return auth.local.discovery()

    @app.post("/oauth/register")
    async def oauth_register(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        try:
            return JSONResponse(auth.local.register_client(await body(request)), status_code=201, headers={"Cache-Control":"no-store"})
        except GatewayError as exc:
            return JSONResponse({"error": exc.code, "error_description": exc.message}, exc.status, headers={"Cache-Control":"no-store"})

    @app.get("/oauth/authorize")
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

    @app.post("/oauth/authorize")
    async def oauth_authorize_submit(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        if not auth.configured():
            raise GatewayError("auth_not_configured", "Complete owner authentication setup first", 503)
        if request.headers.get("origin") != settings.public_url:
            raise GatewayError("invalid_origin", "Origin is not allowed", 403)
        values = await form(request)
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

    @app.post("/oauth/token")
    async def oauth_token(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        try:
            return JSONResponse(auth.local.token(await form(request)), headers={"Cache-Control": "no-store"})
        except GatewayError as exc:
            return JSONResponse({"error": exc.code, "error_description": exc.message}, exc.status, headers={"Cache-Control":"no-store"})

    @app.post("/oauth/revoke")
    async def oauth_revoke(request: Request):
        ready()
        if auth.external or auth.local is None:
            raise GatewayError("not_found", "Built-in OAuth server is not enabled", 404)
        try:
            auth.local.revoke(await form(request))
            return Response(status_code=200, headers={
                "Cache-Control": "no-store", "Pragma": "no-cache",
            })
        except GatewayError as exc:
            return JSONResponse({"error": exc.code, "error_description": exc.message}, exc.status,
                                headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    @app.get("/api/session")
    def session(request: Request):
        ready()
        principal = auth.authenticate(request, browser_only=True)
        return {"owner": principal.owner, "scopes": sorted(principal.scopes), "csrf": auth.session(request)["csrf"]}

    @app.post("/auth/logout")
    def logout(request: Request):
        ready()
        auth.authenticate(request, mutation=True, browser_only=True)
        auth.logout(request)
        response = JSONResponse({"signed_out": True})
        response.delete_cookie(SESSION, path="/")
        return response

    @app.get("/api/tools")
    def get_tools(request: Request):
        ready()
        return {"tools": tools(auth.authenticate(request))}

    @app.post("/api/tools/{name}")
    async def invoke(request: Request, name: str):
        ready()
        principal = await run_in_threadpool(auth.authenticate, request, mutation=True)
        arguments = await body(request)
        if not isinstance(arguments, dict):
            raise GatewayError("invalid_arguments", "An argument object is required")
        return await run_in_threadpool(service.invoke, principal, name, arguments)

    @app.post("/internal/sites/v1/tools/{name}")
    async def invoke_from_sites(request: Request, name: str):
        """Invoke one canonical tool from the authenticated Sites boundary.

        This endpoint does not trust forwarded identity headers.  The exact
        owner, tool and arguments are signed, time-bounded and replay-claimed
        in PostgreSQL before dispatch.
        """
        ready()
        if not request.headers.get("content-type", "").startswith("application/json"):
            raise GatewayError("content_type", "application/json is required", 415)
        signed_body = await raw_body(request)
        payload = parse_json_body(signed_body)
        delegated = await run_in_threadpool(
            verify_and_claim,
            payload=payload,
            signed_body=signed_body,
            signature=request.headers.get("x-gpu-control-sites-signature"),
            settings=settings,
            engine=service.store.engine,
            expected_tool=name,
        )
        if name == "experiment_submit":
            principal, arguments = await run_in_threadpool(
                consume_submit_authorization, request=delegated, service=service)
        else:
            principal, arguments = principal_for(delegated), delegated.arguments
        from .experiment_api import invoke as invoke_experiment
        return await run_in_threadpool(
            invoke_experiment, service, principal, name, arguments,
        )

    @app.post("/api/approvals/{run_id}")
    async def approve(request: Request, run_id: str):
        ready()
        principal = await run_in_threadpool(auth.authenticate, request, mutation=True, browser_only=True)
        arguments = await body(request)
        if not isinstance(arguments, dict) or set(arguments) != {"fingerprint"}:
            raise GatewayError("invalid_arguments", "Provide only the exact plan fingerprint")
        return await run_in_threadpool(service.approve, principal, run_id, arguments["fingerprint"])

    @app.api_route("/mcp", methods=["POST", "GET", "DELETE"])
    async def mcp(request: Request):
        ready()
        return await handle_mcp_request(
            request, settings=settings, service=service, auth=auth, parse_body=body)

    return app
