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


def test_dedicated_artifact_filesystem_fixture_has_one_owner():
    test_directory = Path(__file__).parent
    support = test_directory / "dedicated_filesystem_test_support.py"
    owned_helpers = {"stat_with_distinct_artifact_device", "fake_dedicated_artifact_filesystem",
                     "create_artifact_probe_directory"}
    definitions = defaultdict(list)

    for path in sorted(test_directory.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in owned_helpers:
                definitions[node.name].append(path.name)

    assert definitions == {name: [support.name] for name in sorted(owned_helpers)}, (
        "Dedicated artifact filesystem fixtures must have one implementation "
        "in dedicated_filesystem_test_support.py; found " + repr(dict(definitions))
    )

    guard = Path(__file__)
    legacy_copies = [path.name for path in test_directory.glob("*.py")
        if path not in {support, guard} and
        "fake_dedicated_filesystem(" in path.read_text(encoding="utf-8")]
    assert legacy_copies == [], (
        "Gateway tests must use the named dedicated artifact filesystem fixture: "
        + ", ".join(legacy_copies)
    )

    duplicated_stat_spoofs = []
    for path in sorted(test_directory.glob("*.py")):
        if path in {support, guard}:
            continue
        source = path.read_text(encoding="utf-8")
        if "st_dev=2" in source or "st_dev = 2" in source:
            duplicated_stat_spoofs.append(path.name)
    assert duplicated_stat_spoofs == [], (
        "Dedicated-filesystem device spoofing must be implemented only by "
        "dedicated_filesystem_test_support.py; found "
        + ", ".join(duplicated_stat_spoofs)
    )
