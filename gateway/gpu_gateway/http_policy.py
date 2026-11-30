"""Application-wide security headers and HTTP error projections."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .errors import GatewayError


def install_http_policies(app: FastAPI, settings: Settings | None) -> None:
    """Install shared Gateway headers and stable framework error responses."""

    @app.middleware("http")
    async def headers(request: Request, call_next):
        try:
            response = await call_next(request)
        except SQLAlchemyError:
            response = JSONResponse(
                {"code": "database_unavailable",
                 "message": "Initialize/configure the durable gateway database"},
                503,
            )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'self'"
        )
        if request.url.path.startswith(("/api", "/mcp", "/auth", "/oauth", "/internal/sites/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(GatewayError)
    async def gateway_error(request: Request, exc: GatewayError):
        headers = dict(exc.headers)
        if exc.status in {401, 403} and settings:
            challenge = (
                f'Bearer resource_metadata="{settings.public_url}'
                '/.well-known/oauth-protected-resource/mcp"'
            )
            if exc.code == "insufficient_scope":
                challenge += (
                    ', error="insufficient_scope", scope="'
                    + exc.message.removeprefix("Required scope: ") + '"'
                )
            headers["WWW-Authenticate"] = challenge
        return JSONResponse({"code": exc.code, "message": exc.message}, exc.status, headers=headers)
