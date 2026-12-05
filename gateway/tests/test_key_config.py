"""Contract tests for purpose-scoped Gateway Ed25519 key settings."""
import ast
import base64
import json
import re
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key

from gpu_gateway.config import Settings
from gpu_gateway.key_config import (
    load_base64_hmac_key,
    load_ed25519_private_key,
    load_ed25519_public_key_map,
)
from gpu_gateway.provider_identity import GATEWAY_PROVIDER_ID_PATTERN
from gpu_gateway.signing_key_identity import (
    SIGNING_KEY_ID_LABEL_FIELD_PATTERN,
    SIGNING_KEY_ID_LABEL_PATTERN,
    is_signing_key_id_label,
)


@pytest.fixture
def ed25519_pem():
    private_key = Ed25519PrivateKey.generate()
    return private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


@pytest.mark.parametrize(("field", "property_name", "key_id"), [
    ("provider_evidence_public_keys_json", "provider_evidence_trusted_keys", "worker-test"),
    ("candidate_receipt_public_keys_json", "candidate_receipt_trusted_keys", "provider:runpod:receipt-v1"),
])
def test_settings_key_rings_keep_purpose_specific_ids(field, property_name, key_id, ed25519_pem):
    settings = Settings(**{field: json.dumps({key_id: ed25519_pem})})

    assert getattr(settings, property_name) == {key_id: ed25519_pem.encode("ascii")}


def test_public_key_map_rejects_invalid_json_and_non_object_values():
    with pytest.raises(ValueError, match="provider evidence public-key configuration is invalid JSON"):
        load_ed25519_public_key_map("{", purpose="provider evidence", key_id_pattern=r".+")
    with pytest.raises(ValueError, match="provider evidence public-key configuration is invalid JSON"):
        load_ed25519_public_key_map(
            '{"worker":"\ud800"}', purpose="provider evidence", key_id_pattern=r".+"
        )
    with pytest.raises(ValueError, match="credit authorization public-key configuration must be an object"):
        load_ed25519_public_key_map("[]", purpose="credit authorization", key_id_pattern=r".+")


def test_public_key_map_rejects_duplicate_fields_and_oversized_configuration():
    with pytest.raises(ValueError, match="provider evidence public-key configuration is invalid JSON"):
        load_ed25519_public_key_map(
            '{"worker":"first","worker":"second"}',
            purpose="provider evidence",
            key_id_pattern=r".+",
        )
    with pytest.raises(ValueError, match="provider evidence public-key configuration is invalid JSON"):
        load_ed25519_public_key_map(
            '{"worker":"first","wo\\u0072ker":"second"}',
            purpose="provider evidence",
            key_id_pattern=r".+",
        )
    with pytest.raises(ValueError, match="provider evidence public-key configuration exceeds its size limit"):
        load_ed25519_public_key_map(
            '{"worker":"' + "x" * (256 * 1024) + '"}',
            purpose="provider evidence",
            key_id_pattern=r".+",
        )


def test_public_key_map_bounds_key_count_and_entry_size(ed25519_pem):
    too_many = json.dumps({f"key-{index}": ed25519_pem for index in range(17)})
    with pytest.raises(ValueError, match="at most 16 keys"):
        load_ed25519_public_key_map(too_many, purpose="provider evidence", key_id_pattern=r".+")
    too_large = json.dumps({"key": "x" * 8193})
    with pytest.raises(ValueError, match="provider evidence public-key entry is invalid"):
        load_ed25519_public_key_map(too_large, purpose="provider evidence", key_id_pattern=r".+")


def test_public_key_map_rejects_wrong_id_encoding_and_key_algorithm(ed25519_pem):
    with pytest.raises(ValueError, match="candidate receipt public-key entry is invalid"):
        load_ed25519_public_key_map(
            json.dumps({"paid:org:policy-v1": ed25519_pem}),
            purpose="candidate receipt",
            key_id_pattern=rf"(?:provider|adapter):(?:{GATEWAY_PROVIDER_ID_PATTERN}):.+",
        )
    with pytest.raises(ValueError, match="paid authorization public key is invalid PEM"):
        load_ed25519_public_key_map(
            json.dumps({"paid:org:policy-v1": "not-ascii: 東京"}),
            purpose="paid authorization",
            key_id_pattern=r"paid:.+",
        )
    rsa_key = generate_private_key(public_exponent=65537, key_size=2048)
    rsa_pem = rsa_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    with pytest.raises(ValueError, match="credit authorization public key must be Ed25519"):
        load_ed25519_public_key_map(
            json.dumps({"credit:org:policy-v1": rsa_pem}),
            purpose="credit authorization",
            key_id_pattern=r"credit:.+",
        )


def test_private_key_loader_preserves_purpose_specific_errors():
    with pytest.raises(ValueError, match="candidate receipt signing key is invalid PEM"):
        load_ed25519_private_key(b"not pem", purpose="candidate receipt signing key")

    rsa_key = generate_private_key(public_exponent=65537, key_size=2048)
    rsa_pem = rsa_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    with pytest.raises(ValueError, match="worker provider evidence signing key must be Ed25519"):
        load_ed25519_private_key(
            rsa_pem, purpose="worker provider evidence signing key")


@pytest.mark.parametrize("purpose", [
    "provider account scope HMAC key", "Sites delegation HMAC key",
])
def test_hmac_key_loader_keeps_purpose_specific_bounds_and_errors(purpose):
    assert load_base64_hmac_key(base64.b64encode(b"k" * 32).decode(), purpose=purpose) == b"k" * 32
    with pytest.raises(ValueError, match=f"{purpose} must be valid base64"):
        load_base64_hmac_key("not base64!", purpose=purpose)
    with pytest.raises(ValueError, match=f"{purpose} must decode to 32-4096 bytes"):
        load_base64_hmac_key("c2hvcnQ=", purpose=purpose)
    with pytest.raises(ValueError, match=f"{purpose} must decode to 32-4096 bytes"):
        load_base64_hmac_key(base64.b64encode(b"k" * 4097).decode(), purpose=purpose)


def test_settings_uses_shared_private_key_loader_for_signing_keys():
    config_path = Path(__file__).parents[1] / "gpu_gateway" / "config.py"
    tree = ast.parse(config_path.read_text(encoding="utf-8"), filename=str(config_path))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    methods = {
        node.name: node for node in settings.body
        if isinstance(node, ast.FunctionDef)
        and node.name in {
            "candidate_receipt_signing_private_key",
            "_validate_signing_key_configuration",
        }
    }
    assert set(methods) == {
        "candidate_receipt_signing_private_key", "_validate_signing_key_configuration",
    }
    assert sum(
        isinstance(call.func, ast.Name) and call.func.id == "load_ed25519_private_key"
        for call in ast.walk(methods["candidate_receipt_signing_private_key"])
        if isinstance(call, ast.Call)
    ) == 1
    evidence_key_block = next(
        node for node in ast.walk(methods["_validate_signing_key_configuration"])
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "private_key"
                for target in node.targets)
    )
    assert isinstance(evidence_key_block.value, ast.Call)
    assert isinstance(evidence_key_block.value.func, ast.Name)
    assert evidence_key_block.value.func.id == "load_ed25519_private_key"


def test_settings_delegates_hmac_decoding_to_the_shared_key_config_owner():
    config_path = Path(__file__).parents[1] / "gpu_gateway" / "config.py"
    tree = ast.parse(config_path.read_text(encoding="utf-8"), filename=str(config_path))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    properties = {"provider_account_scope_hmac_key", "sites_delegation_hmac_key"}
    methods = {
        node.name: node for node in settings.body
        if isinstance(node, ast.FunctionDef) and node.name in properties
    }
    assert set(methods) == properties
    for name, method in methods.items():
        calls = [node for node in ast.walk(method)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
        assert sum(call.func.id == "load_base64_hmac_key" for call in calls) == 1, name
        assert not any(isinstance(call.func, ast.Attribute)
                       and call.func.attr == "b64decode"
                       for call in ast.walk(method) if isinstance(call, ast.Call)), name
def test_settings_delegates_each_trusted_key_ring_to_the_shared_parser():
    config_path = Path(__file__).parents[1] / "gpu_gateway" / "config.py"
    tree = ast.parse(config_path.read_text(encoding="utf-8"), filename=str(config_path))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    properties = {
        "provider_evidence_trusted_keys", "candidate_receipt_trusted_keys",
    }
    methods = {
        node.name: node
        for node in settings.body
        if isinstance(node, ast.FunctionDef) and node.name in properties
    }
    assert set(methods) == properties
    for name, method in methods.items():
        calls = [node for node in ast.walk(method)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
        assert sum(call.func.id == "load_ed25519_public_key_map" for call in calls) == 1, name
        assert not any(
            isinstance(call.func, ast.Attribute)
            and call.func.attr in {"loads", "load_pem_public_key"}
            for call in ast.walk(method) if isinstance(call, ast.Call)
        ), name


@pytest.mark.parametrize(("field", "property_name", "domain", "key_id"), [
    ("provider_evidence_public_keys_json", "provider_evidence_trusted_keys",
     "provider evidence", "worker-2026-01"),
    ("candidate_receipt_public_keys_json", "candidate_receipt_trusted_keys",
     "candidate receipt", "provider:runpod:receipt-v1"),
])
def test_settings_key_rings_preserve_domain_specific_errors(
    field, property_name, domain, key_id, ed25519_pem,
):
    settings = Settings(**{field: "{"})
    invalid_json_error = re.escape(
        f"{domain} public-key configuration is invalid JSON"
    )
    with pytest.raises(ValueError, match=invalid_json_error):
        getattr(settings, property_name)

    settings = Settings(**{field: json.dumps({"invalid key id": ed25519_pem})})
    invalid_entry_error = re.escape(f"{domain} public-key entry is invalid")
    with pytest.raises(ValueError, match=invalid_entry_error):
        getattr(settings, property_name)

    settings = Settings(**{field: json.dumps({key_id: "not a PEM"})})
    invalid_pem_error = re.escape(f"{domain} public key is invalid PEM")
    with pytest.raises(ValueError, match=invalid_pem_error):
        getattr(settings, property_name)

    rsa_key = generate_private_key(public_exponent=65537, key_size=2048)
    rsa_pem = rsa_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    settings = Settings(**{field: json.dumps({key_id: rsa_pem})})
    wrong_type_error = re.escape(f"{domain} public key must be Ed25519")
    with pytest.raises(ValueError, match=wrong_type_error):
        getattr(settings, property_name)


def test_key_config_is_the_only_trusted_key_ring_owner():
    source_root = Path(__file__).parents[1] / "gpu_gateway"
    parser = source_root / "key_config.py"
    legacy_parser = source_root / "trusted_ed25519_keyring.py"
    assert not legacy_parser.exists()

    tree = ast.parse(parser.read_text(encoding="utf-8"), filename=str(parser))
    imports_shared_decoder = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "gpu_control.json_object"
        and any(alias.name == "load_json_value" for alias in node.names)
        for node in tree.body
    )
    assert imports_shared_decoder
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "loads"
        for node in ast.walk(tree)
    )


def test_ed25519_signing_key_id_labels_have_one_lexical_owner():
    assert all(is_signing_key_id_label(value) for value in (
        "worker-2026-01", "receipt.v2", "key_name", "x" * 64,
    ))
    assert all(not is_signing_key_id_label(value) for value in (
        "", "-key", "key id", "x" * 65, "key\n",
    ))
    assert SIGNING_KEY_ID_LABEL_FIELD_PATTERN == (
        rf"^(?:{SIGNING_KEY_ID_LABEL_PATTERN})$"
    )

    package = Path(__file__).parents[1] / "gpu_gateway"
    consumers = {
        "config.py": (
            "SIGNING_KEY_ID_LABEL_PATTERN",
            {"provider_evidence_trusted_keys", "candidate_receipt_trusted_keys"},
        ),
        "provider_evidence.py": ("SIGNING_KEY_ID_LABEL_FIELD_PATTERN", None),
        "candidate_receipts.py": ("SIGNING_KEY_ID_LABEL_PATTERN", None),
    }
    duplicate_pattern = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
    for filename, (owner_name, owned_methods) in consumers.items():
        source = (package / filename).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=filename)
        assert any(
            isinstance(node, ast.ImportFrom)
            and node.module == "signing_key_identity"
            and any(alias.name == owner_name for alias in node.names)
            for node in tree.body
        ), filename
        assert any(
            isinstance(node, ast.Name) and node.id == owner_name
            for node in ast.walk(tree)
        ), filename
        if owned_methods is None:
            assert duplicate_pattern not in source, filename
        else:
            settings = next(
                node for node in tree.body
                if isinstance(node, ast.ClassDef) and node.name == "Settings"
            )
            methods = {
                node.name: node for node in settings.body
                if isinstance(node, ast.FunctionDef) and node.name in owned_methods
            }
            assert set(methods) == owned_methods
            assert all(
                duplicate_pattern not in ast.get_source_segment(source, method)
                for method in methods.values()
            ), filename
        assert not any(
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "is_signing_key_id_label"
            for node in tree.body
        ), filename
