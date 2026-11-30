"""Guard and exercise the legacy Gateway workload registry configuration owner."""
import ast
import json
from pathlib import Path

from gpu_gateway.config import load_workloads, workload_registry_source


GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"
REGISTRY_SETTINGS = {"GATEWAY_WORKLOADS_JSON", "GATEWAY_WORKLOADS_FILE"}


def _environment_reads(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    reads = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get" and node.args
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value in REGISTRY_SETTINGS):
            reads.add(node.args[0].value)
        if (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                and node.slice.value in REGISTRY_SETTINGS):
            reads.add(node.slice.value)
    return reads


def test_workload_registry_environment_is_read_only_by_config_owner():
    observed = {setting: [] for setting in REGISTRY_SETTINGS}
    for path in GATEWAY_ROOT.rglob("*.py"):
        for setting in _environment_reads(path):
            observed[setting].append(path.name)
    assert observed == {setting: ["config.py"] for setting in REGISTRY_SETTINGS}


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
