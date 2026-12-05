"""Keep legacy Gateway services out of the deployed provider adapter image."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from test_configuration_ownership import SETTING_OWNERS
from test_architecture_graph import _modal_import_graph


ADAPTER = Path(__file__).with_name("provider_adapter.py")
PROVIDER_RUNTIME_MODULES = {
    "artifact_contract.py",
    "artifact_parameters.py",
    "contracts.py",
    "huggingface_artifacts.py",
    "huggingface_space_backend.py",
    "git_commit.py",
    "kaggle_backend.py",
    "kaggle_bridge.py",
    "kaggle_quota.py",
    "orbitune_workload.py",
    "provider_lifecycle_contract.py",
    "settings.py",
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
        if name in SETTING_OWNERS:
            owners = SETTING_OWNERS[name]
            if isinstance(owners, str):
                owners = (owners,)
            assert path in owners, (
                f"{name} is owned by {', '.join(owners)}, read found in {path}"
            )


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
    assert '.add_local_dir(str(MODAL_ROOT), remote_path="/root/site-modal", copy=True)' in source
    assert "WORKLOAD_ROOT" not in source
    assert 'from workload_registry import WORKLOADS' in source
    assert (ADAPTER.with_name("workload_registry.py")).is_file()
    assert not ADAPTER.with_name("provider_lifecycle_contract.py").exists()
    core = ADAPTER.with_name("provider_adapter_core.py").read_text(encoding="utf-8")
    assert "from provider_runtime.provider_lifecycle_contract import" in core
    registry = (ADAPTER.parents[1] / "workloads" / "registry.json").read_text(encoding="utf-8")
    assert "orbitune-zero-gpu-eval-v1" in registry
    runtime = ADAPTER.with_name("provider_runtime")
    assert (runtime / "workloads" / "orbitune-kaggle-100" / "train.py").is_file()
    assert (runtime / "workloads" / "orbitune-zero-gpu-eval" / "app.py").is_file()
    map_app = ADAPTER.with_name("map_training_app.py").read_text(encoding="utf-8")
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


def test_modal_runtime_has_one_git_commit_sha_syntax_owner() -> None:
    modal_root = ADAPTER.parent
    pattern = re.compile(r"\[(?:0-9a-f|a-f0-9)\]\{40\}")
    allowed = {
        "provider_runtime/git_commit.py",
        "provider_runtime/artifact_contract.py",  # generated cross-runtime wire contract
    }
    modules = [*modal_root.glob("*.py"), *(modal_root / "provider_runtime").glob("*.py")]
    for path in modules:
        relative = path.relative_to(modal_root).as_posix()
        if path.name.startswith("test_") or relative in allowed:
            continue
        assert pattern.search(path.read_text(encoding="utf-8")) is None, relative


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


def test_modal_runtime_import_graph_is_acyclic() -> None:
    graph = _modal_import_graph(ADAPTER.parent)
    _assert_acyclic(graph)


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
    assert {"is_provider_artifact_parameters", "is_sha256_hex"} <= helper_names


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
    submission = ADAPTER.with_name("provider_adapter_submission.py").read_text(encoding="utf-8")
    core = ADAPTER.with_name("provider_adapter_core.py").read_text(encoding="utf-8")
    assert 'modal.Dict.from_name(PROVIDER_ADAPTER_SUBMISSION_STORE_NAME' in source
    assert "ProviderSubmissionLifecycle(" in source
    assert "submission_lifecycle.submit(owner, arguments)" in source
    assert "submission_lifecycle.observe(owner, verified_tool, arguments)" in source
    assert "skip_if_exists=True" in source
    assert "self._worker.spawn(owner, arguments)" in submission
    assert '"transport": "modal_spawn_v1"' in submission
    assert 'actual = {**actual, "runtime_seconds": runtime_seconds}' in submission
    assert "service.validate_submission(owner, arguments)" in submission
    assert '"state": "uncertain"' in submission
    assert 'reconcile_submission(run)' in submission
    assert 'record.get("state") == "claimed"' in submission
    assert 'provider_submit_worker_start_unknown' in submission
    assert 'provider_submit_worker_timeout' in submission
    assert "provider_submission_failure_state(failure_stage, code)" in submission
    assert "self._data_volume.commit()" in submission
    assert "def reconcile_submission(self, run" in core
    assert 'blocker="SUBMISSION_OUTCOME_UNCONFIRMED"' in core


def test_modal_provider_resources_match_the_documented_deployment_inventory() -> None:
    tree = ast.parse(ADAPTER.read_text(encoding="utf-8"))
    expected_declarations = {
        "PROVIDER_ADAPTER_DATA_VOLUME_NAME": ("gpu-control-provider-adapter-data", "Volume", True),
        "OWNER_TRAINING_SOURCE_VOLUME_NAME": ("gpu-control-owner-training-source", "Volume", True),
        "OWNER_TRAINING_CHECKPOINT_VOLUME_NAME": ("gpu-control-owner-training-checkpoints", "Volume", True),
        "PROVIDER_ADAPTER_NONCE_STORE_NAME": ("gpu-control-provider-adapter-nonces", "Dict", True),
        "PROVIDER_ADAPTER_SUBMISSION_STORE_NAME": ("gpu-control-provider-adapter-submissions", "Dict", True),
        "PROVIDER_WORKER_SECRET_NAME": ("gpu-control-worker", "Secret", None),
        "PROVIDER_ADAPTER_AUTH_SECRET_NAME": ("gpu-control-provider-adapter-auth", "Secret", None),
    }
    identity_path = ADAPTER.with_name("modal_resource_identity.py")
    identity_tree = ast.parse(identity_path.read_text(encoding="utf-8"))
    identities = {
        target.id: ast.literal_eval(node.value)
        for node in identity_tree.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
        for target in node.targets if isinstance(target, ast.Name)
    }
    assert {name: identities.get(name) for name in expected_declarations} == {
        name: value[0] for name, value in expected_declarations.items()
    }
    declarations = {kind: {} for kind in {value[1] for value in expected_declarations.values()}}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        factory = node.func.value
        if (node.func.attr != "from_name" or not isinstance(factory, ast.Attribute) or
                not isinstance(factory.value, ast.Name) or factory.value.id != "modal" or
                factory.attr not in declarations):
            continue
        assert node.args and isinstance(node.args[0], ast.Name)
        resource_name = identities[node.args[0].id]
        create_if_missing = next(
            (keyword.value.value for keyword in node.keywords
             if keyword.arg == "create_if_missing" and isinstance(keyword.value, ast.Constant)),
            None,
        )
        declarations[factory.attr][resource_name] = create_if_missing
    assert declarations == {
        kind: {value[0]: value[2] for value in expected_declarations.values() if value[1] == kind}
        for kind in declarations
    }

    attached_resources = {}
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef):
            continue
        for decorator in function.decorator_list:
            if (not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute) or
                    decorator.func.attr != "function"):
                continue
            keywords = {keyword.arg: keyword.value for keyword in decorator.keywords}
            secrets = keywords.get("secrets")
            volumes = keywords.get("volumes")
            if isinstance(secrets, ast.List) and isinstance(volumes, ast.Dict):
                attached_resources[function.name] = {
                    "secrets": {value.id for value in secrets.elts if isinstance(value, ast.Name)},
                    "volumes": {
                        key.value: value.id for key, value in zip(volumes.keys, volumes.values)
                        if isinstance(key, ast.Constant) and isinstance(value, ast.Name)
                    },
                }
    assert attached_resources == {
        "provider_submit_worker": {
            "secrets": {"provider_secret", "adapter_auth_secret"},
            "volumes": {"/data": "data_volume"},
        },
        "provider_adapter_api": {
            "secrets": {"provider_secret", "adapter_auth_secret"},
            "volumes": {
                "/data": "data_volume",
                "/source-store": "custom_source_volume",
                "/checkpoint-store": "custom_checkpoint_volume",
            },
        },
    }

    inventory = ADAPTER.parents[3] / "docs" / "architecture" / "configuration-ownership.md"
    documented = inventory.read_text(encoding="utf-8")
    assert "App `gpu-control-provider-adapter`" in documented
    for kind, names in declarations.items():
        assert f"{kind}s" in documented
        for name, create_if_missing in names.items():
            assert f"`{name}`" in documented
            if create_if_missing is not None:
                assert f"`create_if_missing={create_if_missing}`" in documented


def test_runpod_relay_uses_signed_tool_path_and_one_use_claim() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert '@api.post("/internal/runpod/v1/proxy")' not in source
    assert 'verified_tool == "runpod_queue_request"' in source
    assert 'claim_key = f"runpod:{run_id}"' in source
    assert 'skip_if_exists=True' in source
    assert 'record.get("job_id") != job_id' in source
    assert '"owner_binding_sha256": _submission_binding(owner)' in source
    assert 'operation == "receipt"' in source


def test_runpod_adapter_uses_the_generated_provider_catalog_endpoint() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert "from provider_catalog import PROVIDER_ROUTES" in source
    assert 'RUNPOD_ENDPOINT_ID = PROVIDER_ROUTES["runpod_gpu"]["endpoint_id"]' in source
    assert 'RUNPOD_ENDPOINT_ID = "wwlos460xbfw5q"' not in source


def test_custom_training_adapter_forwards_bounded_artifact_chunk_arguments() -> None:
    source = ADAPTER.read_text(encoding="utf-8")
    assert "from custom_training_tool_args import lifecycle_arguments" in source
    assert "custom_args = lifecycle_arguments(tool, arguments, plan=plan)" in source
