from __future__ import annotations

import ast

from _architecture_support import REPOSITORY_ROOT
from runpod_v2_test_support import (
    completion_launch_v2,
    completion_launch_v3,
    make_plan,
)
from runpod_log_result_test_support import runpod_log_challenge
from runpod_training_result_test_support import (
    RUNPOD_TRAINING_TEST_SOURCE_SHA,
    RUNPOD_TRAINING_TEST_WORKLOAD_ID,
    training_result_payload,
)


def test_runpod_v2_lifecycle_suites_have_one_shared_fixture_owner() -> None:
    test_directory = REPOSITORY_ROOT / "tests"
    support_path = test_directory / "runpod_v2_test_support.py"
    shared_helpers = {
        "DIGEST",
        "published_image_for_plan",
        "network_volume_evidence",
        "unavailable_s3_transport",
    }
    completion_helpers = {
        "test_runpod_adapter.py": "completion_launch_v3",
        "test_runpod_compensating_reconciliation.py": "completion_launch_v3",
        "test_runpod_reconciliation.py": "completion_launch_v2",
    }

    support_tree = ast.parse(
        support_path.read_text(encoding="utf-8"), filename=str(support_path)
    )
    support_definitions = {
        node.name
        for node in support_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    support_constants = {
        target.id
        for node in support_tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert (
        shared_helpers
        | set(completion_helpers.values())
        | {"TEST_COMPLETION_SECRET", "make_plan"}
    ) <= (
        support_definitions | support_constants
    )

    consumers = {
        filename: shared_helpers | {completion_helper}
        for filename, completion_helper in completion_helpers.items()
    }
    consumers["test_runpod_v2.py"] = {
        "DIGEST",
        "TEST_COMPLETION_SECRET",
        "make_plan",
    }

    for filename, expected in consumers.items():
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "runpod_v2_test_support"
            for alias in node.names
        }
        local_definitions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
        local_constants = {
            target.id
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        assert expected <= imported, f"{filename} must import shared fixture owners"
        assert not (expected & (local_definitions | local_constants)), (
            f"{filename} must not redefine shared RunPod v2 fixtures"
        )

    plan = make_plan()
    assert completion_launch_v2(plan).challenge.key_id == "paid-runpod-v2"
    assert completion_launch_v3(plan).challenge.key_id == "paid-runpod-v3"

def test_runpod_rest_client_suites_share_http_response_fakes() -> None:
    test_directory = REPOSITORY_ROOT / "tests"
    support_name = "runpod_http_test_support.py"
    fake_names = {"FakeResponse", "FakeRawResponse"}
    expected_consumers = {"test_runpod_v1.py", "test_runpod_v2_client.py"}
    owners = {name: [] for name in fake_names}

    for filename in sorted(expected_consumers | {support_name}):
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in fake_names:
                owners[node.name].append(path.name)

    assert owners == {name: [support_name] for name in sorted(fake_names)}

    for filename in sorted(expected_consumers):
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "runpod_http_test_support"
            for alias in node.names
        }
        assert fake_names <= imported, f"{filename} must use the shared HTTP response fakes"

def test_runpod_log_result_suites_share_challenge_and_marker_fixtures() -> None:
    test_directory = REPOSITORY_ROOT / "tests"
    support_path = test_directory / "runpod_log_result_test_support.py"
    shared_names = {
        "RUNPOD_LOG_TEST_SECRET",
        "RUNPOD_LOG_TEST_PLAN",
        "RUNPOD_LOG_TEST_IMAGE",
        "RUNPOD_LOG_TEST_NONCE",
        "runpod_log_challenge",
        "encode_runpod_log_marker",
    }
    expected_imports = {
        "test_runpod_log_results.py": {
            "RUNPOD_LOG_TEST_SECRET",
            "runpod_log_challenge",
            "encode_runpod_log_marker",
        },
        "test_runpod_log_results_malformed.py": {
            "RUNPOD_LOG_TEST_SECRET",
            "runpod_log_challenge",
            "encode_runpod_log_marker",
        },
    }

    support_tree = ast.parse(
        support_path.read_text(encoding="utf-8"), filename=str(support_path)
    )
    support_definitions = {
        node.name
        for node in support_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    support_constants = {
        target.id
        for node in support_tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert shared_names <= support_definitions | support_constants

    log_support_tree = ast.parse(
        (test_directory / "runpod_log_result_test_support.py").read_text(
            encoding="utf-8"
        ),
        filename="runpod_log_result_test_support.py",
    )
    log_support_imports = {
        alias.name
        for node in log_support_tree.body
        if isinstance(node, ast.ImportFrom)
        and node.module == "runpod_training_result_test_support"
        for alias in node.names
    }
    assert "RUNPOD_TRAINING_TEST_SOURCE_SHA" in log_support_imports

    for filename, expected in expected_imports.items():
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "runpod_log_result_test_support"
            for alias in node.names
        }
        local_definitions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
        local_constants = {
            target.id
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        assert expected <= imported, f"{filename} must import its shared fixture dependencies"
        assert not (shared_names & (local_definitions | local_constants)), (
            f"{filename} must not redefine shared RunPod log-result fixtures"
        )

    assert runpod_log_challenge().key_id == "paid-runpod-v2"

def test_runpod_training_result_payload_has_one_cross_transport_owner() -> None:
    test_directory = REPOSITORY_ROOT / "tests"
    support_path = test_directory / "runpod_training_result_test_support.py"
    shared_names = {
        "RUNPOD_TRAINING_TEST_SOURCE_SHA",
        "RUNPOD_TRAINING_TEST_WORKLOAD_ID",
        "training_result_payload",
    }
    expected_imports = {
        "test_runpod_log_results.py": shared_names,
        "test_runpod_log_results_malformed.py": {"RUNPOD_TRAINING_TEST_WORKLOAD_ID"},
        "test_runpod_network_volume.py": shared_names,
    }

    support_tree = ast.parse(
        support_path.read_text(encoding="utf-8"), filename=str(support_path)
    )
    support_definitions = {
        node.name
        for node in support_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    support_constants = {
        target.id
        for node in support_tree.body
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert shared_names <= support_definitions | support_constants

    for filename, expected in expected_imports.items():
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "runpod_training_result_test_support"
            for alias in node.names
        }
        local_definitions = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
        local_constants = {
            target.id
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        assert expected <= imported, f"{filename} must use the shared payload owner"
        assert not (shared_names & (local_definitions | local_constants)), (
            f"{filename} must not redefine shared training-result fixtures"
        )

    payload = training_result_payload()
    assert payload["source_sha"] == RUNPOD_TRAINING_TEST_SOURCE_SHA
    assert payload["workload_id"] == RUNPOD_TRAINING_TEST_WORKLOAD_ID

def test_approved_runpod_execution_fixtures_have_one_owner() -> None:
    test_directory = REPOSITORY_ROOT / "tests"
    owner_path = test_directory / "runpod_approved_plan_test_support.py"
    owner_tree = ast.parse(owner_path.read_text(encoding="utf-8"), filename=str(owner_path))
    owner_definitions = [
        node.name
        for node in owner_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    assert owner_definitions.count("approved_runpod_plan") == 1
    assert owner_definitions.count("approved_runpod_receipt") == 1

    consumers = (
        "test_execution_plan_persistence.py",
        "test_lifecycle.py",
        "test_provider_adapter_contract.py",
        "test_results.py",
    )
    for filename in consumers:
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        uses_shared_fixture = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_approved_plan_test_support"
            and any(
                alias.name == "approved_runpod_plan" and alias.asname == "make_plan"
                for alias in node.names
            )
            for node in tree.body
        )
        local_builder = any(
            isinstance(node, ast.FunctionDef) and node.name == "make_plan"
            for node in tree.body
        )
        assert uses_shared_fixture and not local_builder, (
            f"{filename} must use the one approved RunPod plan fixture owner"
        )

    for filename in ("test_lifecycle.py", "test_results.py"):
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        uses_shared_receipt = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_approved_plan_test_support"
            and any(
                alias.name == "approved_runpod_receipt" and alias.asname == "make_receipt"
                for alias in node.names
            )
            for node in tree.body
        )
        local_builder = any(
            isinstance(node, ast.FunctionDef) and node.name == "make_receipt"
            for node in tree.body
        )
        assert uses_shared_receipt and not local_builder, (
            f"{filename} must use the one approved RunPod receipt fixture owner"
        )

def test_verified_runpod_pricing_fixture_has_one_owner() -> None:
    test_directory = REPOSITORY_ROOT / "tests"
    owner_path = test_directory / "runpod_pricing_test_support.py"
    owner_tree = ast.parse(owner_path.read_text(encoding="utf-8"), filename=str(owner_path))
    owner_definitions = [
        node.name
        for node in owner_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    assert owner_definitions.count("verified_runpod_pricing") == 1

    for filename in ("test_execution.py", "test_pricing.py"):
        path = test_directory / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        uses_shared_fixture = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_pricing_test_support"
            and any(
                alias.name == "verified_runpod_pricing" and alias.asname == "make_pricing"
                for alias in node.names
            )
            for node in tree.body
        )
        local_builder = any(
            isinstance(node, ast.FunctionDef) and node.name == "make_pricing"
            for node in tree.body
        )
        assert uses_shared_fixture and not local_builder, (
            f"{filename} must use the one verified RunPod pricing fixture owner"
        )
