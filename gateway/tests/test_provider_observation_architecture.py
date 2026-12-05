import ast

from gateway_architecture_test_support import gateway_module_tree


def test_provider_observation_persistence_has_one_owner() -> None:
    store = gateway_module_tree("store.py")
    observations = gateway_module_tree("provider_observation_store.py")

    store_methods = {
        node.name for node in ast.walk(store)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    observation_methods = {
        node.name for node in ast.walk(observations)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert not ({"write_provider_observation", "read_provider_observation",
                 "read_verified_provider_observation"} & store_methods)
    assert {"write", "read", "read_verified"} <= observation_methods

    observation_table_imports = {
        alias.name for node in ast.walk(observations)
        if isinstance(node, ast.ImportFrom) and node.module == "migrations"
        for alias in node.names
    }
    store_table_imports = {
        alias.name for node in ast.walk(store)
        if isinstance(node, ast.ImportFrom) and node.module == "migrations"
        for alias in node.names
    }
    assert "provider_observations" in observation_table_imports
    assert "provider_observations" not in store_table_imports


def test_provider_observation_storage_uses_explicit_canonical_encoder() -> None:
    evidence = gateway_module_tree("provider_evidence.py")
    storage = gateway_module_tree("provider_observation_store.py")
    evidence_functions = {
        node.name for node in evidence.body if isinstance(node, ast.FunctionDef)
    }
    assert "canonical_observation_bytes" in evidence_functions
    assert "_canonical" not in evidence_functions

    imports = {
        alias.name for node in ast.walk(storage)
        if isinstance(node, ast.ImportFrom) and node.module == "provider_evidence"
        for alias in node.names
    }
    assert "canonical_observation_bytes" in imports
    assert "_canonical" not in imports
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "canonical_observation_bytes"
        for node in ast.walk(storage)
    ) == 2
