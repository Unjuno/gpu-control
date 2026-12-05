"""Guard the Gateway test-module structure against silent test shadowing."""

import ast
from collections import Counter, defaultdict
from pathlib import Path

from canonical_payload_test_support import canonical_payload_bytes
from gpu_control.canonical_json import canonical_json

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


def test_runtime_role_modules_share_one_postgresql_setup_owner():
    test_directory = Path(__file__).parent
    support = ast.parse(
        (test_directory / "database_runtime_roles_test_support.py").read_text(
            encoding="utf-8"
        )
    )
    support_functions = {
        node.name for node in support.body if isinstance(node, ast.FunctionDef)
    }
    assert {
        "runtime_role_store",
        "runtime_role_store_with_preexisting_grants",
    } <= support_functions

    for filename, fixture_name in (
        ("test_database_runtime_roles.py", "runtime_role_store_with_preexisting_grants"),
        ("test_database_runtime_store_paths.py", "runtime_role_store"),
    ):
        tree = ast.parse((test_directory / filename).read_text(encoding="utf-8"))
        imported_fixtures = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "database_runtime_roles_test_support"
            for alias in node.names
        }
        assert fixture_name in imported_fixtures, filename
        assert not any(
            isinstance(node, ast.FunctionDef) and node.name == "runtime_role_store"
            for node in tree.body
        ), f"{filename} must not define a second PostgreSQL role setup"
        assert not any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "initialize"
            for node in ast.walk(tree)
        ), f"{filename} must use the shared schema setup fixture"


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


def test_dedicated_artifact_filesystem_fixture_has_one_owner():
    test_directory = Path(__file__).parent
    support = test_directory / "dedicated_filesystem_test_support.py"
    owned_helpers = {"stat_with_distinct_artifact_device", "fake_dedicated_artifact_filesystem"}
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


def test_signed_payload_fixtures_share_the_production_canonical_json_owner():
    test_directory = Path(__file__).parent
    consumers = (
        "test_candidate_result_read.py",
        "test_candidate_receipts.py",
        "test_credit_authorization_bridge.py",
        "test_paid_authorization_bridge.py",
    )
    value = {"nested": {"b": 2, "a": 1}, "float": 1.5}
    assert canonical_payload_bytes(value) == canonical_json(value).encode("ascii")
    for filename in consumers:
        source = (test_directory / filename).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=filename)
        assert "canonical_payload_test_support" in source
        assert not any(
            isinstance(node, ast.FunctionDef) and node.name == "_canonical"
            for node in tree.body
        ), f"{filename} must not define a local canonical JSON encoder"
