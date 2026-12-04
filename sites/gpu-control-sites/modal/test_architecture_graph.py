"""Static graph builder for Modal adapter packaging and repository-map checks."""

from __future__ import annotations

import ast
from pathlib import Path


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
