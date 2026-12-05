"""Shared helpers for Gateway service and worker lifecycle contracts."""

from sqlalchemy import select

from gpu_gateway.service import Prepare
from gpu_gateway.store import control


def prepare(system, key="test-request-1"):
    return system.service.prepare(
        system.owner,
        Prepare(workload="demo", idempotency_key=key),
    )


def queue(system, key="test-request-1"):
    run = prepare(system, key)
    system.service.approve(system.browser, run["id"], run["fingerprint"])
    return system.service.submit(system.owner, run["id"])


def slots(system):
    with system.store.engine.connect() as connection:
        return connection.execute(select(control.c.active_count)).scalar_one()
