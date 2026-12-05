"""Guard single ownership of reusable Gateway test fixtures."""

import ast
from collections import defaultdict
from pathlib import Path

import docker_test_support
from gpu_control.canonical_json import canonical_json, canonical_json_bytes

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

def test_docker_integration_tests_share_one_daemon_readiness_owner(monkeypatch):
    test_directory = Path(__file__).parent
    helper_owners = []
    for path in test_directory.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if any(
            isinstance(node, ast.FunctionDef) and node.name == "docker_daemon_ready"
            for node in tree.body
        ):
            helper_owners.append(path.name)
    assert helper_owners == ["docker_test_support.py"]

    consumers = (
        "test_local_backend_integration.py",
        "test_local_lifecycle_integration.py",
        "test_local_mcp_integration.py",
        "test_postgres_lifecycle_integration.py",
    )
    for filename in consumers:
        source = (test_directory / filename).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=filename)
        assert any(
            isinstance(node, ast.ImportFrom)
            and node.module == "docker_test_support"
            and any(
                alias.name == "docker_daemon_ready" and alias.asname == "_docker_ready"
                for alias in node.names
            )
            for node in tree.body
        ), f"{filename} must use the shared Docker readiness helper"
        assert not any(
            isinstance(node, ast.FunctionDef) and node.name == "_docker_ready"
            for node in tree.body
        ), f"{filename} must not define local Docker readiness logic"

    monkeypatch.setattr(docker_test_support.shutil, "which", lambda name: None)
    assert docker_test_support.docker_daemon_ready() is False
    calls = []

    class Result:
        returncode = 0

    monkeypatch.setattr(docker_test_support.shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(
        docker_test_support.subprocess,
        "run",
        lambda *args, **kwargs: calls.append((args, kwargs)) or Result(),
    )
    assert docker_test_support.docker_daemon_ready() is True
    assert calls == [
        (
            (["/usr/bin/docker", "info"],),
            {
                "stdout": docker_test_support.subprocess.DEVNULL,
                "stderr": docker_test_support.subprocess.DEVNULL,
                "timeout": 5,
            },
        )
    ]

    class FailedResult:
        returncode = 1

    monkeypatch.setattr(
        docker_test_support.subprocess,
        "run",
        lambda *args, **kwargs: FailedResult(),
    )
    assert docker_test_support.docker_daemon_ready() is False

    def raise_timeout(*args, **kwargs):
        raise docker_test_support.subprocess.TimeoutExpired("docker info", 5)

    monkeypatch.setattr(docker_test_support.subprocess, "run", raise_timeout)
    assert docker_test_support.docker_daemon_ready() is False

def test_kaggle_backend_fixtures_have_one_shared_owner():
    test_directory = Path(__file__).parent
    shared_names = {
        "SOURCE_SHA",
        "ScriptedRunner",
        "command_result",
        "kaggle_settings",
        "registered_kaggle_run",
        "kaggle_handle",
    }
    expected_imports = {
        "test_kaggle_backend.py": shared_names - {"kaggle_handle"},
        "test_kaggle_result_capture.py": shared_names - {"registered_kaggle_run"},
    }

    for filename, expected in expected_imports.items():
        tree = ast.parse((test_directory / filename).read_text(encoding="utf-8"))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "kaggle_backend_test_support"
            for alias in node.names
        }
        local_shared_definitions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in shared_names
        }
        assert imported == expected, filename
        assert local_shared_definitions == set(), (
            f"{filename} must use kaggle_backend_test_support as the fixture owner"
        )

    support = ast.parse(
        (test_directory / "kaggle_backend_test_support.py").read_text(encoding="utf-8")
    )
    owned_definitions = {
        node.name
        for node in support.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in shared_names
    }
    owned_constants = {
        target.id
        for node in support.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name) and target.id in shared_names
    }
    assert owned_definitions | owned_constants == shared_names

def test_kaggle_result_capture_cases_have_a_separate_test_owner():
    test_directory = Path(__file__).parent

    def test_names(filename):
        tree = ast.parse((test_directory / filename).read_text(encoding="utf-8"))
        return {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        }

    lifecycle_tests = test_names("test_kaggle_backend.py")
    capture_tests = test_names("test_kaggle_result_capture.py")

    assert not any(name.startswith("test_capture_") for name in lifecycle_tests)
    assert {
        "test_capture_requires_exact_integer_exit_and_step_fields",
        "test_capture_publishes_a_deterministic_private_artifact_bundle",
    } <= capture_tests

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

def test_service_and_worker_lifecycle_tests_share_setup_helper_owner():
    test_directory = Path(__file__).parent
    expected_imports = {
        "test_service.py": {"prepare", "slots"},
        "test_service_worker_lifecycle.py": {"queue", "slots"},
    }
    helper_names = {"prepare", "queue", "slots"}

    for filename, expected in expected_imports.items():
        tree = ast.parse((test_directory / filename).read_text(encoding="utf-8"))
        imports = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "service_test_support"
            for alias in node.names
        }
        local_helpers = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in helper_names
        }
        assert imports == expected, filename
        assert local_helpers == set(), f"{filename} must use the shared helper owner"

    support_tree = ast.parse(
        (test_directory / "service_test_support.py").read_text(encoding="utf-8")
    )
    owned_helpers = {
        node.name
        for node in support_tree.body
        if isinstance(node, ast.FunctionDef) and node.name in helper_names
    }
    assert owned_helpers == helper_names

def test_signed_payload_fixtures_share_the_production_canonical_json_owner():
    test_directory = Path(__file__).parent
    consumers = (
        "test_candidate_result_read.py",
        "test_candidate_receipts.py",
        "test_credit_authorization_bridge.py",
        "test_paid_authorization_bridge.py",
    )
    value = {"nested": {"b": 2, "a": 1}, "float": 1.5}
    assert canonical_json_bytes(value) == canonical_json(value).encode("ascii")
    for filename in consumers:
        source = (test_directory / filename).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=filename)
        assert "gpu_control.canonical_json" in source
        assert "canonical_json_bytes" in source
        assert not any(
            isinstance(node, ast.FunctionDef) and node.name == "_canonical"
            for node in tree.body
        ), f"{filename} must not define a local canonical JSON encoder"
