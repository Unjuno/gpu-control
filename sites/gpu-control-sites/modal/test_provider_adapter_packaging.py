"""Keep legacy Gateway services out of the deployed provider adapter image."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from provider_image_manifest import PROVIDER_IMAGE_FILES, ignore_provider_image_path, provider_source_root


ADAPTER = Path(__file__).with_name("provider_adapter.py")
PROVIDER_RUNTIME_MODULES = {
    "contracts.py",
    "huggingface_artifacts.py",
    "huggingface_space_backend.py",
    "kaggle_backend.py",
    "kaggle_bridge.py",
    "orbitune_workload.py",
    "settings.py",
}
CONFIG_ENV_OWNERS = {
    "OWNER_TRAINING_ADMISSION_ENABLED": "custom_training_plan.py",
    "MAP_TRAINING_SOURCE_SHA": "map_training_configuration.py",
    "MAP_TRAINING_MODAL_IMAGE_ID": "map_training_configuration.py",
    "MAP_TRAINING_IMAGE_DIGEST": "map_training_configuration.py",
    "MAP_TRAINING_RUNTIME_SECONDS": "map_training_configuration.py",
    "MAP_TRAINING_HOURLY_MICROUSD": "map_training_configuration.py",
    "MAP_TRAINING_QUOTE_EXPIRES_AT": "map_training_configuration.py",
}


def _os_environ_read(node: ast.AST) -> str | None:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
        target = node.func.value
        if (isinstance(target, ast.Attribute) and target.attr == "environ" and
                isinstance(target.value, ast.Name) and target.value.id == "os" and
                node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            return node.args[0].value
    if isinstance(node, ast.Subscript):
        target = node.value
        key = node.slice
        if (isinstance(target, ast.Attribute) and target.attr == "environ" and
                isinstance(target.value, ast.Name) and target.value.id == "os" and
                isinstance(key, ast.Constant) and isinstance(key.value, str)):
            return key.value
    return None


def _assert_config_owner_reads(path: str, tree: ast.AST) -> None:
    for node in ast.walk(tree):
        name = _os_environ_read(node)
        if name in CONFIG_ENV_OWNERS:
            assert path == CONFIG_ENV_OWNERS[name], (
                f"{name} is owned by {CONFIG_ENV_OWNERS[name]}, read found in {path}"
            )


def _modal_import_graph(modal_root: Path) -> dict[str, set[str]]:
    sources = [path for path in modal_root.glob("*.py") if not path.name.startswith("test_")]
    sources.extend(path for path in (modal_root / "provider_runtime").glob("*.py"))
    modules = {}
    for path in sources:
        relative = path.relative_to(modal_root).with_suffix("")
        name = ".".join(relative.parts).removesuffix(".__init__")
        modules[name] = path
    graph = {name: set() for name in modules}
    for name, path in modules.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                graph[name].update(alias.name for alias in node.names if alias.name in modules)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    package = name.rpartition(".")[0]
                    parts = package.split(".") if package else []
                    if node.level > 1:
                        parts = parts[:-(node.level - 1)]
                    base = ".".join([*parts, *(node.module.split(".") if node.module else [])])
                else:
                    base = node.module or ""
                if base in modules:
                    graph[name].add(base)
                else:
                    graph[name].update(
                        f"{base}.{alias.name}" for alias in node.names
                        if f"{base}.{alias.name}" in modules
                    )
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
                  isinstance(node.func.value, ast.Name) and node.func.value.id == "importlib" and
                  node.func.attr == "import_module" and node.args and
                  isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                imported = node.args[0].value
                if imported in modules:
                    graph[name].add(imported)
    return graph


def _assert_acyclic(graph: dict[str, set[str]]) -> None:
    visiting: list[str] = []
    visited: set[str] = set()

    def visit(name: str) -> None:
        if name in visiting:
            start = visiting.index(name)
            cycle = " -> ".join([*visiting[start:], name])
            raise AssertionError(f"Modal runtime import cycle: {cycle}")
        if name in visited:
            return
        visiting.append(name)
        for dependency in sorted(graph.get(name, ())):
            visit(dependency)
        visiting.pop()
        visited.add(name)

    for name in sorted(graph):
        visit(name)


def test_adapter_packages_sites_owned_provider_runtime() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert "PROVIDER_MODULES" not in source
    assert "PROVIDER_MODULE_ROOT" not in source
    assert "gateway/gpu_gateway" not in source
    assert 'remote_path="/root/gateway"' not in source
    assert 'from provider_runtime.settings import ProviderSettings' in source
    assert '.add_local_dir(str(MODAL_ROOT), remote_path="/root/site-modal", copy=True,' in source
    assert 'ignore=ignore_provider_image_path' in source
    assert "WORKLOAD_ROOT" not in source
    assert 'from workload_registry import WORKLOADS' in source
    assert (ADAPTER.with_name("workload_registry.py")).is_file()
    registry = (ADAPTER.parents[1] / "workloads" / "registry.json").read_text(encoding="utf-8")
    assert "orbitune-zero-gpu-eval-v1" in registry
    runtime = ADAPTER.with_name("provider_runtime")
    assert (runtime / "workloads" / "orbitune-kaggle-100" / "train.py").is_file()
    assert (runtime / "workloads" / "orbitune-zero-gpu-eval" / "app.py").is_file()


def test_packaged_modules_do_not_import_gateway_services_or_databases() -> None:
    module_root = ADAPTER.with_name("provider_runtime")
    forbidden = {
        "api", "auth", "database", "local_oauth", "migrations", "service",
        "store", "worker",
    }
    assert {path.name for path in module_root.glob("*.py")} >= PROVIDER_RUNTIME_MODULES
    for name in PROVIDER_RUNTIME_MODULES:
        tree = ast.parse((module_root / name).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.rsplit(".", 1)[-1])
            elif isinstance(node, ast.Import):
                imported.update(alias.name.rsplit(".", 1)[-1] for alias in node.names)
        assert imported.isdisjoint(forbidden), f"{name} imports a legacy service module"


def test_runtime_configuration_is_read_only_by_its_domain_owner() -> None:
    modal_root = ADAPTER.parent
    for path in modal_root.glob("*.py"):
        if path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        _assert_config_owner_reads(path.name, tree)


def test_configuration_owner_guard_rejects_duplicate_interpretation() -> None:
    tree = ast.parse('import os\nos.environ.get("MAP_TRAINING_SOURCE_SHA")')
    with pytest.raises(AssertionError, match="owned by map_training_configuration.py"):
        _assert_config_owner_reads("map_training_backend.py", tree)


def test_modal_runtime_import_graph_is_acyclic() -> None:
    graph = _modal_import_graph(ADAPTER.parent)
    _assert_acyclic(graph)


def test_image_allowlist_excludes_untracked_secrets_and_covers_imports() -> None:
    graph = _modal_import_graph(ADAPTER.parent)
    reachable, pending = set(), ["provider_adapter", "custom_training_stage_entrypoint"]
    while pending:
        name = pending.pop()
        if name in reachable:
            continue
        reachable.add(name)
        pending.extend(graph.get(name, ()))
    for module in reachable:
        relative = module.replace(".", "/") + ".py"
        assert relative in PROVIDER_IMAGE_FILES, f"missing runtime import: {relative}"
    for relative in PROVIDER_IMAGE_FILES:
        path = ADAPTER.parent / relative
        assert path.is_file() and not path.is_symlink(), relative
        assert not ignore_provider_image_path(Path(relative))
    for unsafe in (".env", "credentials.json", "provider_runtime/.env",
                   "provider_runtime/workloads/secret.txt", "__pycache__/token.pyc"):
        assert ignore_provider_image_path(Path(unsafe))


def test_owner_kaggle_components_and_transitive_imports_are_packaged() -> None:
    graph = _modal_import_graph(ADAPTER.parent)
    pending = ["owner_kaggle_readback_runner", "owner_kaggle_readback_entrypoint", "owner_kaggle_operations", "owner_kaggle_assembly",
               "owner_kaggle_stage_entrypoint", "owner_kaggle_upload_entrypoint", "owner_kaggle_kernel_entrypoint", "owner_hf_source", "owner_hf_input", "owner_runpod_source"]
    reachable = set()
    while pending:
        name = pending.pop()
        if name in reachable:
            continue
        reachable.add(name)
        pending.extend(graph.get(name, ()))
    for module in reachable:
        relative = module.replace(".", "/") + ".py"
        assert relative in PROVIDER_IMAGE_FILES, f"missing owner Kaggle import: {relative}"


def test_provider_source_root_uses_checkout_or_container_fallback(tmp_path: Path) -> None:
    root = tmp_path / "checkout" / "sites" / "gpu-control-sites" / "modal"
    root.mkdir(parents=True)
    assert provider_source_root(root / "provider_adapter.py") == root
    fallback = tmp_path / "container" / "site-modal"
    assert provider_source_root(fallback / "provider_adapter.py", fallback=fallback) == fallback


def test_provider_adapter_imports_with_no_local_credentials(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot" / "sites" / "gpu-control-sites" / "modal"
    for relative in PROVIDER_IMAGE_FILES:
        target = snapshot / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ADAPTER.parent / relative, target)
    empty_cwd = tmp_path / "empty"
    empty_cwd.mkdir()
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "PYTHONPATH": str(snapshot)}
    subprocess.run([sys.executable, "-c", "import provider_adapter, owner_kaggle_input, owner_kaggle_output_verify, owner_kaggle_output_readback, "
                    "owner_kaggle_readback_runner, owner_kaggle_readback_entrypoint, owner_kaggle_operations, owner_kaggle_assembly, "
                    "owner_kaggle_stage_entrypoint, owner_kaggle_upload_entrypoint, owner_kaggle_kernel_entrypoint, owner_hf_source, owner_hf_input, owner_runpod_source; "
                    "assert provider_adapter.MODAL_ROOT.is_dir()"],
                   cwd=empty_cwd, env=env, stdin=subprocess.DEVNULL,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=True)


def test_adapter_loads_dedicated_artifact_read_token_separately(monkeypatch) -> None:
    import provider_adapter
    monkeypatch.setenv('HF_ARTIFACT_READ_TOKEN','test-read-only')
    for name in ('HF_SPACE_READ_TOKEN','KAGGLE_API_TOKEN'):
        monkeypatch.delenv(name,raising=False)
    monkeypatch.setenv('HF_ARTIFACT_WRITE_TOKEN','test-write-only')
    service=provider_adapter._service()
    assert service.artifact_store.settings.hf_artifact_read_token=='test-read-only'
    assert service.artifact_store.settings.hf_artifact_write_token=='test-write-only'
    assert 'test-read-only' not in repr(service.artifact_store.settings)
    monkeypatch.delenv('HF_ARTIFACT_WRITE_TOKEN')
    assert provider_adapter._service().artifact_store is None


def test_modal_import_cycle_check_reports_the_dependency_path() -> None:
    with pytest.raises(AssertionError, match=r"a -> b -> a"):
        _assert_acyclic({"a": {"b"}, "b": {"a"}})


def test_literal_dynamic_local_imports_are_included_but_external_imports_are_not(tmp_path: Path) -> None:
    (tmp_path / "adapter.py").write_text(
        'import importlib\nimportlib.import_module("runtime_config")\n'
        'importlib.import_module("huggingface_hub")\n', encoding="utf-8",
    )
    (tmp_path / "runtime_config.py").write_text("VALUE = 1\n", encoding="utf-8")
    graph = _modal_import_graph(tmp_path)
    assert graph["adapter"] == {"runtime_config"}


def test_modal_signed_payloads_share_one_canonical_byte_encoder() -> None:
    assert ADAPTER.with_name("canonical_json.py").is_file()
    for name in ("provider_adapter.py", "provider_adapter_core.py", "app.py"):
        source = ADAPTER.with_name(name).read_text(encoding="utf-8")
        assert "allow_nan=False" not in source, f"{name} duplicates the canonical JSON encoding policy"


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


def test_slow_submission_uses_durable_idempotent_modal_spawn() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    core = ADAPTER.with_name("provider_adapter_core.py").read_text(encoding="utf-8")
    assert 'modal.Dict.from_name("gpu-control-provider-adapter-submissions"' in source
    assert "skip_if_exists=True" in source
    assert "provider_submit_worker.spawn(owner, arguments)" in source
    assert '"transport": "modal_spawn_v1"' in source
    assert 'actual = {**actual, "runtime_seconds": runtime_seconds}' in source
    assert "service.validate_submission(owner, arguments)" in source
    assert '"state": "uncertain"' in source
    assert 'reconcile_submission(run)' in source
    assert 'record.get("state") == "claimed"' in source
    assert 'provider_submit_worker_start_unknown' in source
    assert 'provider_submit_worker_timeout' in source
    assert "provider_submission_failure_state(failure_stage, code)" in source
    assert "data_volume.commit()" in source
    assert "def reconcile_submission(self, run" in core
    assert 'blocker="SUBMISSION_OUTCOME_UNCONFIRMED"' in core


def test_runpod_relay_uses_signed_tool_path_and_one_use_claim() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert '@api.post("/internal/runpod/v1/proxy")' not in source
    assert 'verified_tool == "runpod_queue_request"' in source
    assert 'claim_key = f"runpod:{run_id}"' in source
    assert 'skip_if_exists=True' in source
    assert 'record.get("job_id") != job_id' in source
    assert '"owner_binding_sha256": _submission_binding(owner)' in source
    assert 'operation == "receipt"' in source


def test_custom_training_adapter_forwards_bounded_artifact_chunk_arguments() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert "from custom_training_tool_args import lifecycle_arguments" in source
    assert "custom_args = lifecycle_arguments(tool, arguments, plan=plan)" in source
