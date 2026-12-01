"""Protect the dependency direction between the reusable core and hosts."""
from __future__ import annotations

import ast
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
CORE_PACKAGE = REPOSITORY_ROOT / "src" / "gpu_control"
GATEWAY_PACKAGE = REPOSITORY_ROOT / "gateway" / "gpu_gateway"
HEX_SYNTAX_OWNER = CORE_PACKAGE / "hex.py"
UTC_TIMESTAMP_OWNER = CORE_PACKAGE / "utc_timestamp.py"
JSON_OBJECT_OWNER = CORE_PACKAGE / "json_object.py"
TEXT_CONTRACT_OWNER = CORE_PACKAGE / "text_contract.py"
CONTAINER_RUNTIME_OWNER = CORE_PACKAGE / "container_runtime.py"
PRICING_OWNER = CORE_PACKAGE / "pricing.py"
RUNPOD_PROVIDER_ROOT = CORE_PACKAGE / "providers"
JSON_OBJECT_CONTRACT_MODULES = {
    CORE_PACKAGE / "execution.py",
    CORE_PACKAGE / "lifecycle.py",
    CORE_PACKAGE / "results.py",
    CORE_PACKAGE / "providers" / "finalization.py",
    CORE_PACKAGE / "providers" / "runpod_log_results.py",
    CORE_PACKAGE / "providers" / "runpod_v1.py",
    CORE_PACKAGE / "providers" / "runpod_v2.py",
    CORE_PACKAGE / "workload_contracts" / "orbitune_canary.py",
}
WORKLOAD_PAYLOAD_ROOTS = (
    REPOSITORY_ROOT / "workloads",
    REPOSITORY_ROOT / "sites" / "gpu-control-sites" / "modal" / "provider_runtime" / "workloads",
)
CONTROL_PLANE_IMPORT_ROOTS = {"gpu_control", "gpu_gateway", "gpu_control_sites"}
CONTROL_PATTERN_MARKERS = (
    r"\0", r"\x00", r"\x01", r"\x1f", r"\x7f",
    r"\u0000", r"\u0001", r"\u001f", r"\u007f",
    "[:cntrl:]", r"\p{c}",
)
PROVIDER_IDENTIFIER_PATTERN = r"^[a-z0-9][a-z0-9_.-]{0,63}$"


class _ControlPlaneTextVisitor(ast.NodeVisitor):
    def __init__(self, relative: str) -> None:
        self.relative = relative
        self.scope: list[str] = []
        self.trim_calls: dict[tuple[str, str], int] = {}
        self.alternate_checks: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id == "ord":
            self.alternate_checks.append(f"{self.relative}:{node.lineno} calls ord()")
        if isinstance(node.func, ast.Attribute):
            if node.func.attr in {"isprintable", "isspace"}:
                self.alternate_checks.append(
                    f"{self.relative}:{node.lineno} calls str.{node.func.attr}()"
                )
            if node.func.attr == "strip":
                key = (self.relative, ".".join(self.scope))
                self.trim_calls[key] = self.trim_calls.get(key, 0) + 1
            is_re_pattern_call = (
                isinstance(node.func.value, ast.Name)
                and node.func.value.id == "re"
                and node.func.attr in {"compile", "fullmatch", "match", "search"}
            )
            if is_re_pattern_call and node.args:
                pattern = node.args[0]
                if isinstance(pattern, ast.Constant) and isinstance(pattern.value, str):
                    lowered = pattern.value.lower()
                    has_control = any(
                        ord(character) < 32 or ord(character) == 127
                        for character in pattern.value
                    )
                    if has_control or any(marker in lowered for marker in CONTROL_PATTERN_MARKERS):
                        self.alternate_checks.append(
                            f"{self.relative}:{node.lineno} embeds an ASCII control range in a regex"
                        )
        self.generic_visit(node)


def _provider_identifier_pattern_lines(tree: ast.AST) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == PROVIDER_IDENTIFIER_PATTERN
    ]


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def _control_plane_imports(path: Path) -> set[str]:
    """Return control-plane roots used by import statements or literal loaders."""
    def imported_name_argument(call: ast.Call) -> ast.AST | None:
        if call.args:
            return call.args[0]
        return next((keyword.value for keyword in call.keywords
                     if keyword.arg == "name"), None)

    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = set()
    importlib_names = {"importlib"}
    builtin_names = {"builtins"}
    dynamic_import_functions = {"__import__"}

    def assigned_names(target: ast.AST) -> set[str]:
        if isinstance(target, ast.Name):
            return {target.id}
        if isinstance(target, (ast.Tuple, ast.List)):
            return set().union(*(assigned_names(item) for item in target.elts))
        return set()

    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".", 1)[0])
                if alias.name == "importlib":
                    importlib_names.add(alias.asname or "importlib")
                elif alias.name == "builtins":
                    builtin_names.add(alias.asname or "builtins")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module.split(".", 1)[0])
                for alias in node.names:
                    if node.module == "importlib" and alias.name == "import_module":
                        dynamic_import_functions.add(alias.asname or "import_module")
                    elif node.module == "builtins" and alias.name == "__import__":
                        dynamic_import_functions.add(alias.asname or "__import__")
            elif node.level:
                modules.update(alias.name.split(".", 1)[0] for alias in node.names)

    # Follow one simple assignment level. Full Python data-flow analysis would
    # imply a sandbox guarantee that this source guard does not provide.
    for node in nodes:
        if isinstance(node, ast.Assign):
            targets = set().union(*(assigned_names(target) for target in node.targets))
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            targets = assigned_names(node.target)
            value = node.value
        else:
            continue
        if isinstance(value, ast.Name):
            if value.id in importlib_names:
                importlib_names.update(targets)
            if value.id in builtin_names:
                builtin_names.update(targets)
            if value.id in dynamic_import_functions:
                dynamic_import_functions.update(targets)
        elif isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
            if value.value.id in importlib_names and value.attr == "import_module":
                dynamic_import_functions.update(targets)
            if value.value.id in builtin_names and value.attr == "__import__":
                dynamic_import_functions.update(targets)

    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        imported_name = None
        if isinstance(node.func, ast.Name) and node.func.id in dynamic_import_functions:
            imported_name = imported_name_argument(node)
        elif (isinstance(node.func, ast.Attribute) and
              node.func.attr == "__import__" and
              isinstance(node.func.value, ast.Name) and
              node.func.value.id in builtin_names):
            imported_name = imported_name_argument(node)
        elif (isinstance(node.func, ast.Attribute) and
              node.func.attr == "import_module" and
              isinstance(node.func.value, ast.Name) and
              node.func.value.id in importlib_names):
            imported_name = imported_name_argument(node)

        if isinstance(imported_name, ast.Constant) and isinstance(imported_name.value, str):
            modules.add(imported_name.value.split(".", 1)[0])
    return modules & CONTROL_PLANE_IMPORT_ROOTS


def _python_module_graph(package_root: Path, package_name: str) -> dict[str, set[str]]:
    """Return explicit runtime imports between implementation modules.

    Package ``__init__.py`` files are omitted because they are public API
    aggregation points, not implementation modules. Imports guarded by
    ``TYPE_CHECKING`` describe annotations only and do not create runtime
    dependencies.
    """
    modules = {}
    for path in sorted(package_root.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        relative = path.relative_to(package_root).with_suffix("")
        module_name = package_name + "." + ".".join(relative.parts)
        modules[module_name] = path

    graph = {module_name: set() for module_name in modules}
    for module_name, path in modules.items():
        parent_package = module_name.rpartition(".")[0]
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                graph[module_name].update(
                    alias.name for alias in node.names if alias.name in modules
                )
                continue
            if not isinstance(node, ast.ImportFrom) or _inside_type_checking_block(node, tree):
                continue
            if node.level:
                package_parts = parent_package.split(".")
                base_parts = package_parts[: len(package_parts) - node.level + 1]
                base = ".".join(base_parts)
                target = f"{base}.{node.module}" if node.module else base
                if target in modules:
                    graph[module_name].add(target)
                if node.module is None:
                    graph[module_name].update(
                        f"{target}.{alias.name}"
                        for alias in node.names
                        if f"{target}.{alias.name}" in modules
                    )
                elif target in modules:
                    graph[module_name].update(
                        f"{target}.{alias.name}"
                        for alias in node.names
                        if f"{target}.{alias.name}" in modules
                    )
            elif node.module:
                if node.module in modules:
                    graph[module_name].add(node.module)
                graph[module_name].update(
                    f"{node.module}.{alias.name}"
                    for alias in node.names
                    if f"{node.module}.{alias.name}" in modules
                )
    return graph


def _inside_type_checking_block(target: ast.AST, tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        is_type_checking = (
            isinstance(test, ast.Name) and test.id == "TYPE_CHECKING"
        ) or (
            isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
        )
        if is_type_checking and any(
            child is target for statement in node.body for child in ast.walk(statement)
        ):
            return True
    return False


def _find_import_cycle(graph: dict[str, set[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    active: list[str] = []

    def visit(module: str) -> list[str] | None:
        state[module] = 1
        active.append(module)
        for dependency in sorted(graph[module]):
            if state.get(dependency) == 1:
                return [*active[active.index(dependency):], dependency]
            if not state.get(dependency):
                cycle = visit(dependency)
                if cycle:
                    return cycle
        active.pop()
        state[module] = 2
        return None

    for module in sorted(graph):
        if not state.get(module):
            cycle = visit(module)
            if cycle:
                return cycle
    return None


def test_reusable_core_does_not_depend_on_gateway_or_site_hosts() -> None:
    forbidden_prefixes = ("gpu_gateway", "provider_runtime")
    violations = []
    for path in sorted(CORE_PACKAGE.rglob("*.py")):
        for module in sorted(_imported_modules(path)):
            if any(module == prefix or module.startswith(prefix + ".")
                   for prefix in forbidden_prefixes):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports {module}")

    assert violations == [], "Reusable gpu_control package must not depend on host apps:\n" + "\n".join(violations)


def test_reusable_core_implementation_imports_are_acyclic() -> None:
    graph = _python_module_graph(CORE_PACKAGE, "gpu_control")
    assert _find_import_cycle(graph) is None


def test_runpod_error_consumers_do_not_import_versioned_exception() -> None:
    violations = []
    for path in sorted(RUNPOD_PROVIDER_ROOT.glob("*.py")):
        if path.name in {"__init__.py", "runpod_v2.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module != "runpod_v2":
                continue
            if any(alias.name == "RunPodV2Error" for alias in node.names):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports RunPodV2Error from runpod_v2")

    assert violations == [], (
        "Shared RunPod error consumers must import the provider-neutral error owner:\n"
        + "\n".join(violations)
    )


def test_runpod_v1_and_v2_use_one_mapping_shape_validator() -> None:
    for name in (
        "runpod_v1.py",
        "runpod_v2.py",
        "runpod_inventory_probe.py",
        "runpod_reconciliation.py",
    ):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        local_validators = [
            node.name for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_require_mapping"
        ]
        imports_shared_validator = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "object_contracts"
            and any(alias.name == "require_mapping" for alias in node.names)
            for node in ast.walk(tree)
        )
        calls_shared_validator = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "require_mapping"
            for node in ast.walk(tree)
        )
        assert not local_validators and imports_shared_validator and calls_shared_validator, (
            f"{name} must use object_contracts.require_mapping and preserve its "
            "RunPodError at the provider boundary"
        )


def test_shared_runpod_lifecycle_does_not_import_a_concrete_versioned_client() -> None:
    shared_adapter = CORE_PACKAGE / "providers" / "runpod_adapter.py"
    tree = ast.parse(shared_adapter.read_text(encoding="utf-8"), filename=str(shared_adapter))
    imported_v2 = [node.module for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom) and node.module == "runpod_v2"]
    assert imported_v2 == [], "Shared lifecycle must not depend on the REST v2 module"


def test_shared_runpod_evidence_does_not_import_versioned_compatibility_names() -> None:
    shared_modules = {
        CORE_PACKAGE / "providers" / "runpod_adapter.py",
        CORE_PACKAGE / "providers" / "runpod_pricing.py",
        CORE_PACKAGE / "providers" / "runpod_v1.py",
    }
    versioned_names = {"PublishedImageEvidence", "RunPodCompletionLaunch", "translate_pod_status"}
    violations = []
    for path in sorted(shared_modules):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module != "runpod_v2":
                continue
            if versioned_names.intersection(alias.name for alias in node.names):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports versioned shared contracts")
    assert violations == [], "Shared RunPod contracts must use their neutral owner:\n" + "\n".join(violations)


def test_runpod_price_evidence_does_not_own_rest_v2_payload_operations() -> None:
    pricing = CORE_PACKAGE / "providers" / "runpod_pricing.py"
    tree = ast.parse(pricing.read_text(encoding="utf-8"), filename=str(pricing))
    versioned_imports = [
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "runpod_v2"
    ]
    assert versioned_imports == [], (
        "Catalog price evidence must not depend on REST v2 payload/response code; "
        "compose those contracts in runpod_v2_pricing.py"
    )


def test_runpod_pricing_lanes_share_catalog_offer_normalization() -> None:
    for name in ("runpod_pricing.py", "runpod_current_pricing.py"):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_shared_selector = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_catalog_offer"
            and any(alias.name == "select_runpod_catalog_offer" for alias in node.names)
            for node in ast.walk(tree)
        )
        calls_shared_selector = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "select_runpod_catalog_offer"
            for node in ast.walk(tree)
        )
        assert imports_shared_selector and calls_shared_selector, (
            f"{name} must use the shared RunPod catalog offer normalizer; "
            "caller-specific availability and datacenter policies stay local"
        )


def test_runpod_v1_and_v2_inventory_probe_names_share_one_implementation() -> None:
    from gpu_control.providers.runpod_inventory_probe import RunPodInventoryProbe, RunPodOccupancyProbe
    from gpu_control.providers.runpod_v1_adapter import RunPodV1InventoryProbe, RunPodV1OccupancyProbe
    from gpu_control.providers.runpod_v2_current_adapter import RunPodV2InventoryProbe, RunPodV2OccupancyProbe

    assert RunPodV1InventoryProbe is RunPodV2InventoryProbe is RunPodInventoryProbe
    assert RunPodV1OccupancyProbe is RunPodV2OccupancyProbe is RunPodOccupancyProbe


def test_workload_payloads_do_not_import_control_plane_packages() -> None:
    violations = []
    for root in WORKLOAD_PAYLOAD_ROOTS:
        for path in sorted(root.rglob("*.py")):
            for module in sorted(_control_plane_imports(path)):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports {module}")

    assert violations == [], (
        "Workload payloads must remain separate from trusted control-plane code:\n"
        + "\n".join(violations)
    )


def test_workload_import_guard_detects_control_plane_imports(tmp_path: Path) -> None:
    payload = tmp_path / "payload.py"
    payload.write_text(
        "import torch\nfrom orbitune.model import OrbituneGPT\n"
        "from gpu_gateway.providers import run_experiment\n"
        "from .gpu_control import policy\n",
        encoding="utf-8",
    )

    assert _control_plane_imports(payload) == {"gpu_control", "gpu_gateway"}


def test_workload_import_guard_detects_literal_dynamic_control_plane_imports(tmp_path: Path) -> None:
    payload = tmp_path / "payload.py"
    payload.write_text(
        "import importlib as loader\n"
        "from importlib import import_module as load_module\n"
        "import builtins as runtime\n"
        "from builtins import __import__ as builtin_import\n"
        "loader_alias = loader\n"
        "function_alias = load_module\n"
        "builtin_alias = runtime.__import__\n"
        "loader.import_module('torch')\n"
        "loader.import_module('gpu_gateway.providers')\n"
        "loader.import_module(name='gpu_control.dynamic')\n"
        "loader_alias.import_module('gpu_control_sites.alias')\n"
        "load_module('gpu_control.policy')\n"
        "function_alias('gpu_gateway.function_alias')\n"
        "runtime.__import__('gpu_control_sites.worker')\n"
        "builtin_alias(name='gpu_gateway.builtin_alias')\n"
        "__import__('gpu_gateway.registry')\n"
        "__import__(name='gpu_gateway.backends')\n"
        "builtin_import('gpu_control.source')\n",
        encoding="utf-8",
    )

    assert _control_plane_imports(payload) == {
        "gpu_control", "gpu_control_sites", "gpu_gateway",
    }


def test_gateway_backend_contracts_and_factory_keep_dependency_direction() -> None:
    graph = _python_module_graph(GATEWAY_PACKAGE, "gpu_gateway")
    assert graph["gpu_gateway.backend_contracts"] == set()
    assert "gpu_gateway.backends" not in graph["gpu_gateway.local_backend"]
    assert "gpu_gateway.registry" not in graph["gpu_gateway.backends"]
    assert "gpu_gateway.backends" not in graph["gpu_gateway.backend_factory"]


def test_gateway_implementation_imports_are_acyclic() -> None:
    graph = _python_module_graph(GATEWAY_PACKAGE, "gpu_gateway")
    assert _find_import_cycle(graph) is None


def test_gateway_local_owner_auth_and_oauth_have_separate_owners() -> None:
    owner_path = GATEWAY_PACKAGE / "local_owner_auth.py"
    oauth_path = GATEWAY_PACKAGE / "local_oauth.py"
    owner_tree = ast.parse(owner_path.read_text(encoding="utf-8"), filename=str(owner_path))
    oauth_tree = ast.parse(oauth_path.read_text(encoding="utf-8"), filename=str(oauth_path))

    def methods(tree: ast.Module, class_name: str) -> set[str]:
        owner = next(node for node in tree.body
                     if isinstance(node, ast.ClassDef) and node.name == class_name)
        return {node.name for node in owner.body if isinstance(node, ast.FunctionDef)}

    owner_methods = methods(owner_tree, "LocalOwnerAuth")
    oauth_methods = methods(oauth_tree, "LocalOAuth")
    assert {"configured", "bootstrap_admin", "login", "session", "logout"} <= owner_methods
    assert {"register_client", "authorization_details", "authorize", "token",
            "revoke", "verify_access", "discovery"} <= oauth_methods
    assert not {"bootstrap_admin", "login", "session", "logout"} & oauth_methods
    assert not {"register_client", "authorize", "token", "revoke", "verify_access"} & owner_methods

    auth_http = (GATEWAY_PACKAGE / "auth_http.py").read_text(encoding="utf-8")
    assert "auth.owner_auth.session(" in auth_http
    assert "auth.local.session(" not in auth_http

    token_owner = GATEWAY_PACKAGE / "opaque_token.py"
    token_owner_tree = ast.parse(token_owner.read_text(encoding="utf-8"), filename=str(token_owner))
    assert {node.name for node in token_owner_tree.body if isinstance(node, ast.FunctionDef)} == {
        "digest_opaque_token",
    }
    for path in (owner_path, oauth_path):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert any(
            isinstance(node, ast.ImportFrom)
            and node.module == "opaque_token"
            and any(alias.name == "digest_opaque_token" for alias in node.names)
            for node in ast.walk(tree)
        )
        assert not any(
            isinstance(node, ast.FunctionDef) and node.name == "_sha"
            for node in tree.body
        )


def test_gateway_external_oidc_owns_remote_token_and_browser_flow() -> None:
    auth_path = GATEWAY_PACKAGE / "auth.py"
    oidc_path = GATEWAY_PACKAGE / "external_oidc.py"
    cookies_path = GATEWAY_PACKAGE / "auth_cookies.py"
    auth_tree = ast.parse(auth_path.read_text(encoding="utf-8"), filename=str(auth_path))
    oidc_tree = ast.parse(oidc_path.read_text(encoding="utf-8"), filename=str(oidc_path))
    cookie_tree = ast.parse(cookies_path.read_text(encoding="utf-8"), filename=str(cookies_path))

    def methods(tree: ast.Module, class_name: str) -> set[str]:
        owner = next(node for node in tree.body
                     if isinstance(node, ast.ClassDef) and node.name == class_name)
        return {node.name for node in owner.body if isinstance(node, ast.FunctionDef)}

    oidc_methods = methods(oidc_tree, "ExternalOIDC")
    assert {"decode", "verify", "session", "login", "callback"} <= oidc_methods
    auth_imports = {
        alias.name
        for node in ast.walk(auth_tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    auth_imports.update(
        node.module or ""
        for node in ast.walk(auth_tree)
        if isinstance(node, ast.ImportFrom)
    )
    assert not {"httpx", "jwt", "cryptography.fernet"} & auth_imports
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "external_oidc"
        and any(alias.name == "ExternalOIDC" for alias in node.names)
        for node in ast.walk(auth_tree)
    )
    cookie_values = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in cookie_tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    }
    assert cookie_values == {
        "SESSION": "gpu_gateway_session",
        "OIDC_LOGIN_STATE": "gpu_gateway_login",
    }
    for path in (auth_path, oidc_path, GATEWAY_PACKAGE / "auth_http.py"):
        text = path.read_text(encoding="utf-8")
        assert '"gpu_gateway_session"' not in text
        assert '"gpu_gateway_login"' not in text


def test_gateway_provider_domain_tests_use_the_canonical_runtime() -> None:
    gateway_tests = Path(__file__).parents[1] / "gateway" / "tests"
    compatibility_names = {
        "kaggle_backend", "huggingface_space_backend", "huggingface_artifacts",
        "kaggle_bridge", "orbitune_workload",
    }
    offenders = []
    for path in sorted(gateway_tests.glob("test_*.py")):
        if path.name == "test_provider_runtime_compat.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.module and any(
                    node.module == f"gpu_gateway.{name}" for name in compatibility_names
                ):
                    offenders.append(f"{path.name}:{node.lineno}: {node.module}")
                if node.module == "gpu_gateway":
                    offenders.extend(
                        f"{path.name}:{node.lineno}: gpu_gateway.{alias.name}"
                        for alias in node.names if alias.name in compatibility_names
                    )
            elif isinstance(node, ast.Import):
                offenders.extend(
                    f"{path.name}:{node.lineno}: {alias.name}"
                    for alias in node.names
                    if any(alias.name == f"gpu_gateway.{name}" for name in compatibility_names)
                )
    assert offenders == [], (
        "Provider domain tests must exercise gpu_gateway._provider_runtime; "
        "legacy import paths belong only to the compatibility contract suite:\n"
        + "\n".join(offenders)
    )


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


def test_gateway_runpod_account_lease_store_access_has_one_coordinator() -> None:
    lease_store_operations = {
        "reserve_provider_account_lease",
        "bind_provider_account_lease_challenge",
        "reserve_provider_account_lease_with_submission_intent",
        "read_provider_account_lease_for_run",
        "transition_provider_account_lease",
        "transition_provider_account_lease_for_run",
        "finish_run_after_provider_cleanup",
        "finish_run_after_pre_submission_abort",
        "release_provider_account_lease",
    }
    direct_store_operations = []
    coordinator_name = "runpod_account_lease_coordinator.py"
    store_name = "provider_account_lease_store.py"
    for path in sorted(GATEWAY_PACKAGE.glob("*.py")):
        if path.name in {coordinator_name, store_name}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
                    node.func.attr in lease_store_operations):
                direct_store_operations.append(f"{path.name}:{node.func.attr}")
    assert direct_store_operations == []
    coordinator_path = GATEWAY_PACKAGE / "runpod_account_lease_coordinator.py"
    coordinator_tree = ast.parse(
        coordinator_path.read_text(encoding="utf-8"), filename=str(coordinator_path))
    coordinator_store_operations = {
        node.func.attr for node in ast.walk(coordinator_tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "lease_store"
    }
    assert {
        "reserve_provider_account_lease_with_submission_intent",
        "read_provider_account_lease_for_run",
        "transition_provider_account_lease_for_run",
        "finish_run_after_provider_cleanup",
        "finish_run_after_pre_submission_abort",
    } <= coordinator_store_operations
    coordinator_class = next(
        node for node in coordinator_tree.body
        if isinstance(node, ast.ClassDef) and node.name == "RunPodAccountLeaseCoordinator"
    )
    coordinator_methods = {node.name for node in coordinator_class.body
                           if isinstance(node, ast.FunctionDef)}
    assert {"transition", "activate_for_handle", "cleanup_context",
            "finish_after_provider_cleanup", "finish_pre_submission_abort"} <= coordinator_methods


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


def test_import_cycle_detector_reports_a_concrete_path() -> None:
    graph = {"a": {"b"}, "b": {"c"}, "c": {"a"}}
    assert _find_import_cycle(graph) == ["a", "b", "c", "a"]


def test_provider_controller_keeps_the_contract_error_import_compatible() -> None:
    from gpu_control.providers.base import ProviderContractError as ContractError
    from gpu_control.providers.controller import ProviderContractError as ControllerError

    assert ControllerError is ContractError


def test_control_plane_hex_syntax_has_one_python_owner() -> None:
    runtime_sources = [*CORE_PACKAGE.rglob("*.py"), *GATEWAY_PACKAGE.rglob("*.py")]
    duplicates = [
        str(path.relative_to(REPOSITORY_ROOT))
        for path in sorted(runtime_sources)
        if path != HEX_SYNTAX_OWNER and "[0-9a-f]" in path.read_text(encoding="utf-8")
    ]

    assert duplicates == [], (
        "Python control-plane lowercase-hex syntax must come from gpu_control.hex:\n"
        + "\n".join(duplicates)
    )


def test_utc_timestamp_parsing_and_formatting_have_one_owner() -> None:
    direct_codec_calls = []
    for path in sorted({*CORE_PACKAGE.rglob("*.py"), *GATEWAY_PACKAGE.rglob("*.py")}):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr == "fromisoformat":
                direct_codec_calls.append(path.relative_to(REPOSITORY_ROOT))
            if node.func.attr == "utcoffset":
                direct_codec_calls.append(path.relative_to(REPOSITORY_ROOT))
            if (
                node.func.attr == "replace"
                and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and node.func.value.func.attr == "isoformat"
            ):
                direct_codec_calls.append(path.relative_to(REPOSITORY_ROOT))

    assert direct_codec_calls and set(direct_codec_calls) == {
        UTC_TIMESTAMP_OWNER.relative_to(REPOSITORY_ROOT)
    }, (
        "Python control-plane UTC timestamps must use gpu_control.utc_timestamp; "
        "duplicate UTC validation, parsing, or Z formatting found in:\n"
        + "\n".join(map(str, direct_codec_calls))
    )


def test_control_plane_json_decoder_has_one_owner() -> None:
    direct_loads = []
    for path in sorted({JSON_OBJECT_OWNER, *JSON_OBJECT_CONTRACT_MODULES}):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "loads"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "json"
            ):
                direct_loads.append(path.relative_to(REPOSITORY_ROOT))

    assert direct_loads == [JSON_OBJECT_OWNER.relative_to(REPOSITORY_ROOT)], (
        "Control-plane and provider API JSON must "
        "use gpu_control.json_object; duplicate decoders found in:\n"
        + "\n".join(map(str, direct_loads))
    )


def test_control_plane_text_has_one_owner() -> None:
    consumers = (
        CORE_PACKAGE / "execution.py",
        CORE_PACKAGE / "results.py",
        CORE_PACKAGE / "providers" / "controller.py",
        CORE_PACKAGE / "providers" / "finalization.py",
        CORE_PACKAGE / "providers" / "runpod_reconciliation.py",
        CORE_PACKAGE / "human_authorization.py",
        CORE_PACKAGE / "paid_authorization.py",
        CORE_PACKAGE / "capabilities.py",
        CORE_PACKAGE / "workloads.py",
    )
    definitions = []
    local_trim_calls = {}
    local_alternate_text_checks = []
    allowed_local_trim_calls = {
        "execution.py": {
            "_validate_pricing_evidence": 1,
            "build_approved_execution_plan": 8,
        },
        "capabilities.py": {"CapabilityEvidence.__post_init__": 1},
        "providers/finalization.py": {"_parse_utc": 2},
    }
    for path in sorted(CORE_PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        definitions.extend(
            path.relative_to(REPOSITORY_ROOT)
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "require_control_text"
        )

        if path not in consumers:
            continue
        relative = path.relative_to(CORE_PACKAGE).as_posix()
        visitor = _ControlPlaneTextVisitor(relative)
        visitor.visit(tree)
        local_trim_calls.update(visitor.trim_calls)
        local_alternate_text_checks.extend(visitor.alternate_checks)

    expected_trim_calls = {
        (path, scope): count
        for path, scopes in allowed_local_trim_calls.items()
        for scope, count in scopes.items()
    }
    assert local_trim_calls == expected_trim_calls, (
        "Trimmed control-plane text must delegate to gpu_control.text_contract; "
        "only the listed normalizers and timestamp/OS-list contracts have distinct semantics. "
        f"Found {local_trim_calls!r}"
    )
    assert not local_alternate_text_checks, (
        "ASCII control-character checks must not be reimplemented in consumers: "
        + "; ".join(local_alternate_text_checks)
    )

    assert definitions == [TEXT_CONTRACT_OWNER.relative_to(REPOSITORY_ROOT)], (
        "Trimmed control-plane text must have one implementation in gpu_control.text_contract"
    )
    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if path == CORE_PACKAGE / "providers" / "finalization.py":
            owner_module = "base"
            owner_name = "require_provider_job_id"
        else:
            owner_module = "text_contract"
            owner_name = "require_control_text"
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == owner_module
            and any(alias.name == owner_name for alias in node.names)
            for node in ast.walk(tree)
        )
        calls_owner = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == owner_name
            for node in ast.walk(tree)
        )
        local_ord_checks = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "ord"
        ]
        assert imports_owner and calls_owner and not local_ord_checks, (
            f"{path.relative_to(REPOSITORY_ROOT)} must delegate control text "
            "to gpu_control.text_contract"
        )


def test_control_plane_text_guard_rejects_alternate_checks() -> None:
    tree = ast.parse(
        """
import re
def validate(value):
    if not value.isprintable():
        return False
    return re.fullmatch(r\"[^\\x00-\\x1f]+\", value)
"""
    )
    visitor = _ControlPlaneTextVisitor("synthetic_consumer.py")
    visitor.visit(tree)

    assert any("str.isprintable" in finding for finding in visitor.alternate_checks)
    assert any("ASCII control range" in finding for finding in visitor.alternate_checks)


def test_provider_adapter_identity_contract_has_one_shared_owner() -> None:
    providers = CORE_PACKAGE / "providers"
    owners = {
        "require_adapter_provider": providers / "base.py",
        "require_provider_job_id": providers / "base.py",
        "is_canonical_provider_identifier": CORE_PACKAGE / "validation.py",
    }
    definitions: dict[str, list[Path]] = {name: [] for name in owners}
    legacy_helpers = {"_adapter_provider", "_require_provider_match", "_require_job_id"}
    duplicates = []
    for path in sorted(CORE_PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in definitions:
                    definitions[node.name].append(path)
                if node.name in legacy_helpers:
                    duplicates.append(f"{path.relative_to(REPOSITORY_ROOT)}:{node.name}")

    assert definitions == {name: [path] for name, path in owners.items()}
    assert not duplicates, "duplicate provider identity checks found: " + ", ".join(duplicates)

    duplicate_grammars = []
    for path in sorted(CORE_PACKAGE.rglob("*.py")):
        if path == owners["is_canonical_provider_identifier"]:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        duplicate_grammars.extend(
            f"{path.relative_to(REPOSITORY_ROOT)}:{line}"
            for line in _provider_identifier_pattern_lines(tree)
        )
    assert not duplicate_grammars, (
        "the canonical provider identifier regex must not be copied outside "
        "gpu_control.validation: " + ", ".join(duplicate_grammars)
    )

    for name, path in (
        ("require_adapter_provider", providers / "controller.py"),
        ("require_adapter_provider", providers / "finalization.py"),
        ("require_provider_job_id", providers / "controller.py"),
        ("require_provider_job_id", providers / "finalization.py"),
        ("is_canonical_provider_identifier", providers / "base.py"),
        ("is_canonical_provider_identifier", providers / "finalization.py"),
        ("is_canonical_provider_identifier", CORE_PACKAGE / "execution.py"),
        ("is_canonical_provider_identifier", CORE_PACKAGE / "human_authorization.py"),
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        owner_module = "validation" if name == "is_canonical_provider_identifier" else "base"
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == owner_module
            and any(alias.name == name for alias in node.names)
            for node in ast.walk(tree)
        )
        calls_owner = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == name
            for node in ast.walk(tree)
        )
        assert imports_owner and calls_owner, (
            f"{path.relative_to(REPOSITORY_ROOT)} must consume shared {name}"
        )


def test_provider_identifier_guard_rejects_duplicate_regex_literals() -> None:
    tree = ast.parse(
        'import re\nOTHER_PROVIDER_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")\n'
    )
    assert _provider_identifier_pattern_lines(tree) == [2]


def test_repository_owned_cpu_lanes_share_one_container_hardening_policy() -> None:
    runtime_sources = [
        *CORE_PACKAGE.rglob("*.py"),
        *GATEWAY_PACKAGE.rglob("*.py"),
        *(REPOSITORY_ROOT / "project_control").rglob("*.py"),
    ]
    duplicates = []
    for path in sorted(runtime_sources):
        if path == CONTAINER_RUNTIME_OWNER:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "container_hardening_args"
            for node in ast.walk(tree)
        ):
            duplicates.append(path.relative_to(REPOSITORY_ROOT))

    assert duplicates == [], (
        "Repository-owned CPU container isolation must use "
        "gpu_control.container_runtime:\n" + "\n".join(map(str, duplicates))
    )

    runner = (REPOSITORY_ROOT / "project_control" / "runner.py").read_text(encoding="utf-8")
    backend = (GATEWAY_PACKAGE / "local_backend.py").read_text(encoding="utf-8")
    assert "from gpu_control.container_runtime import container_hardening_args" in runner
    assert "from gpu_control.container_runtime import container_hardening_args" in backend


def test_provider_finalization_uses_the_core_result_payload_validators() -> None:
    finalization = CORE_PACKAGE / "providers" / "finalization.py"
    tree = ast.parse(finalization.read_text(encoding="utf-8"), filename=str(finalization))
    local_validators = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    } & {"_require_exact_keys", "_require_text", "_validate_text"}
    assert local_validators == set()
    imported_from_results = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level == 2 and node.module == "results"
        for alias in node.names
    }
    assert {"ResultContractError", "validate_result_text"} <= imported_from_results


def test_versioned_object_contracts_share_exact_key_validation() -> None:
    contract_modules = [
        CORE_PACKAGE / "execution.py",
        CORE_PACKAGE / "lifecycle.py",
        CORE_PACKAGE / "results.py",
        CORE_PACKAGE / "providers" / "finalization.py",
    ]
    owners = []
    missing_imports = []
    for path in contract_modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        owners.extend(
            path.relative_to(REPOSITORY_ROOT).as_posix()
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in {"_require_exact_keys", "require_exact_result_keys"}
        )
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module == "object_contracts"
            and node.level in {1, 2}
            for alias in node.names
        }
        if "require_exact_keys" not in imports:
            missing_imports.append(path.relative_to(REPOSITORY_ROOT).as_posix())

    assert owners == [], "Exact-key validator copies remain in: " + ", ".join(owners)
    assert missing_imports == [], (
        "Versioned object contracts must import gpu_control.object_contracts: "
        + ", ".join(missing_imports)
    )

    owner_tree = ast.parse(
        (CORE_PACKAGE / "object_contracts.py").read_text(encoding="utf-8")
    )
    assert sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "require_exact_keys"
        for node in ast.walk(owner_tree)
    ) == 1


def test_runpod_positive_decimal_parsing_has_one_owner() -> None:
    provider_sources = sorted((CORE_PACKAGE / "providers").glob("runpod*.py"))
    direct_decimal_parsers = []
    for path in provider_sources:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if (
                node.func.id == "Decimal"
                and node.args
                and isinstance(node.args[0], ast.Call)
                and isinstance(node.args[0].func, ast.Name)
                and node.args[0].func.id == "str"
            ):
                direct_decimal_parsers.append(path)

    assert direct_decimal_parsers == [], (
        "RunPod decimal conversion must use gpu_control.pricing.parse_positive_decimal; "
        "local Decimal(str(...)) found in:\n"
        + "\n".join(path.relative_to(REPOSITORY_ROOT).as_posix() for path in direct_decimal_parsers)
    )

    tree = ast.parse(PRICING_OWNER.read_text(encoding="utf-8"), filename=str(PRICING_OWNER))
    parser_owners = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "parse_positive_decimal"
    ]
    assert len(parser_owners) == 1


def test_plan_and_receipt_decimal_strings_share_strict_price_parsing() -> None:
    contract_modules = [CORE_PACKAGE / "execution.py", CORE_PACKAGE / "lifecycle.py"]
    duplicate_helpers = []
    missing_imports = []
    for path in contract_modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        duplicate_helpers.extend(
            f"{path.relative_to(REPOSITORY_ROOT).as_posix()}:{node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_parse_decimal_string"
        )
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module == "pricing"
            and node.level == 1
            for alias in node.names
        }
        if "parse_positive_decimal_string" not in imports:
            missing_imports.append(path.relative_to(REPOSITORY_ROOT).as_posix())

    assert duplicate_helpers == [], "Local decimal string parsers remain: " + ", ".join(duplicate_helpers)
    assert missing_imports == [], (
        "Plan and lifecycle contracts must use gpu_control.pricing: "
        + ", ".join(missing_imports)
    )


def test_provider_contract_timestamp_formatting_has_one_error_mapper() -> None:
    owners = CORE_PACKAGE / "providers" / "base.py"
    consumers = [
        CORE_PACKAGE / "providers" / "controller.py",
        CORE_PACKAGE / "providers" / "finalization.py",
    ]
    owner_tree = ast.parse(owners.read_text(encoding="utf-8"), filename=str(owners))
    owner_functions = [
        node
        for node in ast.walk(owner_tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "format_provider_utc_timestamp"
    ]
    assert len(owner_functions) == 1

    violations = []
    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        local_formatters = [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in {"_format_utc", "format_provider_utc_timestamp"}
        ]
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module == "base"
            and node.level == 1
            for alias in node.names
        }
        if local_formatters or "format_provider_utc_timestamp" not in imports:
            violations.append(path.relative_to(REPOSITORY_ROOT).as_posix())

    assert violations == [], (
        "Provider-boundary timestamp formatting must use providers.base: "
        + ", ".join(violations)
    )
