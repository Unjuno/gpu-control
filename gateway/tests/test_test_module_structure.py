"""Guard Gateway test collection, suite assignment, and architecture-test ownership."""

import ast
from collections import Counter, defaultdict
from pathlib import Path

def test_gateway_architecture_tests_share_one_source_loader():
    test_directory = Path(__file__).parent
    consumers = (
        "test_experiment_api_architecture.py",
        "test_provider_observation_architecture.py",
    )
    helper_owners = []
    for path in test_directory.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if any(
            isinstance(node, ast.FunctionDef) and node.name == "gateway_module_tree"
            for node in tree.body
        ):
            helper_owners.append(path.name)
    assert helper_owners == ["gateway_architecture_test_support.py"]

    for filename in consumers:
        source = (test_directory / filename).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=filename)
        assert any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gateway_architecture_test_support"
            and any(alias.name == "gateway_module_tree" for alias in node.names)
            for node in tree.body
        ), f"{filename} must use the shared Gateway source loader"
        assert not any(
            isinstance(node, ast.FunctionDef) and node.name == "_tree"
            for node in tree.body
        ), f"{filename} must not define a local Gateway source loader"

def test_gateway_ci_manifests_assign_every_test_module_once():
    repository_root = Path(__file__).resolve().parents[2]
    test_directory = Path(__file__).resolve().parent
    manifest_directory = test_directory / "ci"
    suite_manifests = (
        "provider-runtime.txt",
        "api-contracts.txt",
        "postgres-contracts.txt",
    )
    assigned = []

    for manifest_name in suite_manifests:
        manifest = manifest_directory / manifest_name
        entries = [
            line.strip()
            for line in manifest.read_text(encoding="utf-8").splitlines()
        ]
        assert entries and all(entries), f"{manifest} must contain nonempty paths"
        for entry in entries:
            path = repository_root / entry
            assert path.is_file(), f"{manifest} refers to missing test module {entry}"
            assert (
                path.parent == test_directory
                and path.name.startswith("test_")
                and path.suffix == ".py"
            ), (
                f"{manifest} contains a path outside Gateway test modules: {entry}"
            )
        assigned.extend(entries)

    opt_in_manifest = manifest_directory / "opt-in.txt"
    opt_in_entries = {}
    duplicate_opt_in_entries = []
    for line_number, line in enumerate(
        opt_in_manifest.read_text(encoding="utf-8").splitlines(), start=1
    ):
        path, separator, reason = line.partition("\t")
        assert separator and path.strip() and reason.strip(), (
            f"{opt_in_manifest}:{line_number} must contain a path and a reason separated by a tab"
        )
        if path.strip() in opt_in_entries:
            duplicate_opt_in_entries.append(path.strip())
        opt_in_entries[path.strip()] = reason.strip()
    assert duplicate_opt_in_entries == [], (
        f"{opt_in_manifest} assigns opt-in modules more than once: {sorted(duplicate_opt_in_entries)}"
    )

    all_modules = {
        path.relative_to(repository_root).as_posix()
        for path in test_directory.glob("test_*.py")
    }
    assignment_counts = Counter(assigned)
    duplicated = sorted(entry for entry, count in assignment_counts.items() if count != 1)
    assert duplicated == [], f"Gateway CI suite manifests assign modules more than once: {duplicated}"
    assert not (set(assigned) & set(opt_in_entries)), (
        "Opt-in test modules must not also run in routine CI"
    )

    listed = set(assigned) | set(opt_in_entries)
    assert listed == all_modules, (
        "Every Gateway test module must belong to exactly one routine CI suite "
        "or have a documented "
        f"opt-in reason. Missing: {sorted(all_modules - listed)}; stale: {sorted(listed - all_modules)}"
    )

    workflow = (repository_root / ".github/workflows/gateway-ci.yml").read_text(
        encoding="utf-8"
    )
    for manifest_name in suite_manifests:
        command = f"$(cat gateway/tests/ci/{manifest_name})"
        assert command in workflow, (
            f"Gateway CI must expand {manifest_name} into the test command"
        )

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

def test_gateway_test_modules_do_not_repeat_identical_test_implementations():
    test_directory = Path(__file__).parent
    owners = {}
    duplicates = []

    for path in sorted(test_directory.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            is_function = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            if not is_function or not node.name.startswith("test_"):
                continue
            implementation = ast.dump(node, include_attributes=False)
            key = (node.name, implementation)
            previous = owners.get(key)
            if previous is not None and previous != path.name:
                duplicates.append(
                    f"{node.name}: identical implementations in "
                    f"{previous} and {path.name}"
                )
            else:
                owners[key] = path.name

    assert duplicates == [], (
        "Gateway test cases with the same name and implementation must have "
        "one owning module:\n" + "\n".join(duplicates)
    )
