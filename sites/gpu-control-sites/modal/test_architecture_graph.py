"""Build and verify the Modal adapter import graph."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest


def _modal_import_graph(modal_root: Path) -> dict[str, set[str]]:
    """Build the static import graph packaged by the Modal adapter."""
    sources = [path for path in modal_root.glob("*.py") if not path.name.startswith("test_")]
    sources.extend(path for path in (modal_root / "provider_runtime").glob("*.py"))
    modules = {}
    for path in sources:
        relative = path.relative_to(modal_root).with_suffix("")
        name = ".".join(relative.parts).removesuffix(".__init__")
        modules[name] = path
    graph = {name: set() for name in modules}
    for name, path in modules.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                graph[name].update(alias.name for alias in node.names if alias.name in modules)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    package = name.rpartition(".")[0]
                    parts = package.split(".") if package else []
                    if node.level > 1:
                        parts = parts[:-(node.level - 1)]
                    base = ".".join([*parts, *(node.module.split(".") if node.module else [])])
                else:
                    base = node.module or ""
                if base in modules:
                    graph[name].add(base)
                else:
                    graph[name].update(
                        f"{base}.{alias.name}" for alias in node.names
                        if f"{base}.{alias.name}" in modules
                    )
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
                  isinstance(node.func.value, ast.Name) and node.func.value.id == "importlib" and
                  node.func.attr == "import_module" and node.args and
                  isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                imported = node.args[0].value
                if imported in modules:
                    graph[name].add(imported)
    return graph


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


def test_modal_runtime_import_graph_is_acyclic() -> None:
    _assert_acyclic(_modal_import_graph(Path(__file__).parent))


def test_modal_import_cycle_check_reports_the_dependency_path() -> None:
    with pytest.raises(AssertionError, match=r"a -> b -> a"):
        _assert_acyclic({"a": {"b"}, "b": {"a"}})


def test_modal_lifecycle_tests_share_one_dictionary_double() -> None:
    modal_root = Path(__file__).parent
    consumers = (
        "test_provider_adapter_auth.py",
        "test_provider_adapter_submission.py",
        "test_provider_adapter_runpod.py",
        "test_custom_training_lifecycle.py",
        "test_map_training_backend.py",
    )
    violations = []
    for filename in consumers:
        path = modal_root / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_shared_double = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "test_modal_support"
            and any(alias.name == "FakeModalDict" for alias in node.names)
            for node in ast.walk(tree)
        )
        local_put = any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "put"
            for node in ast.walk(tree)
        )
        if not imports_shared_double or local_put:
            violations.append(filename)

    assert violations == [], (
        "Modal lifecycle tests must use the shared FakeModalDict contract and "
        "must not duplicate put(): " + ", ".join(violations)
    )


def test_literal_dynamic_local_imports_are_included_but_external_imports_are_not(tmp_path: Path) -> None:
    (tmp_path / "adapter.py").write_text(
        'import importlib\nimportlib.import_module("runtime_config")\n'
        'importlib.import_module("huggingface_hub")\n', encoding="utf-8",
    )
    (tmp_path / "runtime_config.py").write_text("VALUE = 1\n", encoding="utf-8")
    graph = _modal_import_graph(tmp_path)
    assert graph["adapter"] == {"runtime_config"}
