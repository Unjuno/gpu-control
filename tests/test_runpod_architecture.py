from __future__ import annotations

import ast

from _architecture_support import CORE_PACKAGE, REPOSITORY_ROOT, RUNPOD_PROVIDER_ROOT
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


def test_runpod_error_consumers_do_not_import_versioned_exception() -> None:
    violations = []
    for path in sorted(RUNPOD_PROVIDER_ROOT.glob("*.py")):
        if path.name in {"__init__.py", "runpod_v2.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module != "runpod_v2":
                continue
            if any(alias.name == "RunPodV2Error" for alias in node.names):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports RunPodV2Error from runpod_v2")

    assert violations == [], (
        "Shared RunPod error consumers must import the provider-neutral error owner:\n"
        + "\n".join(violations)
    )


def test_runpod_v1_and_v2_use_one_mapping_shape_validator() -> None:
    for name in (
        "runpod_v1.py",
        "runpod_v2.py",
        "runpod_inventory_probe.py",
        "runpod_reconciliation.py",
    ):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        local_validators = [
            node.name for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_require_mapping"
        ]
        imports_shared_validator = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "object_contracts"
            and any(alias.name == "require_mapping" for alias in node.names)
            for node in ast.walk(tree)
        )
        calls_shared_validator = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "require_mapping"
            for node in ast.walk(tree)
        )
        assert not local_validators and imports_shared_validator and calls_shared_validator, (
            f"{name} must use object_contracts.require_mapping and preserve its "
            "RunPodError at the provider boundary"
        )


def test_shared_runpod_lifecycle_does_not_import_a_concrete_versioned_client() -> None:
    shared_adapter = CORE_PACKAGE / "providers" / "runpod_adapter.py"
    tree = ast.parse(shared_adapter.read_text(encoding="utf-8"), filename=str(shared_adapter))
    imported_v2 = [node.module for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom) and node.module == "runpod_v2"]
    assert imported_v2 == [], "Shared lifecycle must not depend on the REST v2 module"


def test_runpod_rest_versions_delegate_shared_http_transport_mechanics() -> None:
    transport = CORE_PACKAGE / "providers" / "runpod_http_transport.py"
    transport_tree = ast.parse(transport.read_text(encoding="utf-8"), filename=str(transport))
    clients = {
        "runpod_v1.py": "value",
        "runpod_v2.py": "object",
    }
    for filename, response_kind in clients.items():
        path = CORE_PACKAGE / "providers" / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_transport = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_http_transport"
            and any(alias.name == "RunPodHttpTransport" for alias in node.names)
            for node in ast.walk(tree)
        )
        uses_http_primitives = any(
            isinstance(node, ast.ImportFrom)
            and node.module in {"http_security", "json_object"}
            for node in ast.walk(tree)
        ) or any(
            isinstance(node, ast.ImportFrom)
            and node.module in {"urllib.error", "urllib.request"}
            for node in ast.walk(tree)
        )
        assert imports_transport and not uses_http_primitives, (
            f"{filename} must delegate transport and bounded JSON I/O to "
            "runpod_http_transport.py"
        )
        assert f'response_kind="{response_kind}"' in path.read_text(encoding="utf-8"), (
            f"{filename} must declare its REST-version response contract explicitly"
        )

    transport_imports = {
        node.module
        for node in ast.walk(transport_tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert {"http_security", "json_object", "urllib.error", "urllib.request"} <= transport_imports


def test_shared_runpod_evidence_does_not_import_versioned_compatibility_names() -> None:
    shared_modules = {
        CORE_PACKAGE / "providers" / "runpod_adapter.py",
        CORE_PACKAGE / "providers" / "runpod_pricing.py",
        CORE_PACKAGE / "providers" / "runpod_v1.py",
    }
    versioned_names = {"PublishedImageEvidence", "RunPodCompletionLaunch", "translate_pod_status"}
    violations = []
    for path in sorted(shared_modules):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module != "runpod_v2":
                continue
            if versioned_names.intersection(alias.name for alias in node.names):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports versioned shared contracts")
    assert violations == [], "Shared RunPod contracts must use their neutral owner:\n" + "\n".join(violations)


def test_runpod_disk_size_validation_has_one_contract_owner() -> None:
    owner = CORE_PACKAGE / "providers" / "runpod_contracts.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    definitions = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "require_positive_disk_gb"
    ]
    assert len(definitions) == 1, "runpod_contracts.py must own disk size validation"

    boundaries = {
        "runpod_v1.py": "build_create_pod_payload_v1",
        "runpod_v2.py": "build_create_pod_payload",
        "runpod_adapter.py": "__post_init__",
    }
    for name, function_name in boundaries.items():
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_contracts"
            and any(alias.name == "require_positive_disk_gb" for alias in node.names)
            for node in ast.walk(tree)
        )
        boundary = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == function_name
        )
        calls_owner = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "require_positive_disk_gb"
            for node in ast.walk(boundary)
        )
        assert imports_owner and calls_owner, f"{name} must use the shared disk-size validator"


def test_runpod_cloud_choices_have_one_contract_owner() -> None:
    owner = CORE_PACKAGE / "providers" / "runpod_contracts.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    choices = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "RUNPOD_CLOUDS"
            for target in node.targets
        )
    ]
    validator = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "require_runpod_cloud"
    ]
    assert len(choices) == len(validator) == 1, (
        "runpod_contracts.py must own the cloud set and validator"
    )

    boundaries = {
        "runpod_v1.py": {"build_create_pod_payload_v1"},
        "runpod_v2.py": {"build_create_pod_payload", "list_gpu_types"},
        "runpod_catalog_offer.py": {"select_runpod_catalog_offer"},
        "runpod_pricing.py": {"validate_shape"},
    }
    for name, function_names in boundaries.items():
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_contracts"
            and any(alias.name == "require_runpod_cloud" for alias in node.names)
            for node in ast.walk(tree)
        )
        local_copies = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "_ALLOWED_CLOUDS"
                for target in node.targets
            )
        ]
        consumers = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name in function_names
        ]
        calls_owner = all(
            any(
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "require_runpod_cloud"
                for call in ast.walk(consumer)
            )
            for consumer in consumers
        )
        assert imports_owner and not local_copies and consumers and calls_owner, (
            f"{name} must consume runpod_contracts.require_runpod_cloud"
        )


def test_runpod_gpu_count_validation_has_one_contract_owner() -> None:
    owner = CORE_PACKAGE / "providers" / "runpod_contracts.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    validators = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "require_positive_gpu_count"
    ]
    assert len(validators) == 1, "runpod_contracts.py must own positive GPU-count validation"

    for name, function_name in (
        ("runpod_v1.py", "normalize_v1_pod"),
        ("runpod_v2.py", "list_gpu_types"),
    ):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_contracts"
            and any(alias.name == "require_positive_gpu_count" for alias in node.names)
            for node in ast.walk(tree)
        )
        consumers = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == function_name
        ]
        calls_owner = any(
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "require_positive_gpu_count"
            for consumer in consumers
            for call in ast.walk(consumer)
        )
        assert imports_owner and consumers and calls_owner, (
            f"{name}:{function_name} must use the shared GPU-count validator"
        )


def test_runpod_v1_and_v2_inventory_probe_names_share_one_implementation() -> None:
    from gpu_control.providers.runpod_inventory_probe import RunPodInventoryProbe, RunPodOccupancyProbe
    from gpu_control.providers.runpod_v1_adapter import RunPodV1InventoryProbe, RunPodV1OccupancyProbe
    from gpu_control.providers.runpod_v2_current_adapter import RunPodV2InventoryProbe, RunPodV2OccupancyProbe

    assert RunPodV1InventoryProbe is RunPodV2InventoryProbe is RunPodInventoryProbe
    assert RunPodV1OccupancyProbe is RunPodV2OccupancyProbe is RunPodOccupancyProbe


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
