from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .auth import Auth
from .config import Settings
from .workload_config import load_workloads
from .errors import GatewayError
from .http_inputs import RequestBodyReader
from .readiness import gateway_readiness_response
from .protocol import tools
from .mcp_transport import handle_mcp_request
from .auth_http import create_auth_router
from .sites_delegation import consume_submit_authorization, principal_for, verify_and_claim
from .service import ExperimentService
from .store import Store

STATIC = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None, *, service=None, auth=None) -> FastAPI:
    configuration_error = False
    input_reader = None
    try:
        settings = settings or Settings.from_env()
        settings.validate()
        settings.validate_api_security()
        input_reader = RequestBodyReader(settings.max_request_bytes)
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

    app.include_router(create_auth_router(settings, auth, ready=ready, inputs=input_reader))

    @app.get("/api/tools")
    def get_tools(request: Request):
        ready()
        return {"tools": tools(auth.authenticate(request))}

    @app.post("/api/tools/{name}")
    async def invoke(request: Request, name: str):
        ready()
        principal = await run_in_threadpool(auth.authenticate, request, mutation=True)
        arguments = await input_reader.json_body(request)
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
        signed_body, payload = await input_reader.raw_json_body(request)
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
        arguments = await input_reader.json_body(request)
        if not isinstance(arguments, dict) or set(arguments) != {"fingerprint"}:
            raise GatewayError("invalid_arguments", "Provide only the exact plan fingerprint")
        return await run_in_threadpool(service.approve, principal, run_id, arguments["fingerprint"])

    @app.api_route("/mcp", methods=["POST", "GET", "DELETE"])
    async def mcp(request: Request):
        ready()
        return await handle_mcp_request(
            request, settings=settings, service=service, auth=auth, inputs=input_reader)

    return app
