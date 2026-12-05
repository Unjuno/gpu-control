"""Shared AST inspection for Modal configuration ownership tests."""
from __future__ import annotations

import ast
from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class EnvironmentAccesses:
    reads: frozenset[str]
    handoffs: tuple[str | None, ...]


def scan_environment_accesses(tree: ast.AST) -> EnvironmentAccesses:
    """Find statically named process-environment reads and whole-env handoffs."""
    os_names, environ_names, getenv_names, assignments = _environment_aliases(tree)
    constant_collections = _constant_collections(assignments)
    reads = _literal_reads(tree, os_names, environ_names | {"environ"}, getenv_names,
                           constant_collections)
    handoffs = _process_environment_handoffs(tree, os_names, environ_names)
    return EnvironmentAccesses(frozenset(reads), tuple(handoffs))


def environment_reads(path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return set(scan_environment_accesses(tree).reads)


def process_environment_handoffs(tree: ast.AST) -> list[str | None]:
    return list(scan_environment_accesses(tree).handoffs)


def dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else None
    return None


def _environment_aliases(tree):
    os_names = {"os"}
    environ_names: set[str] = set()
    getenv_names: set[str] = set()
    assignments = [node for node in ast.walk(tree) if isinstance(node, (ast.Assign, ast.AnnAssign))]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            os_names.update(alias.asname or alias.name for alias in node.names if alias.name == "os")
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                local_name = alias.asname or alias.name
                if alias.name == "environ":
                    environ_names.add(local_name)
                elif alias.name == "getenv":
                    getenv_names.add(local_name)

    changed = True
    while changed:
        changed = False
        for node in assignments:
            value = node.value
            targets = _target_names(node)
            is_environment = (
                isinstance(value, ast.Attribute) and value.attr == "environ" and
                isinstance(value.value, ast.Name) and value.value.id in os_names
            ) or (isinstance(value, ast.Name) and value.id in environ_names)
            is_getenv = (
                isinstance(value, ast.Attribute) and value.attr == "getenv" and
                isinstance(value.value, ast.Name) and value.value.id in os_names
            ) or (isinstance(value, ast.Name) and value.id in getenv_names)
            if is_environment and not targets <= environ_names:
                environ_names.update(targets)
                changed = True
            if is_getenv and not targets <= getenv_names:
                getenv_names.update(targets)
                changed = True
    return os_names, environ_names, getenv_names, assignments


def _target_names(node):
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return set().union(*(_names(target) for target in targets))


def _names(target):
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        return set().union(*(_names(item) for item in target.elts))
    return set()


def _constant_collections(assignments):
    result = {}
    for node in assignments:
        value = node.value
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in {"set", "frozenset"} and len(value.args) == 1:
            value = value.args[0]
        if not isinstance(value, (ast.Set, ast.Tuple, ast.List)):
            continue
        items = {item.value for item in value.elts
                 if isinstance(item, ast.Constant) and isinstance(item.value, str)}
        if items:
            for name in _target_names(node):
                result[name] = items
    return result


def _literal_reads(tree, os_names, environ_names, getenv_names, constant_collections):
    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            target = node.func.value if isinstance(node.func, ast.Attribute) else None
            reads_environment = (
                isinstance(node.func, ast.Name) and node.func.id in getenv_names
            ) or (
                isinstance(node.func, ast.Attribute) and node.func.attr == "getenv" and
                isinstance(node.func.value, ast.Name) and node.func.value.id in os_names
            ) or (
                isinstance(node.func, ast.Attribute) and node.func.attr in {"get", "pop", "setdefault"} and
                ((isinstance(target, ast.Name) and target.id in environ_names) or
                 (isinstance(target, ast.Attribute) and target.attr == "environ" and
                  isinstance(target.value, ast.Name) and target.value.id in os_names))
            )
            if reads_environment and isinstance(node.args[0].value, str):
                reads.add(node.args[0].value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "integer" and
                node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str) and
                node.args[0].value.startswith("OWNER_TRAINING_")):
            reads.add(node.args[0].value)
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            value = node.value
            if isinstance(value, ast.Name) and value.id in environ_names:
                reads.add(node.slice.value)
            elif (isinstance(value, ast.Attribute) and value.attr == "environ" and
                  isinstance(value.value, ast.Name) and value.value.id in os_names):
                reads.add(node.slice.value)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.In):
            left, right = node.left, node.comparators[0]
            right_is_environment = (
                isinstance(right, ast.Name) and right.id in environ_names
            ) or (
                isinstance(right, ast.Attribute) and right.attr == "environ" and
                isinstance(right.value, ast.Name) and right.value.id in os_names
            )
            if isinstance(left, ast.Constant) and isinstance(left.value, str) and right_is_environment:
                reads.add(left.value)
        if isinstance(node, ast.DictComp) and len(node.generators) == 1:
            generator = node.generators[0]
            target = generator.target
            if not (isinstance(target, (ast.Tuple, ast.List)) and len(target.elts) == 2 and
                    isinstance(target.elts[0], ast.Name)):
                continue
            key_name = target.elts[0].id
            if not _iterates_environment(generator.iter, os_names, environ_names):
                continue
            for condition in generator.ifs:
                if (isinstance(condition, ast.Compare) and len(condition.ops) == 1 and
                        isinstance(condition.ops[0], ast.In) and isinstance(condition.left, ast.Name) and
                        condition.left.id == key_name and len(condition.comparators) == 1 and
                        isinstance(condition.comparators[0], ast.Name)):
                    reads.update(constant_collections.get(condition.comparators[0].id, ()))
    return reads


def _iterates_environment(source, os_names, environ_names):
    return (
        isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and
        source.func.attr == "items" and not source.args and
        isinstance(source.func.value, ast.Attribute) and source.func.value.attr == "environ" and
        isinstance(source.func.value.value, ast.Name) and source.func.value.value.id in os_names
    ) or (
        isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and
        source.func.attr == "items" and not source.args and
        isinstance(source.func.value, ast.Name) and source.func.value.id in environ_names
    )


def _process_environment_handoffs(tree, os_names, environ_names):
    handoffs = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
            is_process_environment = (
                isinstance(argument, ast.Attribute) and argument.attr == "environ" and
                isinstance(argument.value, ast.Name) and argument.value.id in os_names
            ) or (isinstance(argument, ast.Name) and argument.id in environ_names)
            if is_process_environment:
                handoffs.append(dotted_name(node.func))
                break
    return handoffs


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("configuration ownership manifest contains duplicate keys")
        result[key] = value
    return result


_CONFIGURATION_OWNERSHIP_PATH = (
    Path(__file__).parents[1] / "contracts" / "modal-environment-ownership.json"
)
CONFIGURATION_OWNERSHIP = json.loads(
    _CONFIGURATION_OWNERSHIP_PATH.read_text(encoding="utf-8"),
    object_pairs_hook=_unique_json_object,
)
SETTING_OWNERS = CONFIGURATION_OWNERSHIP["settings"]
PROCESS_ENVIRONMENT_HANDOFF_OWNERS = {
    name: set(modules)
    for name, modules in CONFIGURATION_OWNERSHIP["process_environment_handoffs"].items()
}
