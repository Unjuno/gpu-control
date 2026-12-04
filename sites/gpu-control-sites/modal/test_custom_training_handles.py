import ast
from pathlib import Path

import pytest

from custom_training_handles import require_custom_training_handle


MODAL_ROOT = Path(__file__).parent


@pytest.mark.parametrize("run_id", ["0" * 32, "a" * 32, "f" * 32])
def test_canonical_handle_contract_accepts_only_fixed_run_bound_shape(run_id):
    value = f"custom-training-{run_id}"

    assert require_custom_training_handle(value) == value


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "custom-training-" + "a" * 31,
        "custom-training-" + "a" * 33,
        "custom-training-" + "A" * 32,
        "custom-training-" + "g" * 32,
        "custom-training-" + "a" * 32 + "/other",
    ],
)
def test_canonical_handle_contract_rejects_malformed_values(value):
    with pytest.raises(ValueError, match="invalid_sandbox_handle"):
        require_custom_training_handle(value)


@pytest.mark.parametrize("module_name", ["custom_training_backend.py", "custom_training_lifecycle.py"])
def test_backend_and_lifecycle_delegate_handle_validation_to_one_owner(module_name):
    path = MODAL_ROOT / module_name
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "custom_training_handles"
        for alias in node.names
    }
    duplicated_validators = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_handle"
    ]
    duplicated_regexes = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"compile", "fullmatch"}
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
        and "custom-training-" in node.args[0].value
    ]
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "require_custom_training_handle"
    ]

    assert "require_custom_training_handle" in imports
    assert not duplicated_validators
    assert not duplicated_regexes
    assert calls
