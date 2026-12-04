from dataclasses import replace
from types import SimpleNamespace

import pytest
from sqlalchemy import delete

from experiment_api_test_support import (
    REPOSITORY,
    SOURCE_SHA,
)
from dedicated_filesystem_test_support import (
    create_artifact_probe_directory,
    fake_dedicated_artifact_filesystem,
)
from gpu_gateway.workload_config import Workload
from gpu_gateway.experiment_api import invoke
from gpu_gateway.registry import ProviderRegistration
from gpu_gateway.store import control


def test_capabilities_block_artifact_producing_cpu_without_available_storage(system):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    state = result["machine_state"]
    cpu = next(resource for resource in state["resources"] if resource["workload"] == "cpu")
    assert state["artifact_storage"]["reason"] == "not_configured"
    assert cpu["submission_available"] is False
    assert cpu["provider_availability"] == "UNAVAILABLE"
    assert "ARTIFACT_STORAGE_UNAVAILABLE" in cpu["blocking_reasons"]
    assert cpu["quota_status"] == "LOCAL_CAPACITY_UNVERIFIED"


def test_capabilities_block_when_artifact_headroom_is_below_configured_floor(system, tmp_path, monkeypatch):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    root = tmp_path / "artifacts"
    root.mkdir()
    create_artifact_probe_directory(root)
    system.service.settings = replace(system.settings, artifact_dir=str(root),
                                      artifact_min_free_bytes=10 * 1024 * 1024)
    fake_dedicated_artifact_filesystem(monkeypatch, root)
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", lambda _: SimpleNamespace(
        f_bavail=8, f_frsize=1024 * 1024))
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    state = result["machine_state"]
    cpu = next(resource for resource in state["resources"] if resource["workload"] == "cpu")
    assert state["artifact_storage"]["reason"] == "below_minimum_free_bytes"
    assert state["artifact_storage"]["minimum_free_bytes"] == 10 * 1024 * 1024
    assert "ARTIFACT_STORAGE_UNAVAILABLE" in cpu["blocking_reasons"]


def test_capabilities_fail_closed_when_artifact_capacity_query_raises(system, tmp_path, monkeypatch):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    root = tmp_path / "artifacts"
    root.mkdir()
    create_artifact_probe_directory(root)
    fake_dedicated_artifact_filesystem(monkeypatch, root)

    def capacity_failure(_path):
        raise OSError("simulated statvfs failure")

    system.service.settings = replace(system.settings, artifact_dir=str(root))
    monkeypatch.setattr("gpu_gateway.artifacts.os.statvfs", capacity_failure)
    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    cpu = next(resource for resource in result["machine_state"]["resources"]
               if resource["workload"] == "cpu")
    assert result["status"] == "blocked"
    assert result["machine_state"]["artifact_storage"]["reason"] == "unavailable"
    assert cpu["submission_available"] is False
    assert cpu["provider_availability"] == "UNAVAILABLE"
    assert "ARTIFACT_STORAGE_UNAVAILABLE" in cpu["blocking_reasons"]
    assert cpu["quota_status"] == "LOCAL_CAPACITY_UNVERIFIED"


@pytest.mark.parametrize("failure", ["connection", "missing_control_row"])
def test_capabilities_fail_closed_when_control_store_is_unavailable(system, monkeypatch, failure):
    system.service.workloads["cpu"] = Workload(
        provider="local_cpu", source_repository=REPOSITORY, source_sha=SOURCE_SHA,
        requires_gpu=False, max_cost_usd="0.01", execution_profile="smoke",
        image_digest="sha256:" + "d" * 64,
    )
    system.service.registry["local_cpu"] = ProviderRegistration(
        "local_cpu", "local_worker_container", lambda _: True, lambda _: None,
    )
    if failure == "connection":
        def unavailable():
            raise OSError("simulated control-store outage")
        monkeypatch.setattr(system.store.engine, "connect", unavailable)
    else:
        with system.store.transaction() as connection:
            connection.execute(delete(control).where(control.c.id == 1))

    result = invoke(system.service, system.owner, "experiment_capabilities", {})
    state = result["machine_state"]
    cpu = next(resource for resource in state["resources"] if resource["workload"] == "cpu")
    assert state["control_store"] == {"available": False}
    assert cpu["submission_available"] is False
    assert "CONTROL_STORE_UNAVAILABLE" in cpu["blocking_reasons"]
