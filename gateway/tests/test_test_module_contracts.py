"""Guard the Gateway test-module structure against silent test shadowing."""

import ast
from collections import defaultdict
from pathlib import Path


def test_gateway_test_modules_define_each_top_level_test_once():
    test_directory = Path(__file__).parent
    duplicates = []

    for path in sorted(test_directory.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        locations = defaultdict(list)
        for node in tree.body:
            is_function = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            if is_function and node.name.startswith("test_"):
                locations[node.name].append(node.lineno)

        duplicates.extend(
            f"{path.name}:{name} at lines {lines}"
            for name, lines in locations.items()
            if len(lines) > 1
        )

    assert duplicates == [], (
        "Gateway test functions with the same top-level name overwrite earlier "
        "definitions during Python module loading:\n" + "\n".join(duplicates)
    )
