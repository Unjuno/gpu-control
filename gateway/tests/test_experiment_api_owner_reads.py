from dataclasses import replace
import base64

import pytest
from sqlalchemy import update

from gpu_gateway.experiment_api import invoke
from gpu_gateway.experiment_list import decode_cursor
from gpu_gateway.service import GatewayError, Prepare
from gpu_gateway.store import runs


def test_pending_result_does_not_claim_success_and_cancel_is_owner_scoped(system):
    prepared = system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key="canonical-run-0003"))
    result = invoke(system.service, system.owner, "experiment_result", {"run_id": prepared["id"]})
    assert result["status"] == "pending"
    assert "result" not in result["machine_state"]
    assert result["next_allowed_actions"] == ["experiment_status"]
    other = replace(system.owner, owner="other")
    with pytest.raises(GatewayError) as error:
        invoke(system.service, other, "experiment_cancel", {"run_id": prepared["id"]})
    assert error.value.status == 404


def test_owner_isolation_for_status_result_list_and_cancel(system):
    prepared = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="owner-isolation-ops-0001"))
    other = replace(system.owner, owner="different-owner")

    for tool in ("experiment_status", "experiment_result", "experiment_cancel"):
        with pytest.raises(GatewayError) as error:
            invoke(system.service, other, tool, {"run_id": prepared["id"]})
        assert error.value.status == 404

    listing = invoke(system.service, other, "experiment_list", {})
    assert listing["experiments"] == []
    assert listing["machine_state"]["count"] == 0


def test_last_backend_observation_is_owner_scoped_in_status_and_lists(system):
    prepared = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="last-backend-observation-0001"))
    observed_at = int(system.clock()) - 17
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared["id"]).values(
            last_observed_at=observed_at, state="submit_unknown"))

    status = invoke(system.service, system.owner, "experiment_status", {"run_id": prepared["id"]})
    assert status["machine_state"]["last_observed_at"] == observed_at
    pending_result = invoke(system.service, system.owner, "experiment_result",
                            {"run_id": prepared["id"]})
    assert pending_result["machine_state"]["last_observed_at"] == observed_at
    listed = invoke(system.service, system.owner, "experiment_list", {})
    assert listed["experiments"][0]["last_observed_at"] == observed_at
    assert system.service.get(system.owner, prepared["id"])["last_observed_at"] == observed_at
    other = replace(system.owner, owner="other")
    with pytest.raises(GatewayError) as error:
        invoke(system.service, other, "experiment_status", {"run_id": prepared["id"]})
    assert error.value.status == 404


def test_status_returns_only_bounded_tail_of_owned_result_logs(system):
    prepared = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="bounded-status-logs-0001"))
    raw_logs = "x" * 5000
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared["id"]).values(
            state="succeeded", result={"logs": raw_logs}))

    status = invoke(system.service, system.owner, "experiment_status", {"run_id": prepared["id"]})
    assert status["machine_state"]["logs"] == raw_logs[-4096:]
    assert status["machine_state"]["logs_truncated"] is True
    other = replace(system.owner, owner="other")
    with pytest.raises(GatewayError) as error:
        invoke(system.service, other, "experiment_status", {"run_id": prepared["id"]})
    assert error.value.status == 404


def test_list_cursor_is_owner_bound_and_filters_are_applied(system):
    for key in ("cursor-test-0001", "cursor-test-0002"):
        system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key=key))
    first = invoke(system.service, system.owner, "experiment_list", {"limit": 1})
    assert first["machine_state"]["count"] == 1
    assert first["next_cursor"]
    assert first["next_allowed_actions"] == ["experiment_list"]
    second = invoke(
        system.service, system.owner, "experiment_list",
        {"limit": 1, "cursor": first["next_cursor"]},
    )
    assert second["experiments"][0]["run_id"] != first["experiments"][0]["run_id"]
    assert second["next_cursor"] is None
    assert second["next_allowed_actions"] == []
    with pytest.raises(GatewayError, match="cursor"):
        invoke(
            system.service, replace(system.owner, owner="other"),
            "experiment_list", {"limit": 1, "cursor": first["next_cursor"]},
        )


def test_paginated_experiment_list_reads_heartbeat_without_loading_legacy_list(system, monkeypatch):
    system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="heartbeat-read-model-0001"))
    expected = system.service.list(system.owner)["worker_last_seen_at"]

    def unexpected_legacy_list(_principal):
        raise AssertionError("paginated list must not load the legacy 50-run projection")

    monkeypatch.setattr(system.service, "list", unexpected_legacy_list)
    response = invoke(system.service, system.owner, "experiment_list", {})

    assert response["worker_last_seen_at"] == expected
    assert response["machine_state"]["count"] == 1


def test_cursor_decoder_rejects_duplicate_json_keys():
    raw = b'{"owner":"owner","owner":"owner","created_at":1,"id":"run-1"}'
    cursor = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    with pytest.raises(GatewayError, match="cursor"):
        decode_cursor(cursor, "owner")
