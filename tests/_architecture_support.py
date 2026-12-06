"""Shared source scanners and graph helpers for architecture boundary tests."""

from __future__ import annotations

import ast

from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

CORE_PACKAGE = REPOSITORY_ROOT / "src" / "gpu_control"

GATEWAY_PACKAGE = REPOSITORY_ROOT / "gateway" / "gpu_gateway"

HEX_SYNTAX_OWNER = CORE_PACKAGE / "hex.py"

SIGNATURE_ENCODING_OWNER = CORE_PACKAGE / "signature_encoding.py"

UTC_TIMESTAMP_OWNER = CORE_PACKAGE / "utc_timestamp.py"

JSON_OBJECT_OWNER = CORE_PACKAGE / "json_object.py"

CONTAINER_RUNTIME_OWNER = CORE_PACKAGE / "container_runtime.py"

PRICING_OWNER = CORE_PACKAGE / "pricing.py"

RUNPOD_PROVIDER_ROOT = CORE_PACKAGE / "providers"

JSON_OBJECT_CONTRACT_MODULES = {
    GATEWAY_PACKAGE / "external_oidc.py",
    GATEWAY_PACKAGE / "experiment_api.py",
    GATEWAY_PACKAGE / "http_inputs.py",
    GATEWAY_PACKAGE / "app.py",
    GATEWAY_PACKAGE / "auth.py",
    GATEWAY_PACKAGE / "local_backend.py",
    GATEWAY_PACKAGE / "admission.py",
    GATEWAY_PACKAGE / "workload_config.py",
    GATEWAY_PACKAGE / "backends.py",
    GATEWAY_PACKAGE / "provider_challenge.py",
    REPOSITORY_ROOT / "project_control" / "runner.py",
    CORE_PACKAGE / "execution.py",
    CORE_PACKAGE / "lifecycle.py",
    CORE_PACKAGE / "results.py",
    CORE_PACKAGE / "providers" / "finalization.py",
    CORE_PACKAGE / "providers" / "runpod_log_results.py",
    CORE_PACKAGE / "providers" / "runpod_v1.py",
    CORE_PACKAGE / "providers" / "runpod_v2.py",
    CORE_PACKAGE / "source.py",
    CORE_PACKAGE / "workload_contracts" / "orbitune_canary.py",
}

WORKLOAD_PAYLOAD_ROOTS = (
    REPOSITORY_ROOT / "workloads",
    REPOSITORY_ROOT / "sites" / "gpu-control-sites" / "modal" / "provider_runtime" / "workloads",
)

CONTROL_PLANE_IMPORT_ROOTS = {"gpu_control", "gpu_gateway", "gpu_control_sites"}


def _python_private_api_violations(
    tree: ast.AST,
    filename: str,
    package_prefix: str,
    *,
    allowed_private_imports: frozenset[tuple[int, str | None, tuple[str, ...]]] = frozenset(),
) -> list[str]:
    """Find cross-module private imports and private attribute access in one package."""
    violations = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            private_names = tuple(alias.name for alias in node.names if alias.name.startswith("_"))
            same_package = (
                node.level > 0 or node.module == package_prefix or
                bool(node.module and node.module.startswith(package_prefix + "."))
            )
            if (same_package and private_names and
                    (node.level, node.module, private_names) not in allowed_private_imports):
                violations.append(
                    f"{filename}:{node.lineno} imports private names {list(private_names)}"
                )
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            receiver = node.value
            if isinstance(receiver, ast.Name) and receiver.id in {"self", "cls"}:
                continue
            if (isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Name)
                    and receiver.func.id == "super"):
                continue
            violations.append(
                f"{filename}:{node.lineno} accesses private API {ast.unparse(node)}"
            )
    return violations

def _environment_reads(tree: ast.AST, *, mapping_function: str | None = None) -> set[str]:
    """Return literal environment keys read through Python's common APIs.

    This is a source inventory aid, not a Python data-flow or security proof.
    Nonliteral keys are returned as line-tagged entries so the inventory guard
    fails closed until a reviewer updates the owner table deliberately.
    """
    os_names = {"os"}
    environ_names = {"environ"}
    getenv_names = {"getenv"}
    mapping_names: set[str] = set()

    def names(target: ast.AST) -> set[str]:
        if isinstance(target, ast.Name):
            return {target.id}
        if isinstance(target, (ast.Tuple, ast.List)):
            return set().union(*(names(item) for item in target.elts))
        return set()

    def os_attribute(node: ast.AST, attribute: str) -> bool:
        return (isinstance(node, ast.Attribute) and node.attr == attribute
                and isinstance(node.value, ast.Name) and node.value.id in os_names)

    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Import):
            os_names.update(alias.asname or alias.name for alias in node.names
                             if alias.name == "os")
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                if alias.name == "environ":
                    environ_names.add(alias.asname or alias.name)
                elif alias.name == "getenv":
                    getenv_names.add(alias.asname or alias.name)
        elif (mapping_function and isinstance(node, ast.FunctionDef)
              and node.name == mapping_function and len(node.args.args) > 1):
            mapping_names.add(node.args.args[1].arg)

    # Track simple local aliases, such as `env = os.environ`, without attempting
    # to infer mutations, control flow, or arbitrary expressions.
    for _ in range(len(nodes) + 1):
        changed = False
        for node in nodes:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "os":
                        name = alias.asname or alias.name
                        if name not in os_names:
                            os_names.add(name)
                            changed = True
                continue
            if isinstance(node, ast.Assign):
                targets = set().union(*(names(target) for target in node.targets))
                value = node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = names(node.target), node.value
            else:
                continue
            if os_attribute(value, "environ") or (
                isinstance(value, ast.Name) and value.id in environ_names
            ):
                aliases = environ_names
            elif os_attribute(value, "getenv") or (
                isinstance(value, ast.Name) and value.id in getenv_names
            ):
                aliases = getenv_names
            elif isinstance(value, ast.Name) and value.id in mapping_names:
                aliases = mapping_names
            else:
                continue
            new_names = targets - aliases
            aliases.update(new_names)
            changed |= bool(new_names)
        if not changed:
            break

    reads: set[str] = set()
    for node in nodes:
        key: ast.AST | None = None
        if isinstance(node, ast.Subscript):
            if os_attribute(node.value, "environ") or (
                isinstance(node.value, ast.Name) and node.value.id in environ_names | mapping_names
            ):
                key = node.slice
        elif isinstance(node, ast.Call) and node.args:
            function = node.func
            environment_get = (
                isinstance(function, ast.Attribute) and function.attr == "get" and (
                    os_attribute(function.value, "environ") or
                    (isinstance(function.value, ast.Name) and
                     function.value.id in environ_names | mapping_names)
                )
            )
            getenv = os_attribute(function, "getenv") or (
                isinstance(function, ast.Name) and function.id in getenv_names
            )
            if environment_get or getenv:
                key = node.args[0]
        elif isinstance(node, ast.Call):
            function = node.func
            environment_get = (
                isinstance(function, ast.Attribute) and function.attr == "get" and (
                    os_attribute(function.value, "environ") or
                    (isinstance(function.value, ast.Name) and
                     function.value.id in environ_names | mapping_names)
                )
            )
            getenv = os_attribute(function, "getenv") or (
                isinstance(function, ast.Name) and function.id in getenv_names
            )
            if environment_get or getenv:
                key = next((keyword.value for keyword in node.keywords
                            if keyword.arg == "key"), None)
                if key is None:
                    key = next((keyword.value for keyword in node.keywords
                                if keyword.arg is None), None)
        if key is not None:
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                reads.add(key.value)
            else:
                reads.add(f"<dynamic-env-key:{key.lineno}>")
    return reads

def _import_roots(path: Path, roots: set[str]) -> set[str]:
    """Return selected module prefixes used by imports or literal loaders."""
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
                modules.add(alias.name)
                if alias.name == "importlib":
                    importlib_names.add(alias.asname or "importlib")
                elif alias.name == "builtins":
                    builtin_names.add(alias.asname or "builtins")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module)
                for alias in node.names:
                    modules.add(f"{node.module}.{alias.name}")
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
            modules.add(imported_name.value)
    return {
        root for root in roots
        if any(module == root or module.startswith(root + ".") for module in modules)
    }


def _control_plane_imports(path: Path) -> set[str]:
    """Return control-plane roots used by import statements or literal loaders."""
    return _import_roots(path, CONTROL_PLANE_IMPORT_ROOTS)

def _python_module_graph(
    package_root: Path,
    package_name: str,
    *,
    excluded_roots: tuple[Path, ...] = (),
) -> dict[str, set[str]]:
    """Return explicit runtime imports between implementation modules.

    Package ``__init__.py`` files are omitted because they are public API
    aggregation points, not implementation modules. Imports guarded by
    ``TYPE_CHECKING`` describe annotations only and do not create runtime
    dependencies.
    """
    modules = {}
    for path in sorted(package_root.rglob("*.py")):
        if any(path.is_relative_to(root) for root in excluded_roots):
            continue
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
