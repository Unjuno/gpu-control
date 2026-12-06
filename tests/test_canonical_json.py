import ast
import hashlib
import json
from decimal import Decimal
from enum import Enum
from pathlib import Path

import pytest

from gpu_control.canonical_json import (
    canonical_json,
    canonical_json_bytes,
    json_compatible_value,
    sha256_digest,
    sha256_fingerprint,
)


_CANONICAL_CONTRACT_MODULES = (
    "execution.py",
    "lifecycle.py",
    "capabilities.py",
    "workloads.py",
    "results.py",
    "completion.py",
    "providers/finalization.py",
)
_SIGNED_AUTHORIZATION_MODULES = (
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "paid_authorization_bridge.py",
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "credit_authorization_bridge.py",
)
_SIGNED_AUTHORIZATION_CODEC = (
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "signed_authorization.py"
)
_GATEWAY_DIGEST_FUNCTIONS = {
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "contracts.py": "plan_fingerprint",
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "service.py": "digest",
}
_GATEWAY_DOMAIN_DIGEST_FUNCTIONS = {
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "admission.py": (
        "plan_for_workload", "matches_registered_local_workload", "evaluate_admission",
    ),
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "provider_selection.py": (
        "plan_for_selected_gpu", "current_bound_candidate",
    ),
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "local_oauth.py": (
        "register_client",
    ),
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "modal_evidence.py": (
        "collect_modal_billing_observation",
    ),
}
_GATEWAY_CANONICAL_BYTES_FUNCTIONS = {
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "candidate_receipts.py": "_canonical",
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "provider_evidence.py": "canonical_observation_bytes",
}
_GATEWAY_CANONICAL_CURSOR_FUNCTIONS = {
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "experiment_list.py": "encode_cursor",
}
_GATEWAY_STORAGE_CANONICAL_JSON_FUNCTIONS = {
    Path(__file__).parents[1] / "gateway" / "gpu_gateway" / "paid_authorization_store.py": (
        "persist_verified", "read_current",
    ),
}


def test_canonical_json_is_stable_across_mapping_order_and_nested_values():
    left = {"z": [{"b": 2, "a": 1}], "a": "日本語"}
    right = {"a": "日本語", "z": [{"a": 1, "b": 2}]}

    expected = json.dumps(left, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert canonical_json(left) == expected
    assert canonical_json_bytes(left) == expected.encode("ascii")
    assert canonical_json_bytes(left) == expected.encode("utf-8")
    assert canonical_json(left) == canonical_json(right)
    assert sha256_fingerprint(left) == sha256_fingerprint(right)
    expected_digest = hashlib.sha256(expected.encode()).hexdigest()
    assert sha256_digest(left) == expected_digest
    assert sha256_fingerprint(left) == "sha256:" + expected_digest


def test_canonical_json_rejects_non_finite_numbers():
    with pytest.raises(ValueError):
        canonical_json({"nested": [float("nan")]})


def test_json_compatible_value_has_one_decimal_enum_and_collection_owner():
    class Mode(Enum):
        GPU = "gpu"

    assert json_compatible_value({
        "mode": Mode.GPU,
        "cost": Decimal("1.2500"),
        "profiles": ("t4", Mode.GPU),
    }) == {
        "mode": "gpu",
        "cost": "1.25",
        "profiles": ["t4", "gpu"],
    }


def test_domain_json_value_conversion_has_one_owner_and_shared_callers():
    package = Path(__file__).parents[1] / "src" / "gpu_control"
    owner_path = package / "canonical_json.py"
    owner_tree = ast.parse(owner_path.read_text(encoding="utf-8"), filename=str(owner_path))
    definitions = [
        node for node in owner_tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "json_compatible_value"
    ]
    assert len(definitions) == 1, "canonical_json.py must uniquely own domain JSON conversion"

    callers = {
        "workloads.py": "WorkloadRequirements",
        "capabilities.py": "CapabilityEvidence",
    }
    for filename, class_name in callers.items():
        path = package / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_owner = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "canonical_json"
            and any(alias.name == "json_compatible_value" for alias in node.names)
            for node in tree.body
        )
        model = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        )
        to_dict = next(
            node for node in model.body
            if isinstance(node, ast.FunctionDef) and node.name == "to_dict"
        )
        calls_owner = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "json_compatible_value"
            for node in ast.walk(to_dict)
        )
        assert imports_owner and calls_owner, (
            f"{filename}:{class_name}.to_dict must use canonical_json.json_compatible_value"
        )

    legacy_calls = []
    for path in package.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == "_json_value":
                legacy_calls.append(f"{path.relative_to(package)}:{node.lineno}")
    assert legacy_calls == [], "Legacy domain JSON conversion remains: " + ", ".join(legacy_calls)


def test_python_encoders_order_unicode_keys_by_code_point_in_shared_vectors():
    vectors_path = (
        Path(__file__).parents[1]
        / "sites"
        / "gpu-control-sites"
        / "contracts"
        / "canonical-json-vectors.json"
    )
    vectors = json.loads(vectors_path.read_text(encoding="utf-8"))
    for vector in vectors:
        if "canonical_keys" not in vector:
            continue
        encoded = canonical_json(vector["value"])
        assert list(json.loads(encoded)) == vector["canonical_keys"], vector["name"]


def test_core_contracts_do_not_reimplement_canonical_serialization():
    package = Path(__file__).parents[1] / "src" / "gpu_control"
    duplicate_calls = []
    for module in _CANONICAL_CONTRACT_MODULES:
        path = package / module
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name not in {
                "canonical_json", "fingerprint", "_canonical_payload", "_canonical_payload_v3",
            }:
                continue
            for call in ast.walk(node):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                    continue
                owner = call.func.value
                if isinstance(owner, ast.Name) and (owner.id, call.func.attr) in {
                    ("json", "dumps"), ("hashlib", "sha256"),
                }:
                    duplicate_calls.append(f"{module}:{node.name}:{call.lineno}")

    assert duplicate_calls == []


def test_signed_authorization_bridges_delegate_to_the_shared_bounded_codec():
    duplicates = []
    codec_tree = ast.parse(
        _SIGNED_AUTHORIZATION_CODEC.read_text(encoding="utf-8"),
        filename=str(_SIGNED_AUTHORIZATION_CODEC),
    )
    codec_imports_core_json = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "gpu_control.canonical_json"
        and any(alias.name == "canonical_json_bytes" for alias in node.names)
        for node in codec_tree.body
    )
    codec_owns_canonicalization = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "canonical_json_bytes" and len(node.args) == 1
        and isinstance(node.args[0], ast.Name) and node.args[0].id == "value"
        for function in ast.walk(codec_tree)
        if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef))
        and function.name == "canonical_authorization_bytes"
        for node in ast.walk(function)
    )
    if not codec_imports_core_json or not codec_owns_canonicalization:
        duplicates.append("signed_authorization.py must own bounded core-JSON encoding")

    for path in _SIGNED_AUTHORIZATION_MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        # Relative import nodes store the module without the leading dot.
        shared_codec_imports = {
            alias.name
            for node in tree.body if isinstance(node, ast.ImportFrom)
            and node.level == 1 and node.module == "signed_authorization"
            for alias in node.names
        }
        required_helpers = {
            "canonical_authorization_bytes",
            "verify_ed25519_authorization_signature",
        }
        if not required_helpers <= shared_codec_imports:
            duplicates.append(f"{path.name}: missing shared signature codec imports")
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in {
                "cryptography.hazmat.primitives.serialization",
                "cryptography.hazmat.primitives.asymmetric.ed25519",
            }:
                duplicates.append(f"{path.name}: duplicates public-key loading/type checks")
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"load_pem_public_key", "urlsafe_b64decode", "verify"}):
                duplicates.append(f"{path.name}:{node.lineno} duplicates signature mechanics")

        canonical_wrapper = next((
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "_canonical"
        ), None)
        delegates_canonical = canonical_wrapper is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "canonical_authorization_bytes"
            and len(node.args) == 1 and isinstance(node.args[0], ast.Name)
            and node.args[0].id == "value"
            for node in ast.walk(canonical_wrapper)
        )
        if not delegates_canonical:
            duplicates.append(f"{path.name}: _canonical must delegate to the shared codec")

    assert duplicates == [], (
        "Signed authorization bridges must use one bounded canonical/signature codec:\n"
        + "\n".join(duplicates)
    )


def test_gateway_fingerprints_use_the_shared_core_digest():
    duplicates = []
    for path, function_name in _GATEWAY_DIGEST_FUNCTIONS.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_shared_digest = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gpu_control.canonical_json"
            and any(alias.name == "sha256_digest" for alias in node.names)
            for node in tree.body
        )
        if not imported_shared_digest:
            duplicates.append(f"{path.name}: missing shared sha256_digest import")
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name != function_name:
                continue
            shared_digest_call = any(
                isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == "sha256_digest"
                for call in ast.walk(node)
            )
            if not shared_digest_call:
                duplicates.append(f"{path.name}:{function_name} does not call sha256_digest")
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    owner = call.func.value
                    if isinstance(owner, ast.Name) and (
                        (owner.id == "json" and call.func.attr == "dumps")
                        or (owner.id == "hashlib" and call.func.attr == "sha256")
                    ):
                        duplicates.append(f"{path.name}:{function_name}:{call.lineno} duplicates digest logic")

    assert duplicates == [], "Gateway plan digests must use the core authority:\n" + "\n".join(duplicates)


def test_gateway_domain_digests_use_the_shared_core_digest():
    duplicates = []
    for path, function_names in _GATEWAY_DOMAIN_DIGEST_FUNCTIONS.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_shared_digest = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gpu_control.canonical_json"
            and any(alias.name == "sha256_digest" for alias in node.names)
            for node in tree.body
        )
        if not imported_shared_digest:
            duplicates.append(f"{path.name}: missing shared sha256_digest import")
        for function_name in function_names:
            function = next((
                node for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == function_name
            ), None)
            if function is None:
                duplicates.append(f"{path.name}: missing {function_name}")
                continue
            if not any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "sha256_digest"
                for node in ast.walk(function)
            ):
                duplicates.append(f"{path.name}:{function_name} does not call sha256_digest")
            for call in ast.walk(function):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                    continue
                owner = call.func.value
                if isinstance(owner, ast.Name) and (
                    (owner.id == "json" and call.func.attr == "dumps")
                    or (owner.id == "hashlib" and call.func.attr == "sha256")
                ):
                    # Parameter serialization remains a validation step in the local lane.
                    parameter_validation = (
                        path.name == "admission.py"
                        and function_name == "matches_registered_local_workload"
                        and owner.id == "json"
                        and call.func.attr == "dumps"
                        and call.args
                        and isinstance(call.args[0], ast.Attribute)
                        and call.args[0].attr == "parameters"
                        and isinstance(call.args[0].value, ast.Name)
                        and call.args[0].value.id == "plan"
                    )
                    if parameter_validation:
                        continue
                    duplicates.append(f"{path.name}:{function_name}:{call.lineno} duplicates digest logic")

    assert duplicates == [], "Gateway admission/selection digests must use the core authority:\n" + "\n".join(duplicates)


def test_gateway_signed_evidence_uses_the_shared_core_json_encoder():
    duplicates = []
    for path, function_name in _GATEWAY_CANONICAL_BYTES_FUNCTIONS.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_shared_encoder = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gpu_control.canonical_json"
            and any(alias.name == "canonical_json_bytes" for alias in node.names)
            for node in tree.body
        )
        if not imported_shared_encoder:
            duplicates.append(f"{path.name}: missing shared canonical_json_bytes import")
        function = next((
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == function_name
        ), None)
        calls_shared_encoder = function is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "canonical_json_bytes" and len(node.args) == 1
            and isinstance(node.args[0], ast.Name) and node.args[0].id == "value"
            for node in ast.walk(function)
        )
        if not calls_shared_encoder:
            duplicates.append(f"{path.name}:{function_name} does not call canonical_json_bytes")
        if function is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "json"
            and node.func.attr == "dumps"
            for node in ast.walk(function)
        ):
            duplicates.append(f"{path.name}:{function_name} duplicates JSON encoding")

    assert duplicates == [], (
        "Gateway signed evidence must use one canonical JSON encoder:\n"
        + "\n".join(duplicates)
    )


def test_gateway_opaque_cursors_use_the_shared_core_json_encoder():
    violations = []
    for path, function_name in _GATEWAY_CANONICAL_CURSOR_FUNCTIONS.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_encoder = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gpu_control.canonical_json"
            and any(alias.name == "canonical_json_bytes" for alias in node.names)
            for node in tree.body
        )
        function = next((
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == function_name
        ), None)
        calls_encoder = function is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "canonical_json_bytes"
            for node in ast.walk(function)
        )
        duplicates_json = function is not None and any(
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "json"
            and node.func.attr == "dumps"
            for node in ast.walk(function)
        )
        if not imported_encoder or not calls_encoder or duplicates_json:
            violations.append(f"{path.name}:{function_name}")

    assert violations == [], (
        "Gateway opaque cursor serialization must use the canonical JSON owner: "
        + ", ".join(violations)
    )


def test_gateway_store_encoding_uses_the_shared_core_json_encoder():
    duplicates = []
    for path, function_names in _GATEWAY_STORAGE_CANONICAL_JSON_FUNCTIONS.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_shared_encoder = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gpu_control.canonical_json"
            and any(alias.name == "canonical_json_bytes" for alias in node.names)
            for node in tree.body
        )
        if not imports_shared_encoder:
            duplicates.append(f"{path.name}: missing shared canonical_json_bytes import")
        for function_name in function_names:
            function = next((
                node for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == function_name
            ), None)
            if function is None:
                duplicates.append(f"{path.name}: missing {function_name}")
                continue
            calls_shared_encoder = any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "canonical_json_bytes"
                for node in ast.walk(function)
            )
            if not calls_shared_encoder:
                duplicates.append(f"{path.name}:{function_name} does not call canonical_json_bytes")
            if any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "json"
                and node.func.attr == "dumps"
                for node in ast.walk(function)
            ):
                duplicates.append(f"{path.name}:{function_name} duplicates JSON encoding")

    assert duplicates == [], (
        "Gateway storage must use the shared canonical JSON encoder:\n"
        + "\n".join(duplicates)
    )
