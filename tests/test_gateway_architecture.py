from __future__ import annotations

import ast

from _architecture_support import GATEWAY_PACKAGE, _python_module_graph, _find_import_cycle


def test_gateway_worker_tick_delegates_submission_and_recovery_stages() -> None:
    worker_path = GATEWAY_PACKAGE / "worker.py"
    tree = ast.parse(worker_path.read_text(encoding="utf-8"), filename=str(worker_path))
    worker_class = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Worker"
    )
    tick = next(
        node for node in worker_class.body
        if isinstance(node, ast.FunctionDef) and node.name == "tick"
    )
    imported_owners = {
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    direct_stage_calls = {
        node.func.id for node in ast.walk(tick)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert ("worker_submission", "submit_queued_job") in imported_owners
    assert ("worker_recovery", "recover_claimed_job") in imported_owners
    assert {"submit_queued_job", "recover_claimed_job"} <= direct_stage_calls
    assert not any(isinstance(node, ast.Try) for node in ast.walk(tick)), (
        "Worker.tick must remain the scheduler/composition root; provider "
        "submission and recovery handling belong to their lifecycle stages"
    )

def test_gateway_worker_delegates_provider_observation_collection() -> None:
    worker_path = GATEWAY_PACKAGE / "worker.py"
    tree = ast.parse(worker_path.read_text(encoding="utf-8"), filename=str(worker_path))
    worker_class = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Worker"
    )
    tick = next(
        node for node in worker_class.body
        if isinstance(node, ast.FunctionDef) and node.name == "tick"
    )
    imported_owners = {
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    worker_provider_imports = {
        node.module for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    collector_calls = {
        node.func.attr for node in ast.walk(tick)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert ("worker_provider_evidence", "ProviderEvidenceCollector") in imported_owners
    assert {"collect_due_runpod", "collect_due_free_providers"} <= collector_calls
    assert not any(
        module.endswith("free_provider_inventory") or
        module.endswith("runpod_inventory") or
        module.startswith("gpu_gateway._provider_runtime")
        for module in worker_provider_imports
    ), "Worker must not own provider-specific observation adapters"

def test_gateway_runpod_account_lease_transitions_have_one_owner() -> None:
    worker_modules = (
        GATEWAY_PACKAGE / "worker.py",
        GATEWAY_PACKAGE / "worker_submission.py",
        GATEWAY_PACKAGE / "worker_recovery.py",
    )
    direct_store_transitions = []
    for path in worker_modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
                    node.func.attr == "transition_provider_account_lease_for_run"):
                direct_store_transitions.append(path.name)
    assert direct_store_transitions == []
    coordinator_path = GATEWAY_PACKAGE / "runpod_account_lease_coordinator.py"
    coordinator_tree = ast.parse(
        coordinator_path.read_text(encoding="utf-8"), filename=str(coordinator_path))
    coordinator_methods = {
        node.name for node in ast.walk(coordinator_tree)
        if isinstance(node, ast.FunctionDef)
    }
    assert "transition" in coordinator_methods
    assert "activate_for_handle" in coordinator_methods
    assert "cleanup_context" in coordinator_methods

def test_gateway_run_and_control_tables_have_one_schema_owner() -> None:
    owners = []
    for path in sorted(GATEWAY_PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id != "Table" or not node.args:
                continue
            name = node.args[0]
            if isinstance(name, ast.Constant) and name.value in {
                    "gateway_runs_v1", "gateway_control_v1"}:
                owners.append(path)
    assert set(owners) == {GATEWAY_PACKAGE / "run_schema.py"}

    store_tree = ast.parse(
        (GATEWAY_PACKAGE / "store.py").read_text(encoding="utf-8"),
        filename=str(GATEWAY_PACKAGE / "store.py"),
    )
    schema_imports = {
        (node.module, alias.name)
        for node in ast.walk(store_tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert {
        ("run_schema", "metadata"), ("run_schema", "runs"),
        ("run_schema", "control"),
    } <= schema_imports
    private_schema_names = {
        alias.asname for node in ast.walk(store_tree)
        if isinstance(node, ast.ImportFrom) and node.module == "run_schema"
        for alias in node.names
    }
    assert {"_metadata", "_runs", "_control"} <= private_schema_names

def test_gateway_workload_contract_and_registry_have_one_owner() -> None:
    workload_path = GATEWAY_PACKAGE / "workload_registry.py"
    workload_tree = ast.parse(
        workload_path.read_text(encoding="utf-8"), filename=str(workload_path))
    workload_owners = {
        node.name for node in workload_tree.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef))
    }
    assert {
        "Workload", "WorkloadRegistrySource", "workload_registry_source",
        "load_workloads",
    } <= workload_owners

    config_path = GATEWAY_PACKAGE / "config.py"
    config_tree = ast.parse(config_path.read_text(encoding="utf-8"), filename=str(config_path))
    config_definitions = {
        node.name for node in config_tree.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef))
    }
    assert "Settings" in config_definitions
    assert not config_definitions & {
        "Workload", "WorkloadRegistrySource", "workload_registry_source",
        "load_workloads",
    }

    stale_imports = []
    for path in GATEWAY_PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.ImportFrom) and node.module == "config" and
                    any(alias.name in {"Workload", "WorkloadRegistrySource",
                                       "workload_registry_source", "load_workloads"}
                        for alias in node.names)):
                stale_imports.append(path.name)
    assert stale_imports == []

def test_gateway_worker_delegates_artifact_lifecycle() -> None:
    worker_path = GATEWAY_PACKAGE / "worker.py"
    worker_tree = ast.parse(worker_path.read_text(encoding="utf-8"), filename=str(worker_path))
    recovery_path = GATEWAY_PACKAGE / "worker_recovery.py"
    recovery_tree = ast.parse(
        recovery_path.read_text(encoding="utf-8"), filename=str(recovery_path))
    imported_owners = {
        (node.module, alias.name)
        for node in ast.walk(worker_tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    worker_imports_artifacts = any(
        isinstance(node, ast.ImportFrom) and node.module and
        node.module.endswith("artifacts")
        for node in ast.walk(worker_tree)
    )
    worker_class = next(
        node for node in worker_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Worker"
    )
    tick = next(
        node for node in worker_class.body
        if isinstance(node, ast.FunctionDef) and node.name == "tick"
    )
    tick_calls = {
        node.func.attr for node in ast.walk(tick)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    recovery_calls = {
        node.func.attr for node in ast.walk(recovery_tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert ("worker_artifact_lifecycle", "WorkerArtifactLifecycle") in imported_owners
    assert "prune_due" in tick_calls
    assert "persist_result_artifacts" in recovery_calls
    assert not worker_imports_artifacts, "Worker must not own artifact-storage policy"


def test_gateway_owner_identity_derivation_has_one_authority() -> None:
    owners = {
        "auth.py": {"verify", "authenticate"},
        "owner_migration.py": {"owner_for"},
    }
    violations = []
    for filename, function_names in owners.items():
        path = GATEWAY_PACKAGE / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "owner_identity"
            and any(alias.name == "owner_identity_digest" for alias in node.names)
            for node in ast.walk(tree)
        )
        if not imports_owner:
            violations.append(f"{filename}: missing shared identity import")
        for function_name in function_names:
            function = next((
                node for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef) and node.name == function_name
            ), None)
            calls_owner = function is not None and any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "owner_identity_digest"
                for node in ast.walk(function)
            )
            local_hash = function is not None and any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "hashlib" and node.func.attr == "sha256"
                for node in ast.walk(function)
            )
            if not calls_owner or local_hash:
                violations.append(f"{filename}:{function_name}")

    assert violations == [], (
        "Gateway authentication and migration must share one owner identity "
        "derivation: " + ", ".join(violations)
    )


def test_gateway_experiment_capability_projection_has_one_owner() -> None:
    api_path = GATEWAY_PACKAGE / "experiment_api.py"
    api_tree = ast.parse(api_path.read_text(encoding="utf-8"), filename=str(api_path))
    api_imports = {
        (node.module, alias.name)
        for node in ast.walk(api_tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    api_function = next(
        node for node in api_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_capabilities"
    )
    api_calls = {
        node.func.id for node in ast.walk(api_function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert ("experiment_capabilities", "build_experiment_capabilities") in api_imports
    assert "build_experiment_capabilities" in api_calls
    assert len(api_function.body) <= 2, (
        "experiment_api._capabilities should only adapt the read-only projection "
        "to the API response envelope"
    )

    capabilities_path = GATEWAY_PACKAGE / "experiment_capabilities.py"
    capabilities_tree = ast.parse(
        capabilities_path.read_text(encoding="utf-8"), filename=str(capabilities_path))
    definitions = {
        node.name for node in capabilities_tree.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef))
    }
    assert {"CapabilityResult", "build_experiment_capabilities"} <= definitions


def test_gateway_prepared_run_persistence_has_one_owner() -> None:
    service_path = GATEWAY_PACKAGE / "service.py"
    tree = ast.parse(service_path.read_text(encoding="utf-8"), filename=str(service_path))
    service = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "ExperimentService"
    )
    methods = {
        node.name: node for node in service.body
        if isinstance(node, ast.FunctionDef)
    }
    preparation_methods = ("prepare", "prepare_bound_gpu", "prepare_local")
    for name in preparation_methods:
        method = methods[name]
        calls_shared_owner = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
            and node.func.attr == "_persist_prepared_run"
            for node in ast.walk(method)
        )
        owns_transaction = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "transaction"
            for node in ast.walk(method)
        )
        assert calls_shared_owner
        assert not owns_transaction

    persistence = methods["_persist_prepared_run"]
    calls_insert = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "insert"
        for node in ast.walk(persistence)
    )
    calls_limit = any(
        isinstance(node, ast.Compare) and any(
            isinstance(operator, ast.GtE) for operator in node.ops
        ) for node in ast.walk(persistence)
    )
    calls_lock = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Attribute)
        and isinstance(node.func.value.value, ast.Name)
        and node.func.value.value.id == "self"
        and node.func.value.attr == "store"
        and node.func.attr == "lock_control"
        for node in ast.walk(persistence)
    )
    assert calls_insert and calls_limit and calls_lock
