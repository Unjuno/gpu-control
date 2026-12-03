"""Guard Gateway Settings ownership and validation contracts."""
import ast
from pathlib import Path

import pytest

from gpu_gateway.artifact_capacity_config import ARTIFACT_CAPACITY_ENVIRONMENT_NAMES
from configuration_environment_test_support import (
    _environment_reads,
    _settings_environment_names,
)
from gpu_gateway.config import (
    Settings,
    _comma_separated_values,
    _read_bool_environment,
    _UNINTEGRATED_AUTHORIZATION_ENV,
)


GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"
GATEWAY_DEPLOY_ROOT = GATEWAY_ROOT.parent / "deploy"


def test_settings_environment_is_owned_by_the_settings_factory():
    names = _settings_environment_names(GATEWAY_ROOT, ARTIFACT_CAPACITY_ENVIRONMENT_NAMES)
    assert names
    observed = {setting: [] for setting in names}
    for path in GATEWAY_ROOT.rglob("*.py"):
        for setting in _environment_reads(path, names):
            observed[setting].append(path.name)
    owners = {
        setting: ["artifact_capacity_config.py"]
        if setting in ARTIFACT_CAPACITY_ENVIRONMENT_NAMES else ["config.py"]
        for setting in names
    }
    assert observed == owners


def test_comma_separated_settings_share_one_normalizer():
    assert _comma_separated_values(" owner, ,other,owner, ") == (
        "owner", "other", "owner",
    )
    assert _comma_separated_values("") == ()

    path = GATEWAY_ROOT / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    parser = next(node for node in settings.body
                  if isinstance(node, ast.FunctionDef) and node.name == "from_environment")
    expected_fields = {
        "allowed_subjects": "GATEWAY_ALLOWED_SUBJECTS",
        "hf_artifact_repositories": "GATEWAY_HF_ARTIFACT_REPOSITORIES",
        "hf_space_allowlist": "GATEWAY_HF_SPACE_ALLOWLIST",
        "trusted_proxy_cidrs": "GATEWAY_TRUSTED_PROXY_CIDRS",
        "candidate_receipt_signing_key_ids": "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_IDS",
    }
    constructor = next(node for node in ast.walk(parser)
                       if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                       and node.func.id == "cls")
    observed = {}
    for keyword in constructor.keywords:
        if keyword.arg not in expected_fields:
            continue
        call = keyword.value
        assert isinstance(call, ast.Call)
        assert isinstance(call.func, ast.Name) and call.func.id == "_comma_separated_values"
        environment_read = call.args[0]
        assert isinstance(environment_read, ast.Call)
        assert isinstance(environment_read.func, ast.Attribute)
        assert environment_read.func.attr == "get"
        assert isinstance(environment_read.func.value, ast.Name)
        assert environment_read.func.value.id == "e"
        observed[keyword.arg] = environment_read.args[0].value
    assert observed == expected_fields

    split_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "split" and node.args
        and isinstance(node.args[0], ast.Constant) and node.args[0].value == ","
    ]
    assert len(split_calls) == 1
    normalizer = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef)
                      and node.name == "_comma_separated_values")
    assert split_calls[0] in set(ast.walk(normalizer))


def test_settings_validation_keeps_domain_checks_in_one_ordered_composition():
    path = GATEWAY_ROOT / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    methods = {
        node.name: node for node in settings.body
        if isinstance(node, ast.FunctionDef)
    }
    validation = methods["validate"]
    calls = [
        node.value.func.attr for node in validation.body
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and isinstance(node.value.func.value, ast.Name)
        and node.value.func.value.id == "self"
    ]

    assert calls == [
        "_validate_client_ip_configuration",
        "_validate_endpoint_and_storage_configuration",
        "_validate_resource_limits",
        "_validate_signing_key_configuration",
        "_validate_provider_evidence_configuration",
        "_validate_provider_execution_configuration",
    ]
    assert all(name in methods for name in calls)


def test_candidate_receipt_signing_key_ids_have_one_normalization_owner():
    observed = []
    consumers = {}
    for path in GATEWAY_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for class_node in ast.walk(tree):
            if not isinstance(class_node, ast.ClassDef) or class_node.name != "Settings":
                continue
            for method in class_node.body:
                if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if method.name in {
                    "_validate_signing_key_configuration", "candidate_receipt_signer",
                }:
                    consumers[method.name] = any(
                        isinstance(attribute, ast.Attribute)
                        and attribute.attr == "_configured_candidate_receipt_signing_key_ids"
                        and isinstance(attribute.value, ast.Name)
                        and attribute.value.id == "self"
                        for attribute in ast.walk(method)
                    )
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            has_normalizer = any(
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "dict"
                and call.func.attr == "fromkeys"
                for call in ast.walk(node)
            )
            references_key_fields = any(
                isinstance(attribute, ast.Attribute)
                and attribute.attr in {
                    "candidate_receipt_signing_key_id",
                    "candidate_receipt_signing_key_ids",
                }
                for attribute in ast.walk(node)
            )
            if has_normalizer and references_key_fields:
                observed.append((path.relative_to(GATEWAY_ROOT).as_posix(), node.name))

    assert observed == [("config.py", "_configured_candidate_receipt_signing_key_ids")]
    assert consumers == {
        "_validate_signing_key_configuration": True,
        "candidate_receipt_signer": True,
    }






def test_artifact_capacity_consumers_share_filesystem_measurement_owner():
    consumers = (
        GATEWAY_ROOT / "artifacts.py",
        GATEWAY_DEPLOY_ROOT / "check_artifact_capacity.py",
    )
    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = {
            node.func.id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert {"dedicated_filesystem_issue", "available_bytes"} <= calls, path
        assert not any(
            isinstance(node, ast.Attribute) and node.attr == "statvfs"
            for node in ast.walk(tree)
        ), path

    owner = ast.parse((GATEWAY_ROOT / "artifact_filesystem.py").read_text(encoding="utf-8"))
    assert sum(
        isinstance(node, ast.Attribute) and node.attr == "statvfs"
        for node in ast.walk(owner)
    ) == 1






def test_unintegrated_authorization_environment_fails_closed(monkeypatch):
    expected = {
        "GATEWAY_PAID_AUTHORIZATION_ISSUER",
        "GATEWAY_PAID_AUTHORIZATION_POLICY_VERSION",
        "GATEWAY_PAID_AUTHORIZATION_PUBLIC_KEYS_JSON",
        "GATEWAY_CREDIT_AUTHORIZATION_ISSUER",
        "GATEWAY_CREDIT_AUTHORIZATION_POLICY_VERSION",
        "GATEWAY_CREDIT_AUTHORIZATION_PUBLIC_KEYS_JSON",
    }
    assert set(_UNINTEGRATED_AUTHORIZATION_ENV) == expected
    for setting in expected:
        monkeypatch.delenv(setting, raising=False)

    for setting in expected:
        monkeypatch.setenv(setting, "configured-value")
        with pytest.raises(ValueError, match="not integrated into the Gateway runtime") as error:
            Settings.from_env()
        assert "configured-value" not in str(error.value)
        monkeypatch.delenv(setting)


@pytest.mark.parametrize(("raw", "expected"), [
    ("true", True),
    ("TRUE", True),
    (" false ", False),
])
def test_boolean_environment_parser_accepts_explicit_values(raw, expected):
    assert _read_bool_environment({"GATEWAY_HOSTED": raw}, "GATEWAY_HOSTED") is expected


def test_boolean_environment_parser_uses_default_only_when_unset():
    assert _read_bool_environment({}, "GATEWAY_HOSTED") is False
    assert _read_bool_environment({}, "GATEWAY_HOSTED", default=True) is True
    with pytest.raises(ValueError, match="GATEWAY_HOSTED must be 'true' or 'false'"):
        _read_bool_environment({"GATEWAY_HOSTED": ""}, "GATEWAY_HOSTED")


@pytest.mark.parametrize("raw", ["tru", "yes", "1", "enabled"])
def test_boolean_environment_parser_rejects_ambiguous_values(raw):
    with pytest.raises(ValueError, match="must be 'true' or 'false'"):
        _read_bool_environment({"GATEWAY_ENABLE_MODAL": raw}, "GATEWAY_ENABLE_MODAL")


def test_settings_environment_parser_uses_one_strict_boolean_contract(monkeypatch):
    names = {
        "GATEWAY_ENABLE_MODAL",
        "GATEWAY_ENABLE_RUNPOD_BRIDGE",
        "GATEWAY_ENABLE_RUNPOD_EVIDENCE",
        "GATEWAY_ENABLE_KAGGLE",
        "GATEWAY_ENABLE_KAGGLE_EVIDENCE",
        "GATEWAY_ENABLE_HUGGINGFACE_SPACE",
        "GATEWAY_ENABLE_HUGGINGFACE_SPACE_EVIDENCE",
        "GATEWAY_HOSTED",
    }
    config_source = (GATEWAY_ROOT / "config.py").read_text(encoding="utf-8")
    factory = ast.parse(config_source)
    settings = next(
        node for node in factory.body
        if isinstance(node, ast.ClassDef) and node.name == "Settings")
    from_environment = next(
        node for node in settings.body
        if isinstance(node, ast.FunctionDef) and node.name == "from_environment")
    boolean_names = {
        node.args[1].value for node in ast.walk(from_environment)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "_read_bool_environment" and len(node.args) >= 2 and
        isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)
    }
    assert boolean_names == names

    for name in names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GATEWAY_ENABLE_MODAL", "TRUE")
    assert Settings.from_env().enable_modal is True
    monkeypatch.setenv("GATEWAY_ENABLE_MODAL", "tru")
    with pytest.raises(ValueError, match="GATEWAY_ENABLE_MODAL must be 'true' or 'false'"):
        Settings.from_env()


def test_settings_from_environment_uses_only_the_supplied_snapshot(monkeypatch):
    monkeypatch.setenv("GATEWAY_ENABLE_MODAL", "true")
    monkeypatch.setenv("GATEWAY_DATABASE_URL", "not-used-by-explicit-snapshot")

    settings = Settings.from_environment({})

    assert settings.enable_modal is False
    assert settings.database_url == "sqlite:///./gateway-local.db"
    assert Settings.from_env().enable_modal is True
