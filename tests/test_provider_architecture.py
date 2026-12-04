from __future__ import annotations

import ast

from _architecture_support import CORE_PACKAGE, REPOSITORY_ROOT





















def test_provider_controller_keeps_the_contract_error_import_compatible() -> None:
    from gpu_control.providers.base import ProviderContractError as ContractError
    from gpu_control.providers.controller import ProviderContractError as ControllerError

    assert ControllerError is ContractError

def test_provider_job_terminal_states_have_one_lifecycle_owner() -> None:
    owner = CORE_PACKAGE / "lifecycle.py"
    consumers = (
        CORE_PACKAGE / "providers" / "finalization.py",
        CORE_PACKAGE / "results.py",
    )
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    definitions = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        and any(
            isinstance(target, ast.Name) and target.id == "_TERMINAL_JOB_STATES"
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        )
    ]
    assert len(definitions) == 1, "lifecycle.py must own the terminal-state set exactly once"

    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module in {"lifecycle", "..lifecycle", ".lifecycle"}
            and any(alias.name == "is_terminal_job_state" for alias in node.names)
            for node in ast.walk(tree)
        )
        local_copies = [
            node for node in ast.walk(tree)
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            and any(
                isinstance(target, ast.Name)
                and "TERMINAL" in target.id and "STATE" in target.id
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
            )
        ]
        assert imports_owner and not local_copies, (
            f"{path.relative_to(REPOSITORY_ROOT)} must consume lifecycle.is_terminal_job_state"
        )

def test_bounded_result_payload_validation_has_one_results_owner() -> None:
    owner = CORE_PACKAGE / "results.py"
    capture = CORE_PACKAGE / "providers" / "finalization.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    capture_tree = ast.parse(capture.read_text(encoding="utf-8"), filename=str(capture))
    owner_definitions = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "validate_result_payload"
    ]
    assert len(owner_definitions) == 1, "results.py must own shared payload validation exactly once"

    def method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
        klass = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        )
        return next(
            node for node in klass.body
            if isinstance(node, ast.FunctionDef) and node.name == method_name
        )

    def calls_payload_validator(function: ast.FunctionDef) -> bool:
        return any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "validate_result_payload"
            for node in ast.walk(function)
        )

    def imports_payload_validator(tree: ast.Module) -> bool:
        imports = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "results"
            and any(alias.name == "validate_result_payload" for alias in node.names)
            for node in ast.walk(tree)
        )
        return imports

    manifest_validation = method(owner_tree, "ResultManifest", "validate_shape")
    capture_validation = method(capture_tree, "ProviderResultCapture", "validate_shape")
    assert calls_payload_validator(manifest_validation), (
        "ResultManifest.validate_shape must consume the canonical payload validator"
    )
    assert imports_payload_validator(capture_tree) and calls_payload_validator(capture_validation), (
        "ProviderResultCapture must consume results.validate_result_payload"
    )

    duplicate_locals = [
        node.id for node in ast.walk(capture_validation)
        if isinstance(node, ast.Name) and node.id in {"seen_names", "collected_total"}
    ]
    assert duplicate_locals == [], (
        "ProviderResultCapture must not reimplement artifact uniqueness or total-size validation"
    )


def test_result_policy_positive_integer_validation_has_one_owner() -> None:
    results = CORE_PACKAGE / "results.py"
    tree = ast.parse(results.read_text(encoding="utf-8"), filename=str(results))
    result_policy = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "ResultPolicy"
    )
    validate_shape = next(
        node for node in result_policy.body
        if isinstance(node, ast.FunctionDef) and node.name == "validate_shape"
    )
    calls_positive_int = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_positive_int"
        for node in ast.walk(validate_shape)
    )
    assert calls_positive_int, "ResultPolicy.validate_shape must use results._positive_int"
    inline_validators = [
        node for node in ast.walk(validate_shape)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
        and len(node.args) == 2
        and isinstance(node.args[1], ast.Name)
        and node.args[1].id in {"int", "bool"}
    ]
    assert not inline_validators, "ResultPolicy must not duplicate positive-integer type checks"
