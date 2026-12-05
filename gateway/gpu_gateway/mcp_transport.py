"""HTTP transport boundary for the Gateway's Streamable HTTP MCP endpoint."""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from .auth import Auth
from .config import Settings
from .errors import GatewayError
from .http_inputs import RequestBodyReader
from .protocol import (
    dispatch,
    error,
    normalize_jsonrpc_identifier,
    required_chatgpt_scope,
    validate_headers,
)


def _oauth_tool_auth_error(identifier, public_url: str, scope: str, *, insufficient_scope: bool):
    error_code = "insufficient_scope" if insufficient_scope else "invalid_token"
    description = ("Authorize this connection with the required permission" if insufficient_scope
                   else "Sign in to authorize this connection")
    challenge = (f'Bearer resource_metadata="{public_url}/.well-known/oauth-protected-resource/mcp", '
                 f'error="{error_code}", error_description="{description}"')
    if insufficient_scope:
        challenge += f', scope="{scope}"'
    return {"jsonrpc": "2.0", "id": identifier, "result": {
        "content": [{"type": "text", "text": description}], "isError": True,
        "_meta": {"mcp/www_authenticate": [challenge]},
    }}


async def handle_mcp_request(
        request: Request, *, settings: Settings, service, auth: Auth,
        inputs: RequestBodyReader):
    """Enforce the MCP HTTP contract, authenticate, and dispatch one request."""
    # MCP has a bearer-only boundary, independent of ambient browser cookies.
    origin = request.headers.get("origin")
    if origin is not None and origin != settings.public_url:
        raise GatewayError("invalid_origin", "Origin is not allowed", 403)
    if request.method != "POST":
        return Response(status_code=405, headers={"Allow": "POST"})
    accept = request.headers.get("accept", "")
    if "application/json" not in accept or "text/event-stream" not in accept:
        raise GatewayError("not_acceptable", "Accept must include application/json and text/event-stream", 406)
    try:
        payload = await inputs.json_body(request)
    except GatewayError as exc:
        if exc.code == "invalid_json":
            return JSONResponse(error(None, -32700, "Parse error"), 400)
        if exc.code == "invalid_json_number":
            return JSONResponse(error(None, -32600, "Invalid Request"), 400)
        raise
    authorization = request.headers.get("authorization", "")
    principal = None
    auth_error = None
    if authorization.startswith("Bearer "):
        try:
            principal = await run_in_threadpool(auth.verify, authorization[7:])
        except GatewayError as exc:
            auth_error = exc
    else:
        auth_error = GatewayError("invalid_token", "Bearer access token is required", 401)

    # ChatGPT's tool-level linking UI needs a JSON-RPC tool error carrying
    # mcp/www_authenticate; other requests use the HTTP challenge.
    params = payload.get("params", {}) if isinstance(payload, dict) else {}
    tool_name = params.get("name") if isinstance(params, dict) else None
    required_scope = required_chatgpt_scope(tool_name) if isinstance(tool_name, str) else None
    if (auth_error is not None and isinstance(payload, dict) and
            payload.get("method") == "tools/call" and required_scope):
        identifier = normalize_jsonrpc_identifier(payload.get("id"))
        result = _oauth_tool_auth_error(
            identifier, settings.public_url, required_scope,
            insufficient_scope=auth_error.status == 403)
        return JSONResponse(result, status_code=200)
    if auth_error is not None:
        raise auth_error

    version, header_error = validate_headers(payload, request.headers)
    if header_error:
        return JSONResponse(header_error[0], header_error[1])
    try:
        value, status = await run_in_threadpool(dispatch, service, principal, payload, version)
    except GatewayError as exc:
        if (exc.status not in {401, 403} or not
                (isinstance(payload, dict) and payload.get("method") == "tools/call" and required_scope)):
            raise
        identifier = normalize_jsonrpc_identifier(payload.get("id"))
        value, status = (_oauth_tool_auth_error(
            identifier, settings.public_url, required_scope,
            insufficient_scope=exc.status == 403), 200)
    return Response(status_code=status) if value is None else JSONResponse(value, status)
