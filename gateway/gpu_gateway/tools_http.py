"""HTTP routes used by the Gateway's authenticated browser console."""
from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from .auth import Auth
from .errors import GatewayError
from .protocol import tools


def create_tools_router(service, auth: Auth | None, *, ready, inputs) -> APIRouter:
    router = APIRouter()

    @router.get("/api/tools")
    def get_tools(request: Request):
        ready()
        return {"tools": tools(auth.authenticate(request))}

    @router.post("/api/tools/{name}")
    async def invoke(request: Request, name: str):
        ready()
        principal = await run_in_threadpool(auth.authenticate, request, mutation=True)
        arguments = await inputs.json_body(request)
        if not isinstance(arguments, dict):
            raise GatewayError("invalid_arguments", "An argument object is required")
        return await run_in_threadpool(service.invoke, principal, name, arguments)

    @router.post("/api/approvals/{run_id}")
    async def approve(request: Request, run_id: str):
        ready()
        principal = await run_in_threadpool(
            auth.authenticate, request, mutation=True, browser_only=True)
        arguments = await inputs.json_body(request)
        if not isinstance(arguments, dict) or set(arguments) != {"fingerprint"}:
            raise GatewayError("invalid_arguments", "Provide only the exact plan fingerprint")
        return await run_in_threadpool(
            service.approve, principal, run_id, arguments["fingerprint"])

    return router
