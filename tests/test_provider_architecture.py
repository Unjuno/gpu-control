from __future__ import annotations

import ast

from _architecture_support import CORE_PACKAGE, REPOSITORY_ROOT, RUNPOD_PROVIDER_ROOT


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


def test_runpod_price_evidence_does_not_own_rest_v2_payload_operations() -> None:
    pricing = CORE_PACKAGE / "providers" / "runpod_pricing.py"
    tree = ast.parse(pricing.read_text(encoding="utf-8"), filename=str(pricing))
    versioned_imports = [
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "runpod_v2"
    ]
    assert versioned_imports == [], (
        "Catalog price evidence must not depend on REST v2 payload/response code; "
        "compose those contracts in runpod_v2_pricing.py"
    )

def test_runpod_pricing_lanes_share_catalog_offer_normalization() -> None:
    for name in ("runpod_pricing.py", "runpod_current_pricing.py"):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_shared_selector = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_catalog_offer"
            and any(alias.name == "select_runpod_catalog_offer" for alias in node.names)
            for node in ast.walk(tree)
        )
        calls_shared_selector = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "select_runpod_catalog_offer"
            for node in ast.walk(tree)
        )
        assert imports_shared_selector and calls_shared_selector, (
            f"{name} must use the shared RunPod catalog offer normalizer; "
            "caller-specific availability and datacenter policies stay local"
        )


def test_runpod_pricing_memory_validation_has_one_catalog_owner() -> None:
    owner = CORE_PACKAGE / "providers" / "runpod_catalog_offer.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    definitions = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "require_memory_gb"
    ]
    assert len(definitions) == 1, "catalog offer must own shared GPU memory validation"
    selector = next(
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "select_runpod_catalog_offer"
    )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "require_memory_gb"
        for node in ast.walk(selector)
    ), "catalog offer selection must use its shared memory validator"

    for name, class_name in (
        ("runpod_pricing.py", "RunPodCatalogPricingEvidence"),
        ("runpod_current_pricing.py", "RunPodCurrentPricingEvidence"),
    ):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_catalog_offer"
            and any(alias.name == "require_memory_gb" for alias in node.names)
            for node in ast.walk(tree)
        )
        evidence_class = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        )
        validate_shape = next(
            node for node in evidence_class.body
            if isinstance(node, ast.FunctionDef) and node.name == "validate_shape"
        )
        calls_owner = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "require_memory_gb"
            for node in ast.walk(validate_shape)
        )
        assert imports_owner and calls_owner, f"{name} must use the shared memory validator"

def test_runpod_evidence_fingerprints_use_the_core_canonical_json_owner() -> None:
    owners = {
        "runpod_occupancy.py": "build_account_occupancy_evidence",
        "runpod_reconciliation.py": "_inventory_digest",
        "runpod_current_pricing.py": "_evidence_digest",
        "runpod_pricing.py": "build_catalog_pricing_evidence",
    }
    violations = []
    for filename, function_name in owners.items():
        path = CORE_PACKAGE / "providers" / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_digest = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "canonical_json"
            and any(alias.name == "sha256_digest" for alias in node.names)
            for node in ast.walk(tree)
        )
        function = next(
            (node for node in ast.walk(tree)
             if isinstance(node, ast.FunctionDef) and node.name == function_name),
            None,
        )
        calls_digest = function is not None and any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "sha256_digest"
            for node in ast.walk(function)
        )
        if not imports_digest or not calls_digest:
            violations.append(f"{filename}:{function_name}")

    assert violations == [], (
        "RunPod persisted-evidence fingerprints must use the shared canonical "
        "JSON encoder and digest owner: " + ", ".join(violations)
    )

def test_runpod_account_inventory_evidence_has_one_ttl_owner() -> None:
    owner = CORE_PACKAGE / "providers" / "runpod_inventory_evidence.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    ttl_constant = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name)
            and target.id == "MAX_RUNPOD_INVENTORY_EVIDENCE_TTL_SECONDS"
            for target in node.targets
        )
    ]
    validator = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "validate_inventory_evidence_ttl_seconds"
    ]
    assert len(ttl_constant) == 1 and len(validator) == 1, (
        "runpod_inventory_evidence.py must own the shared TTL limit and validator"
    )

    for name, builder_name in (
        ("runpod_occupancy.py", "build_account_occupancy_evidence"),
        ("runpod_reconciliation.py", "build_pod_inventory_evidence"),
    ):
        path = CORE_PACKAGE / "providers" / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "runpod_inventory_evidence"
            and any(
                alias.name == "validate_inventory_evidence_ttl_seconds"
                for alias in node.names
            )
            for node in ast.walk(tree)
        )
        builder = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == builder_name
        )
        calls_owner = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "validate_inventory_evidence_ttl_seconds"
            for node in ast.walk(builder)
        )
        assert imports_owner and calls_owner, f"{name} must use the shared inventory TTL validator"


def test_runpod_v1_and_v2_inventory_probe_names_share_one_implementation() -> None:
    from gpu_control.providers.runpod_inventory_probe import RunPodInventoryProbe, RunPodOccupancyProbe
    from gpu_control.providers.runpod_v1_adapter import RunPodV1InventoryProbe, RunPodV1OccupancyProbe
    from gpu_control.providers.runpod_v2_current_adapter import RunPodV2InventoryProbe, RunPodV2OccupancyProbe

    assert RunPodV1InventoryProbe is RunPodV2InventoryProbe is RunPodInventoryProbe
    assert RunPodV1OccupancyProbe is RunPodV2OccupancyProbe is RunPodOccupancyProbe

def test_provider_controller_keeps_the_contract_error_import_compatible() -> None:
    from gpu_control.providers.base import ProviderContractError as ContractError
    from gpu_control.providers.controller import ProviderContractError as ControllerError

    assert ControllerError is ContractError

def test_provider_job_terminal_states_have_one_lifecycle_owner() -> None:
    owner = CORE_PACKAGE / "lifecycle.py"
    consumers = (
        CORE_PACKAGE / "providers" / "finalization.py",
        CORE_PACKAGE / "results.py",
    )
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    definitions = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        and any(
            isinstance(target, ast.Name) and target.id == "_TERMINAL_JOB_STATES"
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        )
    ]
    assert len(definitions) == 1, "lifecycle.py must own the terminal-state set exactly once"

    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module in {"lifecycle", "..lifecycle", ".lifecycle"}
            and any(alias.name == "is_terminal_job_state" for alias in node.names)
            for node in ast.walk(tree)
        )
        local_copies = [
            node for node in ast.walk(tree)
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            and any(
                isinstance(target, ast.Name)
                and "TERMINAL" in target.id and "STATE" in target.id
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
            )
        ]
        assert imports_owner and not local_copies, (
            f"{path.relative_to(REPOSITORY_ROOT)} must consume lifecycle.is_terminal_job_state"
        )

def test_bounded_result_payload_validation_has_one_results_owner() -> None:
    owner = CORE_PACKAGE / "results.py"
    capture = CORE_PACKAGE / "providers" / "finalization.py"
    owner_tree = ast.parse(owner.read_text(encoding="utf-8"), filename=str(owner))
    capture_tree = ast.parse(capture.read_text(encoding="utf-8"), filename=str(capture))
    owner_definitions = [
        node for node in ast.walk(owner_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "validate_result_payload"
    ]
    assert len(owner_definitions) == 1, "results.py must own shared payload validation exactly once"

    def method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
        klass = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        )
        return next(
            node for node in klass.body
            if isinstance(node, ast.FunctionDef) and node.name == method_name
        )

    def calls_payload_validator(function: ast.FunctionDef) -> bool:
        return any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "validate_result_payload"
            for node in ast.walk(function)
        )

    def imports_payload_validator(tree: ast.Module) -> bool:
        imports = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "results"
            and any(alias.name == "validate_result_payload" for alias in node.names)
            for node in ast.walk(tree)
        )
        return imports

    manifest_validation = method(owner_tree, "ResultManifest", "validate_shape")
    capture_validation = method(capture_tree, "ProviderResultCapture", "validate_shape")
    assert calls_payload_validator(manifest_validation), (
        "ResultManifest.validate_shape must consume the canonical payload validator"
    )
    assert imports_payload_validator(capture_tree) and calls_payload_validator(capture_validation), (
        "ProviderResultCapture must consume results.validate_result_payload"
    )

    duplicate_locals = [
        node.id for node in ast.walk(capture_validation)
        if isinstance(node, ast.Name) and node.id in {"seen_names", "collected_total"}
    ]
    assert duplicate_locals == [], (
        "ProviderResultCapture must not reimplement artifact uniqueness or total-size validation"
    )


def test_result_policy_positive_integer_validation_has_one_owner() -> None:
    results = CORE_PACKAGE / "results.py"
    tree = ast.parse(results.read_text(encoding="utf-8"), filename=str(results))
    result_policy = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "ResultPolicy"
    )
    validate_shape = next(
        node for node in result_policy.body
        if isinstance(node, ast.FunctionDef) and node.name == "validate_shape"
    )
    calls_positive_int = any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_positive_int"
        for node in ast.walk(validate_shape)
    )
    assert calls_positive_int, "ResultPolicy.validate_shape must use results._positive_int"
    inline_validators = [
        node for node in ast.walk(validate_shape)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
        and len(node.args) == 2
        and isinstance(node.args[1], ast.Name)
        and node.args[1].id in {"int", "bool"}
    ]
    assert not inline_validators, "ResultPolicy must not duplicate positive-integer type checks"
