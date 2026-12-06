from __future__ import annotations

import ast

from _architecture_support import GATEWAY_PACKAGE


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
    workload_path = GATEWAY_PACKAGE / "workload_config.py"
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

def test_gateway_owner_identity_derivation_has_one_authority() -> None:
    owners = {
        "auth.py": {"verify", "authenticate"},
        "external_oidc.py": {"verify"},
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

def test_gateway_pkce_s256_derivation_has_one_authority() -> None:
    consumers = {
        "external_oidc.py": "login",
        "local_oauth.py": "token",
    }
    violations = []
    for filename, function_name in consumers.items():
        path = GATEWAY_PACKAGE / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "oauth_pkce"
            and any(alias.name == "s256_code_challenge" for alias in node.names)
            for node in ast.walk(tree)
        )
        function = next((
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == function_name
        ), None)
        calls_owner = function is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "s256_code_challenge"
            for node in ast.walk(function)
        )
        local_encoding = function is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in {"hashlib", "base64"}
            for node in ast.walk(function)
        )
        if not imports_owner or not calls_owner or local_encoding:
            violations.append(f"{filename}:{function_name}")

    assert violations == [], (
        "Gateway PKCE flows must share the canonical S256 derivation: "
        + ", ".join(violations)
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
    assert ("experiment_capabilities", "build_capabilities") in api_imports
    invoke = next(node for node in api_tree.body
                  if isinstance(node, ast.FunctionDef) and node.name == "invoke")
    assert any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
               node.func.id == "build_capabilities" for node in ast.walk(invoke))

    capabilities_path = GATEWAY_PACKAGE / "experiment_capabilities.py"
    capabilities_tree = ast.parse(
        capabilities_path.read_text(encoding="utf-8"), filename=str(capabilities_path))
    definitions = {
        node.name for node in capabilities_tree.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef))
    }
    assert "build_capabilities" in definitions
