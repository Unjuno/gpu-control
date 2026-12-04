"""Guard the optional local CLI credential's source-validation boundary."""
from __future__ import annotations

import ast
from pathlib import Path

from _architecture_support import _environment_reads


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = REPOSITORY_ROOT / "src" / "gpu_control"
SETTING = "GITHUB_TOKEN"


def test_optional_github_token_has_one_local_core_reader() -> None:
    readers = []
    for path in sorted(CORE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if SETTING in _environment_reads(tree):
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
        "import os\nenv = os.environ\nenv.get('GITHUB_TOKEN')",
        "import os\nread_setting = os.getenv\nread_setting('GITHUB_TOKEN')",
        "import os\nos.getenv(key='GITHUB_TOKEN')",
        "import os\nos.environ.get(key='GITHUB_TOKEN')",
    )
    for source in sources:
        assert SETTING in _environment_reads(ast.parse(source)), source


def test_environment_scanner_marks_dynamic_keys_and_mapping_parameters() -> None:
    dynamic = ast.parse("import os\nkey = setting_name()\nos.getenv(key)")
    assert _environment_reads(dynamic) == {"<dynamic-env-key:3>"}

    mapping = ast.parse(
        "def read(event, env):\n    alias = env\n    return alias['GITHUB_TOKEN']"
    )
    assert _environment_reads(mapping, mapping_function="read") == {SETTING}

    expanded = ast.parse("import os\noptions = get_options()\nos.getenv(**options)")
    assert _environment_reads(expanded) == {"<dynamic-env-key:3>"}
