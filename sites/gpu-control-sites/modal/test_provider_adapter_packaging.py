"""Provider adapter source/package boundaries owned by the packaging contract."""
from __future__ import annotations

import ast
from pathlib import Path

ADAPTER = Path(__file__).with_name("provider_adapter.py")


def test_adapter_packages_sites_owned_provider_runtime() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert "PROVIDER_MODULES" not in source
    assert "PROVIDER_MODULE_ROOT" not in source
    assert "gateway/gpu_gateway" not in source
    assert 'remote_path="/root/gateway"' not in source
    assert 'from provider_runtime.settings import ProviderSettings' in source
    assert '.add_local_dir(str(MODAL_ROOT), remote_path="/root/site-modal", copy=True)' in source
    assert "WORKLOAD_ROOT" not in source
    assert 'from workload_registry import WORKLOADS' in source
    assert (ADAPTER.with_name("workload_registry.py")).is_file()
    assert not ADAPTER.with_name("provider_lifecycle_contract.py").exists()
    core = ADAPTER.with_name("provider_adapter_core.py").read_text(encoding="utf-8")
    observation = ADAPTER.with_name("provider_adapter_observation.py").read_text(encoding="utf-8")
    assert "from provider_runtime.provider_lifecycle_contract import" in observation
    registry = (ADAPTER.parents[1] / "workloads" / "registry.json").read_text(encoding="utf-8")
    assert "orbitune-zero-gpu-eval-v1" in registry
    runtime = ADAPTER.with_name("provider_runtime")
    assert (runtime / "workloads" / "orbitune-kaggle-100" / "train.py").is_file()
    assert (runtime / "workloads" / "orbitune-zero-gpu-eval" / "app.py").is_file()
    map_app = ADAPTER.with_name("map_training_app.py").read_text(encoding="utf-8")
    assert '"map_training_job", "map_checkpoint", "map_training_label_contract"' in map_app
    assert '"provider_runtime.lowercase_hex"' in map_app
    assert '"map_training_configuration", "map_training_identity", "provider_runtime.git_commit"' in map_app


def test_gateway_ci_runs_separate_adapter_contract_and_behavior_suites() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    workflow = (repository_root / ".github" / "workflows" / "gateway-ci.yml").read_text(
        encoding="utf-8")
    section = workflow.split(
        "      - name: Sites-owned provider runtime and compatibility contracts\n", 1
    )[1].split("      - name:", 1)[0]
    assert "test_provider_adapter_contracts.py" in section
    assert "test_provider_adapter_core.py" in section
    assert "test_provider_adapter_runpod.py" in section
    assert "test_architecture_graph.py" in section
    assert "test_provider_adapter_architecture.py" in section
    assert "test_provider_adapter_wiring.py" in section


def test_packaged_modules_do_not_import_gateway_services_or_databases() -> None:
    module_root = ADAPTER.with_name("provider_runtime")
    forbidden = {
        "api", "auth", "database", "local_oauth", "migrations", "service",
        "store", "worker",
    }
    modules = sorted(module_root.glob("*.py"))
    assert modules, "The packaged provider runtime must contain Python modules"
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.rsplit(".", 1)[-1])
            elif isinstance(node, ast.Import):
                imported.update(alias.name.rsplit(".", 1)[-1] for alias in node.names)
        assert imported.isdisjoint(forbidden), f"{path.name} imports a legacy service module"


def test_legacy_gateway_compatibility_uses_a_private_fixed_package() -> None:
    repository_root = ADAPTER.parents[3]
    helper = (repository_root / "gateway" / "gpu_gateway" / "_sites_provider_runtime.py").read_text(
        encoding="utf-8",
    )
    assert "sys.path.insert" not in helper
    assert '_PACKAGE = "gpu_gateway._provider_runtime"' in helper
    for dockerfile in ("Dockerfile", "Dockerfile.worker"):
        source = (repository_root / "gateway" / dockerfile).read_text(encoding="utf-8")
        assert "COPY sites/gpu-control-sites/modal/provider_runtime ./provider_runtime" in source
