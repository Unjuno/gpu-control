import ast
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1] / "gpu_gateway"


def _tree(name: str) -> ast.Module:
    path = PACKAGE / name
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_experiment_input_contracts_have_one_owner() -> None:
    facade = _tree("experiment_api.py")
    contracts = _tree("experiment_api_contracts.py")
    protocol = _tree("protocol.py")

    assert {node.name for node in contracts.body if isinstance(node, ast.ClassDef)} == {
        "StrictInput", "EmptyInput", "PrepareInput", "RunInput", "ArtifactInput",
        "SubmitInput", "ListInput",
    }
    assert not any(isinstance(node, ast.ClassDef) for node in facade.body)
    protocol_contract_imports = {
        alias.name for node in protocol.body
        if isinstance(node, ast.ImportFrom) and node.module == "experiment_api_contracts"
        for alias in node.names
    }
    assert {"EmptyInput", "PrepareInput", "RunInput", "ArtifactInput", "SubmitInput", "ListInput"} <= protocol_contract_imports


def test_experiment_capabilities_are_owned_by_read_model() -> None:
    facade = _tree("experiment_api.py")
    capability = _tree("experiment_capabilities.py")

    assert any(isinstance(node, ast.FunctionDef) and node.name == "build_capabilities"
               for node in capability.body)
    assert not any(isinstance(node, ast.FunctionDef) and node.name == "build_capabilities"
                   for node in facade.body)
    calls = {node.func.id for node in ast.walk(facade)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert "build_capabilities" in calls
