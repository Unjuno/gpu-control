from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from sqlalchemy import update

from gpu_gateway.workload_config import Workload
from gpu_gateway.errors import GatewayError as SharedGatewayError
from gpu_gateway.service import GatewayError, Prepare, Principal
from gpu_gateway.store import runs
from service_test_support import prepare, slots


def test_service_keeps_the_shared_gateway_error_import_compatible():
    assert GatewayError is SharedGatewayError


def test_prepare_deduplicates_and_rejects_different_inputs(system):
    a = prepare(system); b = prepare(system)
    assert a["id"] == b["id"]
    with pytest.raises(GatewayError, match="new idempotency key"):
        system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key="test-request-1", runtime_seconds=10))


def test_parallel_prepare_is_one_row(system):
    with ThreadPoolExecutor(max_workers=10) as pool:
        ids = list(pool.map(lambda _: prepare(system)["id"], range(20)))
    assert len(set(ids)) == 1


def test_explicit_browser_approval_and_fingerprint(system):
    run = prepare(system)
    with pytest.raises(GatewayError, match="approval"):
        system.service.submit(system.owner, run["id"])
    with pytest.raises(GatewayError, match="Web UI"):
        system.service.approve(system.owner, run["id"], run["fingerprint"])
    with pytest.raises(GatewayError, match="exact plan"):
        system.service.approve(system.browser, run["id"], "wrong")
    system.service.approve(system.browser, run["id"], run["fingerprint"])
    system.clock.advance(901)
    with pytest.raises(GatewayError, match="approval"):
        system.service.submit(system.owner, run["id"])


def test_ownership_and_scopes(system):
    run = prepare(system)
    other = replace(system.owner, owner="someone-else")
    for operation in (system.service.get, system.service.submit, system.service.cancel):
        with pytest.raises(GatewayError) as e:
            operation(other, run["id"])
        assert e.value.status == 404
    with pytest.raises(GatewayError) as e:
        system.service.prepare(replace(system.owner, scopes=frozenset({"experiments:read"})), Prepare(workload="demo", idempotency_key="abcdefghi"))
    assert e.value.status == 403


def test_parallel_submit_consumes_one_slot(system):
    run = prepare(system)
    system.service.approve(system.browser, run["id"], run["fingerprint"])
    with ThreadPoolExecutor(max_workers=10) as pool:
        ids = list(pool.map(lambda _: system.service.submit(system.owner, run["id"])["id"], range(20)))
    assert len(set(ids)) == 1
    assert slots(system) == 1
    other = prepare(system, "another-request")
    system.service.approve(system.browser, other["id"], other["fingerprint"])
    with pytest.raises(GatewayError, match="in flight"):
        system.service.submit(system.owner, other["id"])
    assert slots(system) == 1


@pytest.mark.parametrize("kwargs", [{"runtime_seconds": 601}, {"max_cost_usd": "0"}, {"max_cost_usd": "2"}, {"parameters": {"command": "unexpected"}}])
def test_workload_limits(system, kwargs):
    with pytest.raises(GatewayError):
        system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key="limit-check", **kwargs))


def test_current_all_in_quote_required(system):
    system.service.workloads["gpu"] = Workload(provider="modal", image_id="im-fixed", argv=("python", "experiment.py"), source_revision="fixed-revision")
    with pytest.raises(GatewayError, match="current all-in"):
        system.service.prepare(system.owner, Prepare(workload="gpu", idempotency_key="quote-check"))
