"""Guard the optional local CLI credential's source-validation boundary."""
from __future__ import annotations

import ast
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = REPOSITORY_ROOT / "src" / "gpu_control"
SETTING = "GITHUB_TOKEN"


def _reads_environment_setting(tree: ast.AST, setting: str) -> bool:
    os_aliases = {"os"}
    environ_aliases = {"environ"}
    getenv_aliases = {"getenv"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for imported in node.names:
                if imported.name == "os":
                    os_aliases.add(imported.asname or imported.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for imported in node.names:
                if imported.name == "environ":
                    environ_aliases.add(imported.asname or imported.name)
                elif imported.name == "getenv":
                    getenv_aliases.add(imported.asname or imported.name)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            function = node.func
            if node.args[0].value != setting:
                continue
            if isinstance(function, ast.Name) and function.id in getenv_aliases:
                return True
            if isinstance(function, ast.Attribute):
                if function.attr == "getenv" and isinstance(function.value, ast.Name):
                    if function.value.id in os_aliases:
                        return True
                if function.attr == "get":
                    if isinstance(function.value, ast.Name) and function.value.id in environ_aliases:
                        return True
                    if (isinstance(function.value, ast.Attribute) and
                            function.value.attr == "environ" and
                            isinstance(function.value.value, ast.Name) and
                            function.value.value.id in os_aliases):
                        return True
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            if node.slice.value != setting:
                continue
            if isinstance(node.value, ast.Name) and node.value.id in environ_aliases:
                return True
            if (isinstance(node.value, ast.Attribute) and node.value.attr == "environ" and
                    isinstance(node.value.value, ast.Name) and
                    node.value.value.id in os_aliases):
                return True
    return False


def test_optional_github_token_has_one_local_core_reader() -> None:
    readers = []
    for path in sorted(CORE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if _reads_environment_setting(tree, SETTING):
            readers.append(path.relative_to(CORE_ROOT).as_posix())

    assert readers == ["source.py"]


def test_source_ownership_scanner_covers_literal_environment_access_forms() -> None:
    sources = (
        "import os\nos.getenv('GITHUB_TOKEN')",
        "import os as operating\noperating.getenv('GITHUB_TOKEN')",
        "from os import getenv\ngetenv('GITHUB_TOKEN')",
        "from os import getenv as read_setting\nread_setting('GITHUB_TOKEN')",
        "import os\nos.environ.get('GITHUB_TOKEN')",
        "from os import environ\nenviron.get('GITHUB_TOKEN')",
        "from os import environ as env\nenv.get('GITHUB_TOKEN')",
        "import os\nos.environ['GITHUB_TOKEN']",
        "from os import environ as env\nenv['GITHUB_TOKEN']",
    )
    for source in sources:
        assert _reads_environment_setting(ast.parse(source), SETTING), source
