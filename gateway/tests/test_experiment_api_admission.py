from dataclasses import replace
from decimal import Decimal
import json

import pytest
from sqlalchemy import select, update

from experiment_api_test_support import (
    REPOSITORY,
    SOURCE_SHA,
    _seed_bound_gpu_candidate,
    _write_bound_gpu_candidate,
)
from gpu_gateway.contracts import PlanV2, plan_fingerprint
from gpu_gateway.experiment_api import invoke
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.service import GatewayError, Principal, digest
from gpu_gateway.run_schema import control, runs


def test_gpu_prepare_binds_exact_selected_candidate_and_submit_rejects_changed_evidence(system):
    _, evidence, private_pem, key_id, expires_at = _seed_bound_gpu_candidate(system)
    arguments = {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "bound-gpu-submit-0001",
    }
    prepared = invoke(system.service, system.owner, "experiment_prepare", arguments)
    assert prepared["status"] == "pending"
    assert prepared["blocking_reason"] == "APPROVAL_REQUIRED"
    run_id = prepared["machine_state"]["run_id"]
    run = system.service.get(system.owner, run_id)
    plan = PlanV2.model_validate_json(json.dumps(run["plan"], allow_nan=False))
    assert plan.selection_binding is not None
    assert plan.selection_binding.provider == evidence.provider
    assert plan.selection_binding.resource_id == evidence.resource_id
    assert plan.selection_binding.evidence_fingerprint == evidence.fingerprint()
    assert run["fingerprint"] == plan_fingerprint(plan)

    browser = Principal(system.owner.owner, system.owner.scopes, browser=True)
    system.service.approve(browser, run_id, run["fingerprint"])
    changed = replace(evidence, max_cpu_cores=Decimal("9"))
    _write_bound_gpu_candidate(system, changed, private_pem, key_id, version=2,
                               observed_at=int(system.clock()), expires_at=expires_at)
    with pytest.raises(GatewayError, match="exact approved GPU resource") as error:
        system.service.submit(system.owner, run_id)
    assert error.value.code == "provider_evidence_stale"
    assert system.store.read(run_id)["state"] == "approved"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_gpu_prepare_idempotent_replay_returns_existing_run_after_evidence_expires(system):
    _seed_bound_gpu_candidate(system)
    arguments = {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "bound-gpu-replay-0001",
    }
    first = invoke(system.service, system.owner, "experiment_prepare", arguments)
    first_state = first["machine_state"]
    saved = system.service.get(system.owner, first_state["run_id"])
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == first_state["run_id"]).values(
            request_hash=digest({"plan": saved["plan"],
                                 "idempotency_key": arguments["idempotency_key"]}),
        ))

    system.clock.advance(121)
    replay = invoke(system.service, system.owner, "experiment_prepare", arguments)

    assert replay["machine_state"]["run_id"] == first_state["run_id"]
    assert replay["machine_state"]["plan_fingerprint"] == first_state["plan_fingerprint"]
    assert system.store.read(first_state["run_id"])["state"] == "awaiting_approval"
    with pytest.raises(GatewayError, match="different inputs") as error:
        invoke(system.service, system.owner, "experiment_prepare",
               arguments | {"runtime_seconds": 121})
    assert error.value.code == "idempotency_conflict"




def test_candidate_bound_plan_cannot_queue_through_unaccepted_backend(system):
    _seed_bound_gpu_candidate(system)
    prepared = invoke(system.service, system.owner, "experiment_prepare", {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "bound-gpu-gate-0001",
    })
    run_id = prepared["machine_state"]["run_id"]
    run = system.service.get(system.owner, run_id)
    browser = Principal(system.owner.owner, system.owner.scopes, browser=True)
    system.service.approve(browser, run_id, run["fingerprint"])
    with pytest.raises(GatewayError, match="candidate-bound execution acceptance") as error:
        system.service.submit(system.owner, run_id)
    assert error.value.code == "gpu_backend_unavailable"
    assert system.store.read(run_id)["state"] == "approved"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0


def test_paid_candidate_plan_requires_separate_registry_authorization(system):
    _seed_bound_gpu_candidate(system)
    prepared = invoke(system.service, system.owner, "experiment_prepare", {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "parameters": {}, "runtime_seconds": 120, "max_cost_usd": "0.10",
        "requires_gpu": True, "idempotency_key": "paid-gpu-separate-gate-001",
    })
    run_id = prepared["machine_state"]["run_id"]
    run = system.service.get(system.owner, run_id)
    system.service.registry["modal"] = ProviderRegistration(
        "modal", "modal_sandbox", lambda _: True, lambda _: None,
        supports_candidate_binding=True,
    )
    browser = Principal(system.owner.owner, system.owner.scopes, browser=True)
    system.service.approve(browser, run_id, run["fingerprint"])
    with pytest.raises(GatewayError) as error:
        system.service.submit(system.owner, run_id)
    assert error.value.code == "paid_authorization_required"
    assert system.store.read(run_id)["state"] == "approved"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(control.c.active_count)).scalar_one() == 0
