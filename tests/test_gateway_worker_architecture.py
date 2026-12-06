from __future__ import annotations

import ast
import re

from _architecture_support import GATEWAY_PACKAGE, REPOSITORY_ROOT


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

def test_gateway_terminal_result_normalization_has_one_pure_owner() -> None:
    worker_tree = ast.parse((GATEWAY_PACKAGE / "worker.py").read_text(encoding="utf-8"))
    recovery_tree = ast.parse(
        (GATEWAY_PACKAGE / "worker_recovery.py").read_text(encoding="utf-8")
    )
    owner_tree = ast.parse(
        (GATEWAY_PACKAGE / "worker_terminal_record.py").read_text(encoding="utf-8")
    )
    worker = next(
        node for node in worker_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Worker"
    )
    methods = {node.name: node for node in worker.body if isinstance(node, ast.FunctionDef)}
    assert "_terminal_record" not in methods
    assert "_missing_backend_result" not in methods
    for method_name in ("finish", "finish_after_provider_cleanup"):
        assert sum(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
            node.func.id == "normalize_terminal_record"
            for node in ast.walk(methods[method_name])
        ) == 1

    recovery = next(
        node for node in recovery_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "recover_claimed_job"
    )
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "normalize_terminal_record"
        for node in ast.walk(recovery)
    ) == 1
    assert sum(
        isinstance(node, ast.FunctionDef) and node.name == "normalize_terminal_record"
        for node in owner_tree.body
    ) == 1
    assert sum(
        isinstance(node, ast.FunctionDef) and node.name == "missing_backend_result"
        for node in owner_tree.body
    ) == 1

    for caller_path, caller_name, expected_calls in (
        (GATEWAY_PACKAGE / "worker_submission.py", "submit_queued_job", 6),
        (GATEWAY_PACKAGE / "worker_recovery.py", "recover_claimed_job", 5),
    ):
        caller_tree = ast.parse(caller_path.read_text(encoding="utf-8"))
        caller = next(
            node for node in caller_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == caller_name
        )
        assert sum(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
            node.func.id == "missing_backend_result"
            for node in ast.walk(caller)
        ) == expected_calls

    worker_imports = {
        alias.name
        for node in ast.walk(worker_tree)
        if isinstance(node, ast.ImportFrom) and node.module == "contracts"
        for alias in node.names
    }
    assert not worker_imports & {
        "ResultV2", "validate_result_binding", "validate_candidate_gpu_success",
    }

def test_gateway_local_workload_revalidation_belongs_to_submission() -> None:
    worker_tree = ast.parse((GATEWAY_PACKAGE / "worker.py").read_text(encoding="utf-8"))
    submission_tree = ast.parse(
        (GATEWAY_PACKAGE / "worker_submission.py").read_text(encoding="utf-8")
    )
    worker = next(
        node for node in worker_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Worker"
    )
    methods = {node.name for node in worker.body if isinstance(node, ast.FunctionDef)}
    assert "_current_local_registry_status" not in methods

    owner = [
        node for node in submission_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_current_local_registry_status"
    ]
    assert len(owner) == 1
    submit = next(
        node for node in submission_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "submit_queued_job"
    )
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "_current_local_registry_status"
        for node in ast.walk(submit)
    ) == 1

def test_gateway_sql_and_json_null_expression_has_one_owner() -> None:
    store_tree = ast.parse((GATEWAY_PACKAGE / "store.py").read_text(encoding="utf-8"))
    expression_tree = ast.parse(
        (GATEWAY_PACKAGE / "sql_expressions.py").read_text(encoding="utf-8")
    )
    submission_tree = ast.parse(
        (GATEWAY_PACKAGE / "worker_submission.py").read_text(encoding="utf-8")
    )
    recovery_tree = ast.parse(
        (GATEWAY_PACKAGE / "worker_recovery.py").read_text(encoding="utf-8")
    )
    assert not any(
        isinstance(node, ast.FunctionDef) and node.name == "_unset_json_value"
        for node in store_tree.body
    )
    assert sum(
        isinstance(node, ast.FunctionDef) and node.name == "is_sql_or_json_null"
        for node in expression_tree.body
    ) == 1
    for tree, function_name, expected_calls in (
        (submission_tree, "submit_queued_job", 2),
        (recovery_tree, "recover_claimed_job", 1),
    ):
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == function_name
        )
        assert sum(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
            node.func.id == "is_sql_or_json_null"
            for node in ast.walk(function)
        ) == expected_calls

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
    preparation_methods = ("prepare",)
    for name in preparation_methods:
        method = methods[name]
        calls_shared_owner = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
            and node.func.attr == "persist_prepared_run"
            for node in ast.walk(method)
        )
        owns_transaction = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "transaction"
            for node in ast.walk(method)
        )
        assert calls_shared_owner
        assert not owns_transaction

    plan_admission = ast.parse(
        (GATEWAY_PACKAGE / "experiment_plan_admission.py").read_text(encoding="utf-8"))
    plan_functions = {
        node.name: node for node in plan_admission.body
        if isinstance(node, ast.FunctionDef)
    }
    for service_name, owner_name in (
        ("prepare_bound_gpu", "prepare_bound_gpu_plan"),
        ("prepare_local", "prepare_local_plan"),
    ):
        calls = [node for node in ast.walk(methods[service_name])
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
        assert len(calls) == 1 and calls[0].func.id == owner_name
        assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                       and node.func.attr in {"transaction", "persist_prepared_run"}
                       for node in ast.walk(methods[service_name]))
        owner_calls_persistence = any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "service"
            and node.func.attr == "persist_prepared_run"
            for node in ast.walk(plan_functions[owner_name]))
        assert owner_calls_persistence

    persistence = methods["persist_prepared_run"]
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

def test_gateway_terminal_run_states_have_one_python_owner() -> None:
    owner_path = GATEWAY_PACKAGE / "run_state.py"
    owner_tree = ast.parse(owner_path.read_text(encoding="utf-8"), filename=str(owner_path))
    values_assignment = next(
        node for node in owner_tree.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TERMINAL_RUN_STATE_VALUES"
            for target in node.targets
        )
    )
    terminal_states = {
        node.value for node in values_assignment.value.elts
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert terminal_states == {"succeeded", "failed", "cancelled", "expired"}
    state_set = next(
        node for node in owner_tree.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "TERMINAL_RUN_STATES"
            for target in node.targets
        )
    )
    assert isinstance(state_set.value, ast.Call)
    assert state_set.value.func.id == "frozenset"
    assert isinstance(state_set.value.args[0], ast.Name)
    assert state_set.value.args[0].id == "TERMINAL_RUN_STATE_VALUES"

    consumers = {
        "service.py", "experiment_artifact_api.py", "worker_recovery.py",
        "owner_migration.py", "artifacts.py", "sites_delegation.py",
        "provider_account_lease_store.py", "store.py",
    }
    for filename in consumers:
        path = GATEWAY_PACKAGE / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert any(
            isinstance(node, ast.ImportFrom) and node.module == "run_state" and
            any(alias.name == "TERMINAL_RUN_STATES" for alias in node.names)
            for node in ast.walk(tree)
        ), f"{filename} must import the canonical Gateway terminal run states"
        assert not any(
            isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id in {"TERMINAL", "TERMINAL_RUN_STATES"}
                for target in node.targets
            ) for node in tree.body
        ), f"{filename} must not define a second terminal state set"

    api_tree = ast.parse(
        (GATEWAY_PACKAGE / "experiment_api_contracts.py").read_text(encoding="utf-8"))
    list_input = next(
        node for node in api_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "ListInput"
    )
    state_field = next(
        node for node in list_input.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        and node.target.id == "state"
    )
    assert any(isinstance(node, ast.Name) and node.id == "GatewayRunState"
               for node in ast.walk(state_field.annotation))
    gateway_states = next(node for node in owner_tree.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "GATEWAY_RUN_STATE_VALUES"
            for target in node.targets))
    assert isinstance(gateway_states.value, ast.BinOp)
    assert any(isinstance(node, ast.Name) and node.id == "TERMINAL_RUN_STATE_VALUES"
               for node in ast.walk(gateway_states.value))

    backup_path = REPOSITORY_ROOT / "gateway" / "deploy" / "backup_generation.py"
    backup_tree = ast.parse(backup_path.read_text(encoding="utf-8"), filename=str(backup_path))
    assert any(
        isinstance(node, ast.ImportFrom) and node.module == "gpu_gateway.run_state" and
        any(alias.name == "TERMINAL_RUN_STATES_SQL" for alias in node.names)
        for node in ast.walk(backup_tree)
    )
    assert any(isinstance(node, ast.Name) and node.id == "TERMINAL_RUN_STATES_SQL"
               for node in ast.walk(backup_tree))

    roles_sql = (REPOSITORY_ROOT / "gateway" / "deploy" /
                 "database-runtime-roles.sql").read_text(encoding="utf-8")
    database_guard = re.search(
        r"current_state\s+NOT\s+IN\s*\(([^)]*)\)", roles_sql, re.IGNORECASE)
    assert database_guard is not None
    database_states = set(re.findall(r"'([^']+)'", database_guard.group(1)))
    assert database_states == terminal_states
