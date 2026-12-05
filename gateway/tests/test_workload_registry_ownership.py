"""Gateway workload registry and scope ownership contracts."""
import ast
import json
from pathlib import Path

import pytest

from configuration_environment_test_support import (
    LOCAL_CPU_POLICY_PATH,
    REGISTRY_SETTINGS,
    _environment_reads,
)
from gpu_gateway.workload_config import load_workloads, workload_registry_source
from gpu_gateway.scopes import (
    EXPERIMENTS_CANCEL,
    EXPERIMENTS_READ,
    EXPERIMENTS_RUN,
    GATEWAY_SCOPES,
    LOCAL_OAUTH_SCOPES,
    OFFLINE_ACCESS,
)

GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"


def test_workload_model_and_registry_have_one_module_owner():
    import gpu_gateway.config as settings_config
    import gpu_gateway.workload_config as workload_config

    assert not hasattr(settings_config, "Workload")
    assert not hasattr(settings_config, "WorkloadRegistrySource")
    assert not hasattr(settings_config, "load_workloads")
    assert workload_config.Workload.__module__ == "gpu_gateway.workload_config"
    assert workload_config.WorkloadRegistrySource.__module__ == "gpu_gateway.workload_config"
    assert workload_config.load_workloads.__module__ == "gpu_gateway.workload_config"


def test_gateway_oauth_scope_identifiers_have_one_owner():
    expected = {EXPERIMENTS_READ, EXPERIMENTS_RUN, EXPERIMENTS_CANCEL, OFFLINE_ACCESS}
    found = {}
    for path in GATEWAY_ROOT.rglob("*.py"):
        if path.name == "scopes.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in expected:
                found.setdefault(node.value, set()).add(path)

    assert found == {}
    assert len(GATEWAY_SCOPES) == len(set(GATEWAY_SCOPES)) == 3
    assert LOCAL_OAUTH_SCOPES == (*GATEWAY_SCOPES, OFFLINE_ACCESS)


def test_workload_registry_environment_is_read_only_by_workload_config_owner():
    observed = {setting: [] for setting in REGISTRY_SETTINGS}
    for path in GATEWAY_ROOT.rglob("*.py"):
        for setting in _environment_reads(path, REGISTRY_SETTINGS):
            observed[setting].append(path.name)
    assert observed == {setting: ["workload_config.py"] for setting in REGISTRY_SETTINGS}


def test_local_cpu_policy_path_is_owned_by_admission():
    observed = []
    for path in GATEWAY_ROOT.rglob("*.py"):
        if LOCAL_CPU_POLICY_PATH in _environment_reads(path, {LOCAL_CPU_POLICY_PATH}):
            observed.append(path.name)
    assert observed == ["admission.py"]


def test_registry_source_snapshot_preserves_inline_precedence_and_legacy_default(tmp_path):
    inline = json.dumps({"inline": {"provider": "demo"}})
    source = workload_registry_source({
        "GATEWAY_WORKLOADS_JSON": inline,
        "GATEWAY_WORKLOADS_FILE": str(tmp_path / "missing.json"),
    })
    assert source.configured is True
    assert set(load_workloads(source)) == {"inline"}

    unconfigured = workload_registry_source({})
    assert unconfigured.configured is False
    assert set(load_workloads(unconfigured)) == {"demo"}


def test_registry_source_snapshot_loads_operator_file(tmp_path):
    registry_file = tmp_path / "workloads.json"
    registry_file.write_text(json.dumps({"from-file": {"provider": "demo"}}), encoding="utf-8")
    source = workload_registry_source({"GATEWAY_WORKLOADS_FILE": str(registry_file)})
    assert source.configured is True
    assert set(load_workloads(source)) == {"from-file"}


def test_workload_registry_rejects_duplicate_json_fields():
    source = workload_registry_source({
        "GATEWAY_WORKLOADS_JSON": '{"demo":{"provider":"demo"},"demo":{"provider":"demo"}}'
    })
    with pytest.raises(ValueError, match="duplicate field: demo"):
        load_workloads(source)
