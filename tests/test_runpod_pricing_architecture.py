"""RunPod pricing-lane and evidence ownership contracts."""

from __future__ import annotations

import ast

from _architecture_support import CORE_PACKAGE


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
