from __future__ import annotations

import ast
import pytest

from gpu_control.object_contracts import require_schema_version

from _architecture_support import (
    CONTAINER_RUNTIME_OWNER, CORE_PACKAGE, GATEWAY_PACKAGE, HEX_SYNTAX_OWNER,
    JSON_OBJECT_CONTRACT_MODULES, JSON_OBJECT_OWNER, PRICING_OWNER,
    REPOSITORY_ROOT, SIGNATURE_ENCODING_OWNER, UTC_TIMESTAMP_OWNER,
)


def test_control_plane_hex_syntax_has_one_python_owner() -> None:
    runtime_sources = [
        *CORE_PACKAGE.rglob("*.py"),
        *GATEWAY_PACKAGE.rglob("*.py"),
        *(REPOSITORY_ROOT / "project_control").rglob("*.py"),
    ]
    duplicates = [
        str(path.relative_to(REPOSITORY_ROOT))
        for path in sorted(runtime_sources)
        if path != HEX_SYNTAX_OWNER
        and any(
            pattern in path.read_text(encoding="utf-8")
            for pattern in ("[0-9a-f]", "[a-f0-9]")
        )
    ]

    assert duplicates == [], (
        "Python control-plane lowercase-hex syntax must come from gpu_control.hex:\n"
        + "\n".join(duplicates)
    )


def test_ed25519_base64_signature_encoding_has_one_python_owner() -> None:
    consumers = {
        GATEWAY_PACKAGE / "provider_evidence.py",
        GATEWAY_PACKAGE / "signed_authorization.py",
        GATEWAY_PACKAGE / "candidate_receipts.py",
    }
    duplicate_owners = []
    signature_pattern = r"[A-Za-z0-9_-]{86}"
    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == signature_pattern:
                duplicate_owners.append(path.relative_to(REPOSITORY_ROOT))
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if (
                isinstance(node.func.value, ast.Name)
                and node.func.value.id == "base64"
                and node.func.attr in {
                    "b64encode", "b64decode", "urlsafe_b64encode", "urlsafe_b64decode",
                }
            ):
                duplicate_owners.append(path.relative_to(REPOSITORY_ROOT))

    owner_tree = ast.parse(SIGNATURE_ENCODING_OWNER.read_text(encoding="utf-8"))
    owner_functions = {
        node.name
        for node in ast.walk(owner_tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    owner_source = SIGNATURE_ENCODING_OWNER.read_text(encoding="utf-8")
    assert {"encode_ed25519_signature", "decode_ed25519_signature"} <= owner_functions
    assert signature_pattern in owner_source
    assert duplicate_owners == [], (
        "Ed25519 signature Base64 syntax and codec must use "
        "gpu_control.signature_encoding:\n" + "\n".join(map(str, duplicate_owners))
    )

def test_utc_timestamp_parsing_and_formatting_have_one_owner() -> None:
    direct_codec_calls = []
    runtime_sources = {
        *CORE_PACKAGE.rglob("*.py"),
        *GATEWAY_PACKAGE.rglob("*.py"),
        REPOSITORY_ROOT / "project_control" / "command.py",
    }
    for path in sorted(runtime_sources):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr == "fromisoformat":
                direct_codec_calls.append(path.relative_to(REPOSITORY_ROOT))
            if node.func.attr == "utcoffset":
                direct_codec_calls.append(path.relative_to(REPOSITORY_ROOT))
            if (
                node.func.attr == "replace"
                and isinstance(node.func.value, ast.Call)
                and isinstance(node.func.value.func, ast.Attribute)
                and node.func.value.func.attr == "isoformat"
            ):
                direct_codec_calls.append(path.relative_to(REPOSITORY_ROOT))

    assert direct_codec_calls and set(direct_codec_calls) == {
        UTC_TIMESTAMP_OWNER.relative_to(REPOSITORY_ROOT)
    }, (
        "Python control-plane UTC timestamps must use gpu_control.utc_timestamp; "
        "duplicate UTC validation, parsing, or Z formatting found in:\n"
        + "\n".join(map(str, direct_codec_calls))
    )
    project_command_tree = ast.parse(
        (REPOSITORY_ROOT / "project_control" / "command.py").read_text(encoding="utf-8")
    )
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "gpu_control.utc_timestamp"
        and {alias.name for alias in node.names}
        >= {"UtcTimestampError", "parse_utc_timestamp"}
        for node in project_command_tree.body
    )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "parse_utc_timestamp"
        for node in ast.walk(project_command_tree)
    )

def test_control_plane_json_decoder_has_one_owner() -> None:
    direct_loads = []
    for path in sorted({JSON_OBJECT_OWNER, *JSON_OBJECT_CONTRACT_MODULES}):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "loads"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "json"
            ):
                direct_loads.append(path.relative_to(REPOSITORY_ROOT))

    assert direct_loads == [JSON_OBJECT_OWNER.relative_to(REPOSITORY_ROOT)], (
        "Control-plane and provider API JSON must "
        "use gpu_control.json_object; duplicate decoders found in:\n"
        + "\n".join(map(str, direct_loads))
    )

def test_repository_owned_cpu_lanes_share_one_container_hardening_policy() -> None:
    runtime_sources = [
        *CORE_PACKAGE.rglob("*.py"),
        *GATEWAY_PACKAGE.rglob("*.py"),
        *(REPOSITORY_ROOT / "project_control").rglob("*.py"),
    ]
    duplicates = []
    for path in sorted(runtime_sources):
        if path == CONTAINER_RUNTIME_OWNER:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "container_hardening_args"
            for node in ast.walk(tree)
        ):
            duplicates.append(path.relative_to(REPOSITORY_ROOT))

    assert duplicates == [], (
        "Repository-owned CPU container isolation must use "
        "gpu_control.container_runtime:\n" + "\n".join(map(str, duplicates))
    )

    execution = (REPOSITORY_ROOT / "project_control" / "execution.py").read_text(encoding="utf-8")
    backend = (GATEWAY_PACKAGE / "local_backend.py").read_text(encoding="utf-8")
    assert "from gpu_control.container_runtime import container_hardening_args" in execution
    assert "from gpu_control.container_runtime import container_hardening_args" in backend

def test_provider_finalization_uses_the_core_result_payload_validators() -> None:
    finalization = CORE_PACKAGE / "providers" / "finalization.py"
    tree = ast.parse(finalization.read_text(encoding="utf-8"), filename=str(finalization))
    local_validators = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    } & {"_require_exact_keys", "_require_text", "_validate_text"}
    assert local_validators == set()
    imported_from_results = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level == 2 and node.module == "results"
        for alias in node.names
    }
    assert {"ResultContractError", "validate_result_text"} <= imported_from_results

def test_versioned_object_contracts_share_exact_key_validation() -> None:
    contract_modules = [
        CORE_PACKAGE / "execution.py",
        CORE_PACKAGE / "lifecycle.py",
        CORE_PACKAGE / "results.py",
        CORE_PACKAGE / "providers" / "finalization.py",
    ]
    owners = []
    missing_imports = []
    for path in contract_modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        owners.extend(
            path.relative_to(REPOSITORY_ROOT).as_posix()
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in {"_require_exact_keys", "require_exact_result_keys"}
        )
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and (
                (node.module == "object_contracts" and node.level in {1, 2})
                or (node.module == "gpu_control.object_contracts" and node.level == 0)
            )
            for alias in node.names
        }
        if "require_exact_keys" not in imports:
            missing_imports.append(path.relative_to(REPOSITORY_ROOT).as_posix())

    assert owners == [], "Exact-key validator copies remain in: " + ", ".join(owners)
    assert missing_imports == [], (
        "Versioned object contracts must import gpu_control.object_contracts: "
        + ", ".join(missing_imports)
    )

    owner_tree = ast.parse(
        (CORE_PACKAGE / "object_contracts.py").read_text(encoding="utf-8")
    )
    assert sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "require_exact_keys"
        for node in ast.walk(owner_tree)
    ) == 1


def test_schema_version_validation_has_one_strict_owner() -> None:
    core_contract_modules = [
        "completion.py",
        "execution.py",
        "human_authorization.py",
        "lifecycle.py",
        "results.py",
        "repository_security.py",
        "providers/finalization.py",
        "providers/runpod_contracts.py",
        "providers/runpod_current_pricing.py",
        "providers/runpod_result_contract.py",
        "providers/runpod_network_volume.py",
        "providers/runpod_occupancy.py",
        "providers/runpod_pricing.py",
        "providers/runpod_reconciliation.py",
        "policy.py",
        "paid_authorization.py",
        "workload_contracts/orbitune_canary.py",
    ]
    gateway_contract_modules = [
        "candidate_receipts.py",
        "credit_authorization_bridge.py",
        "local_backend.py",
        "paid_authorization_bridge.py",
        "provider_evidence.py",
        "service.py",
        "worker_terminal_record.py",
    ]
    missing_imports = []
    contract_paths = [
        (CORE_PACKAGE, relative_path) for relative_path in core_contract_modules
    ] + [
        (GATEWAY_PACKAGE, relative_path) for relative_path in gateway_contract_modules
    ]
    for package, relative_path in contract_paths:
        path = package / relative_path
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        local_schema_validators = [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and "schema_version" in node.name
        ]
        if local_schema_validators:
            missing_imports.append(relative_path + " (local validators: " + ", ".join(local_schema_validators) + ")")
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and (
                (node.module == "object_contracts" and node.level in {1, 2})
                or (node.module == "gpu_control.object_contracts" and node.level == 0)
            )
            for alias in node.names
        }
        if "require_schema_version" not in imports:
            missing_imports.append(relative_path)
    assert missing_imports == [], "Schema validation copies remain in: " + ", ".join(missing_imports)

    owner_tree = ast.parse((CORE_PACKAGE / "object_contracts.py").read_text(encoding="utf-8"))
    assert sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "require_schema_version"
        for node in ast.walk(owner_tree)
    ) == 1


@pytest.mark.parametrize("value", [True, False, 1.0, "1", None])
def test_shared_schema_version_contract_rejects_coercible_values(value: object) -> None:
    with pytest.raises(ValueError, match="schema_version"):
        require_schema_version(value, 1, "test contract", error_type=ValueError)


def test_shared_schema_version_contract_returns_the_validated_integer() -> None:
    assert require_schema_version(2, 2, "test contract", error_type=ValueError) == 2

def test_runpod_positive_decimal_parsing_has_one_owner() -> None:
    provider_sources = sorted((CORE_PACKAGE / "providers").glob("runpod*.py"))
    direct_decimal_parsers = []
    for path in provider_sources:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if (
                node.func.id == "Decimal"
                and node.args
                and isinstance(node.args[0], ast.Call)
                and isinstance(node.args[0].func, ast.Name)
                and node.args[0].func.id == "str"
            ):
                direct_decimal_parsers.append(path)

    assert direct_decimal_parsers == [], (
        "RunPod decimal conversion must use gpu_control.pricing.parse_positive_decimal; "
        "local Decimal(str(...)) found in:\n"
        + "\n".join(path.relative_to(REPOSITORY_ROOT).as_posix() for path in direct_decimal_parsers)
    )

    tree = ast.parse(PRICING_OWNER.read_text(encoding="utf-8"), filename=str(PRICING_OWNER))
    parser_owners = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "parse_positive_decimal"
    ]
    assert len(parser_owners) == 1

def test_plan_and_receipt_decimal_strings_share_strict_price_parsing() -> None:
    contract_modules = [CORE_PACKAGE / "execution.py", CORE_PACKAGE / "lifecycle.py"]
    duplicate_helpers = []
    missing_imports = []
    for path in contract_modules:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        duplicate_helpers.extend(
            f"{path.relative_to(REPOSITORY_ROOT).as_posix()}:{node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "_parse_decimal_string"
        )
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module == "pricing"
            and node.level == 1
            for alias in node.names
        }
        if "parse_positive_decimal_string" not in imports:
            missing_imports.append(path.relative_to(REPOSITORY_ROOT).as_posix())

    assert duplicate_helpers == [], "Local decimal string parsers remain: " + ", ".join(duplicate_helpers)
    assert missing_imports == [], (
        "Plan and lifecycle contracts must use gpu_control.pricing: "
        + ", ".join(missing_imports)
    )

def test_provider_contract_timestamp_formatting_has_one_error_mapper() -> None:
    owners = CORE_PACKAGE / "providers" / "base.py"
    consumers = [
        CORE_PACKAGE / "providers" / "controller.py",
        CORE_PACKAGE / "providers" / "finalization.py",
    ]
    owner_tree = ast.parse(owners.read_text(encoding="utf-8"), filename=str(owners))
    owner_functions = [
        node
        for node in ast.walk(owner_tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "format_provider_utc_timestamp"
    ]
    assert len(owner_functions) == 1

    violations = []
    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        local_formatters = [
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in {"_format_utc", "format_provider_utc_timestamp"}
        ]
        imports = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module == "base"
            and node.level == 1
            for alias in node.names
        }
        if local_formatters or "format_provider_utc_timestamp" not in imports:
            violations.append(path.relative_to(REPOSITORY_ROOT).as_posix())

    assert violations == [], (
        "Provider-boundary timestamp formatting must use providers.base: "
        + ", ".join(violations)
    )
