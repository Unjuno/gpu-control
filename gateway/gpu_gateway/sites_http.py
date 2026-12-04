"""HTTP adapter for signed Sites-to-Gateway tool delegation."""
from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from .errors import GatewayError
from .experiment_api import invoke as invoke_experiment
from .sites_delegation import (
    consume_submit_authorization,
    principal_for,
    verify_and_claim,
)


def create_sites_router(settings, service, *, ready, inputs) -> APIRouter:
    router = APIRouter()

    @router.post("/internal/sites/v1/tools/{name}")
    async def invoke_from_sites(request: Request, name: str):
        """Authenticate a Sites request and invoke its canonical Gateway tool.

        Forwarded identity headers are ignored. The signed envelope and exact
        request bytes are verified and replay-claimed before tool dispatch.
        """
        ready()
        signed_body, payload = await inputs.raw_json_body(request)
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
        return await run_in_threadpool(
            invoke_experiment, service, principal, name, arguments,
        )

    return router
