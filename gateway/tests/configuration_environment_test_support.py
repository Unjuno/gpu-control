"""Static environment-read helpers shared by Gateway configuration tests."""
import ast
from pathlib import Path

REGISTRY_SETTINGS = {"GATEWAY_WORKLOADS_JSON", "GATEWAY_WORKLOADS_FILE"}
LOCAL_CPU_POLICY_PATH = "GATEWAY_LOCAL_CPU_POLICY_FILE"


def _settings_environment_names(gateway_root, artifact_capacity_environment_names):
    path = gateway_root / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    settings = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Settings"
    )
    factory = next(
        node for node in settings.body
        if isinstance(node, ast.FunctionDef) and node.name == "from_environment"
    )
    names = {
        node.args[0].value for node in ast.walk(factory)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
        node.func.attr == "get" and isinstance(node.func.value, ast.Name) and
        node.func.value.id == "e" and node.args and isinstance(node.args[0], ast.Constant) and
        isinstance(node.args[0].value, str)
    }
    names.update(artifact_capacity_environment_names)
    return names


def _settings_all_environment_names(
    gateway_root,
    artifact_capacity_environment_names,
    unintegrated_authorization_environment,
):
    names = _settings_environment_names(gateway_root, artifact_capacity_environment_names)
    names.update(unintegrated_authorization_environment)
    path = gateway_root / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    settings = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "Settings"
    )
    factory = next(
        node for node in settings.body
        if isinstance(node, ast.FunctionDef) and node.name == "from_environment"
    )
    names.update(
        node.args[1].value for node in ast.walk(factory)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "_read_bool_environment" and len(node.args) > 1 and
        isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)
    )
    return names


def _is_os_environ(node, os_module_names=None):
    os_module_names = {"os"} if os_module_names is None else os_module_names
    return (isinstance(node, ast.Attribute) and node.attr == "environ" and
            isinstance(node.value, ast.Name) and node.value.id in os_module_names)


def _process_environment_aliases(tree):
    os_modules = {"os"}
    environ_names = set()
    getenv_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    os_modules.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                if alias.name == "*":
                    environ_names.add("environ")
                    getenv_names.add("getenv")
                elif alias.name == "environ":
                    environ_names.add(alias.asname or alias.name)
                elif alias.name == "getenv":
                    getenv_names.add(alias.asname or alias.name)
    return os_modules, environ_names, getenv_names


def _reads_process_environment(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    os_modules, environ_names, getenv_names = _process_environment_aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if ((node.attr == "environ" and node.value.id in os_modules) or
                    (node.attr == "getenv" and node.value.id in os_modules)):
                return True
        if isinstance(node, ast.Name) and node.id in environ_names | getenv_names:
            return True
    return False


def _process_environment_accesses(tree):
    os_modules, environ_names, getenv_names = _process_environment_aliases(tree)
    accesses = []
    for node in ast.walk(tree):
        if _is_os_environ(node, os_modules):
            accesses.append(node)
        elif (isinstance(node, ast.Attribute) and node.attr == "getenv" and
              isinstance(node.value, ast.Name) and node.value.id in os_modules):
            accesses.append(node)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
              node.func.id in getenv_names):
            accesses.append(node)
        elif isinstance(node, ast.Name) and node.id in environ_names:
            accesses.append(node)
    return accesses


def _is_environment_binding(node, os_module_names=None):
    if _is_os_environ(node, os_module_names):
        return True
    return (isinstance(node, ast.IfExp) and
            (_is_environment_binding(node.body, os_module_names) or
             _is_environment_binding(node.orelse, os_module_names)))


def _environment_aliases(tree, parameter_names=()):
    aliases = set()
    aliases.update(parameter_names)
    os_module_names, imported_environment_names, _ = _process_environment_aliases(tree)
    aliases.update(imported_environment_names)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_environment_binding(node.value, os_module_names):
            aliases.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif (isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.AST) and
              _is_environment_binding(node.value, os_module_names) and
              isinstance(node.target, ast.Name)):
            aliases.add(node.target.id)
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in aliases:
                targets = {target.id for target in node.targets if isinstance(target, ast.Name)}
            elif (isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.Name) and
                  node.value.id in aliases and isinstance(node.target, ast.Name)):
                targets = {node.target.id}
            else:
                continue
            new_aliases = targets - aliases
            if new_aliases:
                aliases.update(new_aliases)
                changed = True
    return aliases


def _environment_reads(path, names):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    os_module_names, _, imported_getenv_names = _process_environment_aliases(tree)
    explicit_environment_parameters = {
        argument.arg
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "from_environment"
        for argument in node.args.args
        if argument.arg == "environment"
    }
    aliases = _environment_aliases(tree, explicit_environment_parameters)
    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            setting = node.args[0].value
            if setting in names and (
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "get" and
                     ((isinstance(node.func.value, ast.Name) and node.func.value.id in aliases) or
                      _is_os_environ(node.func.value, os_module_names))) or
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "getenv" and
                     isinstance(node.func.value, ast.Name) and node.func.value.id in os_module_names) or
                    (isinstance(node.func, ast.Name) and node.func.id in imported_getenv_names)):
                reads.add(setting)
        if (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and
                node.slice.value in names and
                ((isinstance(node.value, ast.Name) and node.value.id in aliases) or
                 _is_os_environ(node.value, os_module_names))):
            reads.add(node.slice.value)
    return reads
