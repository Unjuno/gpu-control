from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select, update

from artifact_test_support import create_artifact_probe_directory, fake_dedicated_filesystem
from experiment_api_test_support import REPOSITORY, SOURCE_SHA
from gpu_gateway.workload_registry import Workload
from gpu_gateway.experiment_api import _cursor_encode, invoke
from gpu_gateway.protocol import dispatch
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.service import GatewayError, Prepare
from gpu_gateway.run_schema import control, runs
from gpu_gateway.worker import Worker


def test_owner_bound_cursor_encoding_remains_byte_compatible():
    assert _cursor_encode(owner="owner:123", created_at=1796311200, run_id="run-abc") == (
        "eyJjcmVhdGVkX2F0IjoxNzk2MzExMjAwLCJpZCI6InJ1bi1hYmMiLCJvd25lciI6Im93"
        "bmVyOjEyMyJ9"
    )


def test_prepare_blocks_unregistered_or_unsafe_backend_without_creating_run(system):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )
    args = {"repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "cpu",
            "parameters": {}, "max_cost_usd": "0.00", "requires_gpu": False,
            "idempotency_key": "cpu-plan-0001"}
    result = invoke(system.service, system.owner, "experiment_prepare", args)
    assert result["blocking_reason"] == "POLICY_DISABLED"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(runs.c.id)).first() is None


def test_prepare_rechecks_artifact_storage_headroom_before_creating_run(system, tmp_path, monkeypatch):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )
    system.service.registry = {"local_cpu": ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)}
    policy = {"version": "local-cpu-v1", "enabled": True,
              "valid_until": int(system.clock()) + 60, "workloads": ["cpu"],
              "max_runtime_seconds": 30, "max_cost_usd": "0.00",
              "allowed_profiles": ["smoke"]}
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(policy))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    artifact_root = tmp_path / "artifacts"
    artifact_root.mkdir()
    create_artifact_probe_directory(artifact_root)
    system.service.settings = replace(system.settings, artifact_dir=str(artifact_root),
                                      artifact_min_free_bytes=10 * 1024 * 1024)
    fake_dedicated_filesystem(monkeypatch, artifact_root)
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", lambda _: SimpleNamespace(
        f_bavail=8, f_frsize=1024 * 1024))
    args = {"repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "cpu",
            "parameters": {}, "runtime_seconds": 20, "max_cost_usd": "0.00", "requires_gpu": False,
            "idempotency_key": "cpu-storage-0001"}
    result = invoke(system.service, system.owner, "experiment_prepare", args)
    assert result["blocking_reason"] == "ARTIFACT_STORAGE_UNAVAILABLE"
    assert result["machine_state"]["artifact_storage"]["reason"] == "below_minimum_free_bytes"
    assert result["machine_state"]["artifact_storage"]["free_bytes"] == 8 * 1024 * 1024
    assert result["machine_state"]["artifact_storage"]["minimum_free_bytes"] == 10 * 1024 * 1024
    with system.store.engine.connect() as connection:
        assert connection.execute(select(runs.c.id)).first() is None


def test_prepare_persists_distinct_operator_local_authorization(tmp_path, monkeypatch, system):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", max_runtime_seconds=30,
        execution_profile="smoke", image_digest="sha256:" + "d" * 64,
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )
    system.service.registry = {"local_cpu": ProviderRegistration("local_cpu", "local_cpu", lambda _: True, lambda _: None)}
    local_policy = {"version": "local-cpu-v1", "enabled": True,
                    "valid_until": int(system.clock()) + 60, "workloads": ["cpu"],
                    "max_runtime_seconds": 30, "max_cost_usd": "0.00",
                    "allowed_profiles": ["smoke"]}
    policy_path = tmp_path / "local-policy.json"
    policy_path.write_text(json.dumps(local_policy))
    artifact_root = tmp_path / "artifacts"
    artifact_root.mkdir()
    create_artifact_probe_directory(artifact_root)
    fake_dedicated_filesystem(monkeypatch, artifact_root)
    system.service.settings = replace(system.settings, artifact_dir=str(artifact_root))
    monkeypatch.setenv("GATEWAY_LOCAL_CPU_POLICY_FILE", str(policy_path))
    args = {"repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "cpu",
            "runtime_seconds": 20, "max_cost_usd": "0.00", "requires_gpu": False,
            "idempotency_key": "canonical-local-0001"}
    first = invoke(system.service, system.owner, "experiment_prepare", args)
    again = invoke(system.service, system.owner, "experiment_prepare", args)
    state = first["machine_state"]
    assert first["status"] == "ok"
    assert state["state"] == "authorized"
    assert state["run_id"] == again["machine_state"]["run_id"]
    stored = system.store.read(state["run_id"])
    assert stored["admission"]["mode"] == "local_policy"
    assert stored["approval_id"] == ""


def test_prepare_requires_exact_operator_source_and_device_policy(system):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )
    base = {"repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "cpu",
            "max_cost_usd": "0.00", "idempotency_key": "cpu-plan-0002"}
    assert invoke(system.service, system.owner, "experiment_prepare", {**base, "commit": "b" * 40})["blocking_reason"] == "SOURCE_IDENTITY_MISMATCH"
    assert invoke(system.service, system.owner, "experiment_prepare", {**base, "requires_gpu": True})["blocking_reason"] == "DEVICE_REQUIREMENT_MISMATCH"


def test_submit_requires_exact_fingerprint_and_owner_scope(system):
    prepared = system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key="canonical-run-0001"))
    with pytest.raises(GatewayError, match="fingerprint"):
        invoke(system.service, system.owner, "experiment_submit", {"run_id": prepared["id"], "plan_fingerprint": "0" * 64})
    other = replace(system.owner, owner="other")
    with pytest.raises(GatewayError) as error:
        invoke(system.service, other, "experiment_status", {"run_id": prepared["id"]})
    assert error.value.status == 404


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


def test_omitted_oversized_result_is_not_reported_as_retrieved(system):
    prepared = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="oversized-result-read-0001"))
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared["id"]).values(
            state="succeeded",
            result={"result_omitted": True, "reason": "result_size_limit"},
        ))

    status = invoke(system.service, system.owner, "experiment_status", {"run_id": prepared["id"]})
    assert status["status"] == "ok"
    assert status["machine_state"]["state"] == "succeeded"
    assert status["machine_state"]["result_omitted"] is True
    assert status["machine_state"]["error_code"] == "result_size_limit"
    assert "サイズ上限" in status["human_summary"]

    read = invoke(system.service, system.owner, "experiment_result", {"run_id": prepared["id"]})
    assert read["status"] == "blocked"
    assert read["blocking_reason"] == "RESULT_OMITTED"
    assert read["machine_state"]["state"] == "succeeded"
    assert read["machine_state"]["result"] is None
    assert read["machine_state"]["result_omitted"] is True


def test_gpu_required_workload_cannot_fall_back_to_cpu(system):
    system.service.workloads["gpu"] = Workload(
        provider="modal", image_id="im-fixed", argv=("python", "run.py"),
        source_revision="fixed", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=True, max_cost_usd="0.01",
        parameter_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )
    result = invoke(system.service, system.owner, "experiment_prepare", {
        "repository": REPOSITORY, "commit": SOURCE_SHA, "workload": "gpu",
        "max_cost_usd": "0.00", "requires_gpu": True, "idempotency_key": "gpu-plan-0001",
    })
    assert result["blocking_reason"] == "WORKLOAD_REQUIREMENTS_INCOMPLETE"
    assert result["machine_state"]["requires_gpu"] is True
    assert result["machine_state"]["provider"] == "modal"
    with system.store.engine.connect() as connection:
        assert connection.execute(select(runs.c.id)).first() is None


def test_local_cpu_workload_requires_operator_image_digest_and_profile():
    with pytest.raises(ValueError, match="image_digest"):
        Workload(provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
                 requires_gpu=False, execution_profile="smoke")
    workload = Workload(provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
                        requires_gpu=False, execution_profile="smoke",
                        image_digest="sha256:" + "d" * 64)
    assert workload.image_digest == "sha256:" + "d" * 64
    with pytest.raises(ValueError, match="must not require a GPU"):
        Workload(provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
                 requires_gpu=True, execution_profile="smoke", image_digest="sha256:" + "d" * 64)


def test_result_never_calls_simulation_a_real_success(system):
    prepared = system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key="canonical-run-0002"))
    system.service.approve(system.browser, prepared["id"], prepared["fingerprint"])
    queued = system.service.submit(system.owner, prepared["id"])
    from gpu_gateway.backends import DemoBackend
    from gpu_gateway.worker import Worker
    Worker(system.store, system.settings, {"demo": DemoBackend()}, system.clock).tick()
    system.clock.advance(2)
    Worker(system.store, system.settings, {"demo": DemoBackend()}, system.clock).tick()
    result = invoke(system.service, system.owner, "experiment_result", {"run_id": queued["id"]})
    assert result["status"] == "blocked"
    assert result["blocking_reason"] == "SIMULATION_RESULT"
    assert result["machine_state"]["result"]["simulation"] is True


def test_list_cursor_is_owner_bound_and_filters_are_applied(system):
    for key in ("cursor-test-0001", "cursor-test-0002"):
        system.service.prepare(system.owner, Prepare(workload="demo", idempotency_key=key))
    first = invoke(system.service, system.owner, "experiment_list", {"limit": 1})
    assert first["machine_state"]["count"] == 1
    assert first["next_cursor"]
    second = invoke(system.service, system.owner, "experiment_list", {"limit": 1, "cursor": first["next_cursor"]})
    assert second["experiments"][0]["run_id"] != first["experiments"][0]["run_id"]
    with pytest.raises(GatewayError, match="cursor"):
        invoke(system.service, replace(system.owner, owner="other"), "experiment_list", {"limit": 1, "cursor": first["next_cursor"]})


def test_canonical_experiment_list_reads_heartbeat_without_legacy_list_rescan(system, monkeypatch):
    worker_seen_at = int(system.clock()) - 11
    with system.store.transaction() as connection:
        connection.execute(update(control).where(control.c.id == 1).values(
            worker_seen_at=worker_seen_at))

    def fail_if_legacy_list_is_used(_principal):
        raise AssertionError("canonical experiment_list must not rescan legacy list rows")

    monkeypatch.setattr(system.service, "list", fail_if_legacy_list_is_used)
    result = invoke(system.service, system.owner, "experiment_list", {})
    assert result["worker_last_seen_at"] == worker_seen_at


def test_protocol_routes_canonical_calls_and_returns_structured_envelope(system):
    response, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "experiment_capabilities", "arguments": {}},
    })
    assert status == 200
    result = response["result"]["structuredContent"]
    assert result["schema_version"] == 2
    assert result["blocking_reason"] == "NO_QUEUEABLE_RESOURCE"
