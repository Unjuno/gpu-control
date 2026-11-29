import ast
import hashlib
import json
from pathlib import Path

import pytest

from gpu_control.canonical_json import canonical_json, sha256_fingerprint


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


def test_canonical_json_is_stable_across_mapping_order_and_nested_values():
    left = {"z": [{"b": 2, "a": 1}], "a": "日本語"}
    right = {"a": "日本語", "z": [{"a": 1, "b": 2}]}

    expected = json.dumps(left, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    assert canonical_json(left) == expected
    assert canonical_json(left) == canonical_json(right)
    assert sha256_fingerprint(left) == sha256_fingerprint(right)
    assert sha256_fingerprint(left) == "sha256:" + hashlib.sha256(expected.encode()).hexdigest()


def test_canonical_json_rejects_non_finite_numbers():
    with pytest.raises(ValueError):
        canonical_json({"nested": [float("nan")]})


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


def test_signed_authorization_bridges_use_the_shared_core_canonical_json():
    duplicates = []
    for path in _SIGNED_AUTHORIZATION_MODULES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_shared_codec = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "gpu_control.canonical_json"
            and any(alias.name == "canonical_json" for alias in node.names)
            for node in tree.body
        )
        if not imported_shared_codec:
            duplicates.append(f"{path.name}: missing shared canonical_json import")
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name != "_canonical":
                continue
            shared_codec_call = False
            for call in ast.walk(node):
                if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                        and call.func.id == "canonical_json" and len(call.args) == 1
                        and isinstance(call.args[0], ast.Name) and call.args[0].id == "value"):
                    shared_codec_call = True
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    owner = call.func.value
                    if isinstance(owner, ast.Name) and owner.id == "json" and call.func.attr == "dumps":
                        duplicates.append(f"{path.name}:_canonical:{call.lineno} duplicates JSON encoding")
            if not shared_codec_call:
                duplicates.append(f"{path.name}:_canonical does not call canonical_json(value)")

    assert duplicates == [], "Signed authorization bytes must use the core JSON authority:\n" + "\n".join(duplicates)
