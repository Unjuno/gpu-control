from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .auth import Auth
from .config import Settings
from .workload_config import load_workloads
from .errors import GatewayError
from .http_inputs import RequestBodyReader
from .readiness import gateway_readiness_response
from .mcp_transport import handle_mcp_request
from .auth_http import create_auth_router
from .sites_http import create_sites_router
from .tools_http import create_tools_router
from .http_policy import install_http_policies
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
    install_http_policies(app, settings)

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
    app.include_router(create_sites_router(settings, service, ready=ready, inputs=input_reader))
    app.include_router(create_tools_router(service, auth, ready=ready, inputs=input_reader))

    @app.api_route("/mcp", methods=["POST", "GET", "DELETE"])
    async def mcp(request: Request):
        ready()
        return await handle_mcp_request(
            request, settings=settings, service=service, auth=auth, inputs=input_reader)

    return app
