"""Single-owner and pure-contract architecture checks for provider adapters."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from test_configuration_support import SETTING_OWNERS

ADAPTER = Path(__file__).with_name("provider_adapter.py")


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
        if name in SETTING_OWNERS:
            owners = SETTING_OWNERS[name]
            if isinstance(owners, str):
                owners = (owners,)
            assert path in owners, (
                f"{name} is owned by {', '.join(owners)}, read found in {path}"
            )


def test_modal_runtime_has_one_git_commit_sha_syntax_owner() -> None:
    modal_root = ADAPTER.parent
    pattern = re.compile(r"\[(?:0-9a-f|a-f0-9)\]\{40\}")
    allowed = {"provider_runtime/artifact_contract.py"}  # generated cross-runtime wire contract
    modules = [*modal_root.glob("*.py"), *(modal_root / "provider_runtime").glob("*.py")]
    for path in modules:
        relative = path.relative_to(modal_root).as_posix()
        if path.name.startswith("test_") or relative in allowed:
            continue
        assert pattern.search(path.read_text(encoding="utf-8")) is None, relative
    git_commit = (modal_root / "provider_runtime" / "git_commit.py").read_text(encoding="utf-8")
    assert "from .lowercase_hex import is_lowercase_hex" in git_commit
    assert "return is_lowercase_hex(value, 40)" in git_commit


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


def test_configuration_owner_guard_accepts_only_declared_kaggle_token_readers() -> None:
    tree = ast.parse('import os\nos.environ.get("KAGGLE_API_TOKEN")')
    _assert_config_owner_reads("provider_adapter.py", tree)
    _assert_config_owner_reads("provider_runtime/kaggle_backend.py", tree)
    with pytest.raises(AssertionError, match="provider_adapter.py, provider_runtime/kaggle_backend.py"):
        _assert_config_owner_reads("provider_runtime/other_backend.py", tree)


def test_kaggle_backend_delegates_result_capture_to_its_domain_owner() -> None:
    runtime = ADAPTER.with_name("provider_runtime")
    backend_tree = ast.parse(
        (runtime / "kaggle_backend.py").read_text(encoding="utf-8")
    )
    backend = next(
        node for node in backend_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "KaggleBackend"
    )
    method = next(
        node for node in backend.body
        if isinstance(node, ast.FunctionDef) and node.name == "capture"
    )
    assert len(method.body) == 1
    statement = method.body[0]
    assert isinstance(statement, ast.Return)
    call = statement.value
    assert isinstance(call, ast.Call)
    assert isinstance(call.func, ast.Attribute) and call.func.attr == "capture"
    assert isinstance(call.func.value, ast.Attribute)
    assert call.func.value.attr == "_result_capture"
    assert len(call.args) == 1 and isinstance(call.args[0], ast.Name)
    assert call.args[0].id == "handle"

    capture_tree = ast.parse(
        (runtime / "kaggle_result_capture.py").read_text(encoding="utf-8")
    )
    assert any(
        isinstance(node, ast.FunctionDef) and node.name == "capture"
        for node in ast.walk(capture_tree)
    )


def test_kaggle_source_reconciliation_has_one_owner() -> None:
    runtime = ADAPTER.with_name("provider_runtime")
    backend_tree = ast.parse(
        (runtime / "kaggle_backend.py").read_text(encoding="utf-8")
    )
    backend = next(
        node for node in backend_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "KaggleBackend"
    )
    backend_methods = {
        node.name for node in backend.body if isinstance(node, ast.FunctionDef)
    }
    assert "_verify_provider_source" not in backend_methods
    assert "_metadata_projection" not in backend_methods
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "verify_kaggle_provider_source"
        for node in ast.walk(backend)
    ) == 1

    reconciliation_tree = ast.parse(
        (runtime / "kaggle_source_reconciliation.py").read_text(encoding="utf-8")
    )
    assert sum(
        isinstance(node, ast.FunctionDef) and
        node.name == "verify_kaggle_provider_source"
        for node in reconciliation_tree.body
    ) == 1


def test_kaggle_kernel_staging_has_one_owner() -> None:
    runtime = ADAPTER.with_name("provider_runtime")
    backend_tree = ast.parse(
        (runtime / "kaggle_backend.py").read_text(encoding="utf-8")
    )
    backend = next(
        node for node in backend_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "KaggleBackend"
    )
    methods = {
        node.name for node in backend.body if isinstance(node, ast.FunctionDef)
    }
    assert "_manifest" not in methods
    assert "_stage" not in methods
    prepare = next(
        node for node in backend.body
        if isinstance(node, ast.FunctionDef) and node.name == "prepare"
    )
    assert len(prepare.body) == 1
    returned = prepare.body[0]
    assert isinstance(returned, ast.Return) and isinstance(returned.value, ast.Call)
    assert isinstance(returned.value.func, ast.Attribute)
    assert returned.value.func.attr == "prepare"
    assert isinstance(returned.value.func.value, ast.Attribute)
    assert returned.value.func.value.attr == "_kernel_staging"

    staging_tree = ast.parse(
        (runtime / "kaggle_kernel_staging.py").read_text(encoding="utf-8")
    )
    staging = next(
        node for node in staging_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "KaggleKernelStaging"
    )
    staging_methods = {
        node.name for node in staging.body if isinstance(node, ast.FunctionDef)
    }
    assert {"manifest", "_stage", "prepare"} <= staging_methods


def test_zero_gpu_completion_transport_has_one_domain_owner() -> None:
    runtime = ADAPTER.with_name("provider_runtime")
    backend_tree = ast.parse(
        (runtime / "huggingface_space_backend.py").read_text(encoding="utf-8")
    )
    backend = next(
        node for node in backend_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "HuggingFaceSpaceBackend"
    )
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and
        node.name == "_publish_completion_receipt"
        for node in ast.walk(backend)
    )
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "publish_zero_gpu_completion"
        for node in ast.walk(backend)
    ) == 3

    receipt_tree = ast.parse(
        (runtime / "zero_gpu_completion_receipt.py").read_text(encoding="utf-8")
    )
    assert sum(
        isinstance(node, ast.FunctionDef) and node.name == "publish_zero_gpu_completion"
        for node in receipt_tree.body
    ) == 1
    assert any(
        isinstance(node, ast.ClassDef) and node.name == "_RejectRedirects"
        for node in receipt_tree.body
    )


def test_kaggle_quota_parser_has_one_provider_contract_owner() -> None:
    runtime = ADAPTER.with_name("provider_runtime")
    gateway_inventory = (ADAPTER.parents[3] / "gateway" / "gpu_gateway" / "free_provider_inventory.py")
    owned_helpers = {"_duration_seconds", "_displayed_remaining_seconds", "remaining_gpu_seconds"}
    definitions = []
    for path in [*runtime.glob("*.py"), gateway_inventory]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        definitions.extend(
            ("kaggle_quota.py" if path.name == "kaggle_quota.py" else str(path), node.name)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in owned_helpers
        )
    assert set(definitions) == {("kaggle_quota.py", name) for name in owned_helpers}

    inventory_tree = ast.parse(gateway_inventory.read_text(encoding="utf-8"))
    imports = {
        node.module: {alias.name for alias in node.names}
        for node in ast.walk(inventory_tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert imports.get("gpu_gateway._provider_runtime.kaggle_quota") == {"remaining_gpu_seconds"}
    assert "gpu_gateway._provider_runtime.kaggle_backend" not in imports


def test_huggingface_artifact_parameters_have_one_runtime_validator() -> None:
    runtime = ADAPTER.with_name("provider_runtime")
    callers = (ADAPTER.with_name("provider_adapter_contract.py"),
               runtime / "huggingface_space_backend.py",
               runtime / "huggingface_artifacts.py")
    contract_constants = {
        "PROVIDER_ARTIFACT_PARAMETER_FIELDS",
        "PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN",
        "PROVIDER_ARTIFACT_REVISION_PATTERN",
        "PROVIDER_ARTIFACT_PATH_PATTERN",
        "PROVIDER_ARTIFACT_SHA256_PATTERN",
    }
    for path in callers:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = {
            node.func.id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert "is_provider_artifact_parameters" in calls
        if path.name == "huggingface_artifacts.py":
            assert "is_allowlisted_artifact_repository" in calls
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("artifact_contract"):
                assert not contract_constants.intersection(alias.name for alias in node.names)
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = {target.id for target in targets if isinstance(target, ast.Name)}
                assert not names.intersection({
                    "_ARTIFACT_REPO_ID", "_ARTIFACT_REPO_ID_RE", "_ARTIFACT_REVISION",
                    "_ARTIFACT_REVISION_RE", "_ARTIFACT_PATH", "_ARTIFACT_PATH_RE",
                    "_ARTIFACT_SHA256", "_ARTIFACT_SHA256_RE",
                })
    helper_tree = ast.parse((runtime / "artifact_parameters.py").read_text(encoding="utf-8"))
    helper_names = {node.name for node in ast.walk(helper_tree)
                    if isinstance(node, ast.FunctionDef)}
    assert "is_provider_artifact_parameters" in helper_names
    hex_owner = ast.parse((ADAPTER.parent / "provider_runtime" / "lowercase_hex.py").read_text(encoding="utf-8"))
    hex_names = {node.name for node in ast.walk(hex_owner) if isinstance(node, ast.FunctionDef)}
    assert {"is_lowercase_hex", "is_sha256_hex"} <= hex_names


def test_static_adapter_http_errors_match_the_shared_code_status_contract() -> None:
    modal_root = ADAPTER.parent
    contract_path = modal_root.parent / "contracts" / "provider-adapter-http-errors.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    allowed = {entry["code"]: entry["statuses"] for entry in contract["errors"]}
    from provider_adapter_http_errors import PROVIDER_ADAPTER_HTTP_ERROR_STATUSES
    assert PROVIDER_ADAPTER_HTTP_ERROR_STATUSES == allowed

    for filename in ("provider_adapter.py", "provider_adapter_contract.py", "provider_adapter_core.py",
                     "provider_adapter_submission.py"):
        tree = ast.parse((modal_root / filename).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else (
                node.func.attr if isinstance(node.func, ast.Attribute) else "")
            if name not in {"AdapterError", "_error"} or not node.args:
                continue
            if not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
                continue
            code = node.args[0].value
            status_arg = node.args[1] if len(node.args) > 1 else None
            status = (status_arg.value if isinstance(status_arg, ast.Constant) else
                      400 if name == "AdapterError" and status_arg is None else None)
            assert status in allowed.get(code, ()), (
                f"{filename}:{node.lineno} emits undocumented HTTP error {code}/{status}"
            )


def test_modal_signed_payloads_share_one_canonical_byte_encoder() -> None:
    assert ADAPTER.with_name("canonical_json.py").is_file()
    assert (ADAPTER.parent / "contracts" / "mcp-result-envelope.json").is_file()
    for name in ("provider_adapter.py", "provider_adapter_contract.py", "provider_adapter_core.py", "app.py"):
        source = ADAPTER.with_name(name).read_text(encoding="utf-8")
        assert "allow_nan=False" not in source, f"{name} duplicates the canonical JSON encoding policy"


def test_provider_adapter_plan_contract_is_separate_from_provider_orchestration() -> None:
    contract = ast.parse(ADAPTER.with_name("provider_adapter_contract.py").read_text(encoding="utf-8"))
    core = ast.parse(ADAPTER.with_name("provider_adapter_core.py").read_text(encoding="utf-8"))
    contract_definitions = {node.name for node in contract.body
                            if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    core_definitions = {node.name for node in core.body
                        if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    assert {"prepare", "_validate_prepare", "validate_submission", "AdapterError",
            "result_envelope", "is_valid_run_id"} <= contract_definitions
    assert {"ProviderAdapter", "adapter_exception_response"} <= core_definitions
    assert "_validate_prepare" not in core_definitions
    assert "validate_submission" not in core_definitions
    assert "AdapterError" not in core_definitions


def test_provider_adapter_observation_has_one_lifecycle_operation_owner() -> None:
    modal_root = ADAPTER.parent
    core_tree = ast.parse(
        (modal_root / "provider_adapter_core.py").read_text(encoding="utf-8")
    )
    observation_tree = ast.parse(
        (modal_root / "provider_adapter_observation.py").read_text(encoding="utf-8")
    )
    adapter = next(
        node for node in core_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "ProviderAdapter"
    )
    methods = {node.name for node in adapter.body if isinstance(node, ast.FunctionDef)}
    assert "observe" not in methods
    invoke = next(node for node in adapter.body if isinstance(node, ast.FunctionDef) and node.name == "invoke")
    assert sum(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "observe_provider"
        for node in ast.walk(invoke)
    ) == 1
    assert sum(
        isinstance(node, ast.FunctionDef) and node.name == "observe_provider"
        for node in observation_tree.body
    ) == 1

    lifecycle_calls = {"capture", "cancel", "cleanup", "is_clean"}
    operation_modules = (
        "provider_adapter.py",
        "provider_adapter_core.py",
        "provider_adapter_submission.py",
        "provider_adapter_observation.py",
    )
    owners = set()
    for filename in operation_modules:
        tree = ast.parse((modal_root / filename).read_text(encoding="utf-8"))
        if any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
            node.func.attr in lifecycle_calls
            for node in ast.walk(tree)
        ):
            owners.add(filename)
    assert owners == {"provider_adapter_observation.py"}


def test_provider_adapter_plan_contract_has_no_effectful_dependencies() -> None:
    contract = ast.parse(ADAPTER.with_name("provider_adapter_contract.py").read_text(encoding="utf-8"))
    imports = set()
    for node in ast.walk(contract):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
        elif isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)

    assert imports.isdisjoint({
        "provider_adapter", "provider_adapter_core", "provider_adapter_submission",
        "modal_gpu_backend", "provider_runtime.provider_lifecycle_contract",
        "provider_runtime.kaggle_backend", "provider_runtime.huggingface_space_backend",
        "provider_runtime.settings", "sqlite3", "requests", "modal",
    })
