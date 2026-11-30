import ast
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1] / "gpu_gateway"


def _tree(name: str) -> ast.Module:
    path = PACKAGE / name
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_provider_observation_persistence_has_one_owner() -> None:
    store = _tree("store.py")
    observations = _tree("provider_observation_store.py")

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
