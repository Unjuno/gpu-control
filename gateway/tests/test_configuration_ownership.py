"""Guard Gateway configuration ownership and workload source snapshots."""
import ast
import json
import re
from pathlib import Path

import pytest

from gpu_gateway.artifact_capacity_config import ARTIFACT_CAPACITY_ENVIRONMENT_NAMES
from gpu_gateway.config import (
    Settings,
    _comma_separated_values,
    _read_bool_environment,
    _UNINTEGRATED_AUTHORIZATION_ENV,
)
from gpu_gateway.workload_config import load_workloads, workload_registry_source
from gpu_gateway.scopes import (
    EXPERIMENTS_CANCEL,
    EXPERIMENTS_READ,
    EXPERIMENTS_RUN,
    GATEWAY_SCOPES,
    LOCAL_OAUTH_SCOPES,
    OFFLINE_ACCESS,
)


GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"
GATEWAY_DEPLOY_ROOT = GATEWAY_ROOT.parent / "deploy"
REGISTRY_SETTINGS = {"GATEWAY_WORKLOADS_JSON", "GATEWAY_WORKLOADS_FILE"}
LOCAL_CPU_POLICY_PATH = "GATEWAY_LOCAL_CPU_POLICY_FILE"
MODAL_SDK_ENVIRONMENT_SETTINGS = {"MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET"}
EXPLICITLY_UNTEMPLATED_SETTINGS = {
    "DATABASE_URL": "Legacy fallback alias; deployment units use the scoped GATEWAY_DATABASE_URL.",
    "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_ID": (
        "Legacy single-key setting; deployment uses the key-ID set contract."
    ),
    **{
        name: "Rejected by the Gateway because paid/credit authorization is not integrated."
        for name in _UNINTEGRATED_AUTHORIZATION_ENV
    },
    "GATEWAY_WORKLOADS_JSON": (
        "Inline workload JSON is reserved for local/test configuration; deployments use the file path."
    ),
}
SECRET_TEMPLATE_SETTINGS = {
    "GATEWAY_DATABASE_URL", "GATEWAY_CLIENT_IP_HASH_KEY", "GATEWAY_COOKIE_KEY",
    "GATEWAY_OIDC_CLIENT_SECRET", "GATEWAY_SITES_DELEGATION_HMAC_KEY_B64",
    "RUNPOD_API_KEY", "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64",
    "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64",
    "GATEWAY_PROVIDER_ACCOUNT_SCOPE_HMAC_KEY_B64", "MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET",
    "KAGGLE_API_TOKEN", "HF_ARTIFACT_WRITE_TOKEN", "HF_SPACE_READ_TOKEN",
}
DEPLOY_TEMPLATE_SETTINGS = {
    "api-db.env.example": {"GATEWAY_DATABASE_URL"},
    "api.env.example": {
        "GATEWAY_ALLOWED_SUBJECTS", "GATEWAY_CLIENT_IP_HASH_KEY", "GATEWAY_CLIENT_IP_MODE",
        "GATEWAY_COOKIE_KEY", "GATEWAY_OIDC_AUTHORIZATION_ENDPOINT", "GATEWAY_OIDC_CLIENT_ID",
        "GATEWAY_OIDC_CLIENT_SECRET", "GATEWAY_OIDC_ISSUER", "GATEWAY_OIDC_JWKS_URL",
        "GATEWAY_OIDC_TOKEN_ENDPOINT", "GATEWAY_SITES_DELEGATION_HMAC_KEY_B64",
        "GATEWAY_SITES_DELEGATION_KEY_ID", "GATEWAY_TRUSTED_PROXY_CIDRS",
    },
    "capacity.env.example": {"GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"},
    "gateway.env.example": {
        "GATEWAY_CANDIDATE_RECEIPT_PUBLIC_KEYS_JSON", "GATEWAY_CLIENT_IP_MODE",
        "GATEWAY_ENABLE_HUGGINGFACE_SPACE", "GATEWAY_ENABLE_KAGGLE", "GATEWAY_ENABLE_MODAL",
        "GATEWAY_ENABLE_RUNPOD_BRIDGE", "GATEWAY_HF_ARTIFACT_REPOSITORIES",
        "GATEWAY_HF_SPACE_ALLOWLIST", "GATEWAY_HOSTED", "GATEWAY_KAGGLE_SOURCE_CACHE_ROOT",
        "GATEWAY_KAGGLE_STAGING_ROOT", "GATEWAY_KAGGLE_USERNAME", "GATEWAY_LOCAL_CPU_POLICY_FILE",
        "GATEWAY_MAX_INFLIGHT", "GATEWAY_MAX_JOB_COST_USD", "GATEWAY_MODAL_APP",
        "GATEWAY_PROVIDER_EVIDENCE_PUBLIC_KEYS_JSON", "GATEWAY_PUBLIC_URL",
        "GATEWAY_TRUSTED_PROXY_CIDRS", "GATEWAY_WORKLOADS_FILE",
    },
    "migrate-db.env.example": {"GATEWAY_DATABASE_URL"},
    "provider-evidence.env.example": {
        "GATEWAY_ENABLE_HUGGINGFACE_SPACE_EVIDENCE", "GATEWAY_ENABLE_KAGGLE_EVIDENCE",
        "GATEWAY_ENABLE_RUNPOD_EVIDENCE", "RUNPOD_API_KEY",
    },
    "worker-crypto.env.example": {
        "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64",
        "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_IDS",
        "GATEWAY_PROVIDER_ACCOUNT_SCOPE_HMAC_KEY_B64",
        "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64",
        "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_ID",
    },
    "worker-db.env.example": {"GATEWAY_DATABASE_URL"},
    "worker-provider.env.example": {"GATEWAY_RUNPOD_FACTORY"},
    "worker-secrets.env.example": {
        "GATEWAY_RUNPOD_ACCOUNT_SCOPE_ID", "HF_ARTIFACT_WRITE_TOKEN", "HF_SPACE_READ_TOKEN",
        "KAGGLE_API_TOKEN", "MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET",
    },
}


def _settings_factory():
    path = GATEWAY_ROOT / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    settings = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Settings")
    return next(
        node for node in settings.body
        if isinstance(node, ast.FunctionDef) and node.name == "from_environment"
    )


def _settings_environment_names():
    factory = _settings_factory()
    names = {
        node.args[0].value for node in ast.walk(factory)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
        node.func.attr == "get" and isinstance(node.func.value, ast.Name) and
        node.func.value.id == "e" and node.args and isinstance(node.args[0], ast.Constant) and
        isinstance(node.args[0].value, str)
    }
    names.update(ARTIFACT_CAPACITY_ENVIRONMENT_NAMES)
    return names


def _settings_all_environment_names():
    names = _settings_environment_names()
    names.update(_UNINTEGRATED_AUTHORIZATION_ENV)
    factory = _settings_factory()
    names.update(
        node.args[1].value for node in ast.walk(factory)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
        node.func.id == "_read_bool_environment" and len(node.args) > 1 and
        isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)
    )
    return names


def _parse_deployment_template(template_name, content):
    values = {}
    for line in content.splitlines():
        stripped = line.lstrip()
        commented = stripped.startswith("#")
        if commented:
            stripped = stripped[1:].lstrip()
            first_token = stripped.split(maxsplit=1)[0] if stripped else ""
            if "=" not in first_token:
                continue
        elif "=" not in stripped:
            continue

        key, _, value = stripped.partition("=")
        key = key.strip()
        value = value.strip()
        if re.fullmatch(r"[A-Z][A-Z0-9_]*", key) is None:
            raise AssertionError(f"{template_name}: invalid environment key syntax")
        if key in values:
            raise AssertionError(f"{template_name}: duplicate environment key {key}")
        if key in SECRET_TEMPLATE_SETTINGS and not _is_secret_placeholder(key, value):
            raise AssertionError(
                f"{template_name}: secret setting {key} must be empty or a placeholder"
            )
        values[key] = value
    return values


def _is_secret_placeholder(key, value):
    if not value or value == "REDACTED":
        return True
    if key == "GATEWAY_DATABASE_URL":
        return ":REPLACE@DB_HOST:" in value
    return value.startswith(("REPLACE_WITH_", "BASE64_OF_"))


def _is_os_environ(node, os_module_names=None):
    os_module_names = {"os"} if os_module_names is None else os_module_names
    return (isinstance(node, ast.Attribute) and node.attr == "environ" and
            isinstance(node.value, ast.Name) and node.value.id in os_module_names)


def _process_environment_aliases(tree):
    os_modules = {"os"}
    environ_names = set()
    getenv_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    os_modules.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                if alias.name == "*":
                    environ_names.add("environ")
                    getenv_names.add("getenv")
                elif alias.name == "environ":
                    environ_names.add(alias.asname or alias.name)
                elif alias.name == "getenv":
                    getenv_names.add(alias.asname or alias.name)
    return os_modules, environ_names, getenv_names


def _reads_process_environment(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    os_modules, environ_names, getenv_names = _process_environment_aliases(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if ((node.attr == "environ" and node.value.id in os_modules) or
                    (node.attr == "getenv" and node.value.id in os_modules)):
                return True
        if isinstance(node, ast.Name) and node.id in environ_names | getenv_names:
            return True
    return False


def _process_environment_accesses(tree):
    os_modules, environ_names, getenv_names = _process_environment_aliases(tree)
    accesses = []
    for node in ast.walk(tree):
        if _is_os_environ(node, os_modules):
            accesses.append(node)
        elif (isinstance(node, ast.Attribute) and node.attr == "getenv" and
              isinstance(node.value, ast.Name) and node.value.id in os_modules):
            accesses.append(node)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
              node.func.id in getenv_names):
            accesses.append(node)
        elif isinstance(node, ast.Name) and node.id in environ_names:
            accesses.append(node)
    return accesses


def _is_environment_binding(node, os_module_names=None):
    if _is_os_environ(node, os_module_names):
        return True
    return (isinstance(node, ast.IfExp) and
            (_is_environment_binding(node.body, os_module_names) or
             _is_environment_binding(node.orelse, os_module_names)))


def _environment_aliases(tree, parameter_names=()):
    aliases = set()
    aliases.update(parameter_names)
    os_module_names, imported_environment_names, _ = _process_environment_aliases(tree)
    aliases.update(imported_environment_names)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_environment_binding(node.value, os_module_names):
            aliases.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif (isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.AST) and
              _is_environment_binding(node.value, os_module_names) and
              isinstance(node.target, ast.Name)):
            aliases.add(node.target.id)
    changed = True
    while changed:
        changed = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name) and node.value.id in aliases:
                targets = {target.id for target in node.targets if isinstance(target, ast.Name)}
            elif (isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.Name) and
                  node.value.id in aliases and isinstance(node.target, ast.Name)):
                targets = {node.target.id}
            else:
                continue
            new_aliases = targets - aliases
            if new_aliases:
                aliases.update(new_aliases)
                changed = True
    return aliases


def _environment_reads(path, names):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    os_module_names, _, imported_getenv_names = _process_environment_aliases(tree)
    explicit_environment_parameters = {
        argument.arg
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "from_environment"
        for argument in node.args.args
        if argument.arg == "environment"
    }
    aliases = _environment_aliases(tree, explicit_environment_parameters)
    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            setting = node.args[0].value
            if setting in names and (
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "get" and
                     ((isinstance(node.func.value, ast.Name) and node.func.value.id in aliases) or
                      _is_os_environ(node.func.value, os_module_names))) or
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "getenv" and
                     isinstance(node.func.value, ast.Name) and node.func.value.id in os_module_names) or
                    (isinstance(node.func, ast.Name) and node.func.id in imported_getenv_names)):
                reads.add(setting)
        if (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and
                node.slice.value in names and
                ((isinstance(node.value, ast.Name) and node.value.id in aliases) or
                 _is_os_environ(node.value, os_module_names))):
            reads.add(node.slice.value)
    return reads


def _route_paths(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        decorator.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for decorator in node.decorator_list
        if isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr in {"get", "post", "put", "patch", "delete", "api_route"}
        and decorator.args
        and isinstance(decorator.args[0], ast.Constant)
        and isinstance(decorator.args[0].value, str)
    }


def test_settings_environment_is_owned_by_the_settings_factory():
    names = _settings_environment_names()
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


def test_deployment_environment_templates_match_the_scoped_inventory():
    templates = {path.name: path for path in GATEWAY_DEPLOY_ROOT.glob("*.env.example")}
    assert set(templates) == set(DEPLOY_TEMPLATE_SETTINGS)

    configured_names = set()
    for name, path in templates.items():
        observed = set(_parse_deployment_template(name, path.read_text(encoding="utf-8")))
        assert observed == DEPLOY_TEMPLATE_SETTINGS[name], name
        configured_names.update(observed)

    owned_names = (
        _settings_all_environment_names()
        | REGISTRY_SETTINGS
        | {LOCAL_CPU_POLICY_PATH, "GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"}
        | MODAL_SDK_ENVIRONMENT_SETTINGS
    )
    assert configured_names <= owned_names
    assert set(EXPLICITLY_UNTEMPLATED_SETTINGS) <= owned_names
    assert owned_names <= configured_names | set(EXPLICITLY_UNTEMPLATED_SETTINGS)


def test_artifact_capacity_has_one_deployment_template_owner():
    capacity_keys = {"GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"}
    templates = {
        path.name: set(_parse_deployment_template(path.name, path.read_text(encoding="utf-8")))
        for path in GATEWAY_DEPLOY_ROOT.glob("*.env.example")
    }
    owners = {name for name, keys in templates.items() if keys & capacity_keys}
    assert owners == {"capacity.env.example"}
    assert templates["capacity.env.example"] == capacity_keys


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


def test_deployment_template_parser_rejects_secret_values_without_echoing_them():
    sentinel = "synthetic-private-token-value"
    with pytest.raises(AssertionError) as error:
        _parse_deployment_template("worker-secrets.env.example", f"KAGGLE_API_TOKEN={sentinel}")
    assert "KAGGLE_API_TOKEN" in str(error.value)
    assert sentinel not in str(error.value)


@pytest.mark.parametrize(
    "line", ["gateway-token=placeholder", "# gateway-token=placeholder"]
)
def test_deployment_template_parser_rejects_malformed_assignment_names(line):
    with pytest.raises(AssertionError, match="invalid environment key syntax"):
        _parse_deployment_template("gateway.env.example", line)


def test_process_environment_reads_stay_in_explicit_gateway_owners():
    owners = {
        "admission.py",
        "config.py",
        "local_backend.py",
        "workload_config.py",
    }
    observed = {
        path.relative_to(GATEWAY_ROOT).as_posix()
        for path in GATEWAY_ROOT.rglob("*.py")
        if _reads_process_environment(path)
    }
    assert observed == owners


def test_process_environment_owner_scan_covers_import_aliases(tmp_path):
    module = tmp_path / "environment_reader.py"
    module.write_text(
        "import os as operating_system\n"
        "operating_system.environ.get('DIRECT')\n"
        "from os import environ as environment, getenv as read_env\n"
        "environment.get('IMPORTED')\n"
        "read_env('FUNCTION')\n",
        encoding="utf-8",
    )
    assert _reads_process_environment(module)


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


def test_process_environment_access_stays_at_settings_wrapper():
    tree = ast.parse((GATEWAY_ROOT / "config.py").read_text(encoding="utf-8"))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    methods = {
        node.name: node for node in settings.body
        if isinstance(node, ast.FunctionDef)
    }
    wrapper = methods["from_env"]
    parser = methods["from_environment"]
    assert sum(_is_os_environ(node) for node in ast.walk(wrapper)) == 1
    assert not any(_is_os_environ(node) for node in ast.walk(parser))
    accesses = _process_environment_accesses(tree)
    assert len(accesses) == 1
    assert accesses[0] in set(ast.walk(wrapper))
    delegates = [
        node for node in ast.walk(wrapper)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "from_environment"
    ]
    assert len(delegates) == 1
    assert len(delegates[0].args) == 1 and _is_os_environ(delegates[0].args[0])


def test_environment_read_scanner_covers_common_python_access_forms(tmp_path):
    module = tmp_path / "settings_reader.py"
    module.write_text(
        "import os\n"
        "env = os.environ\n"
        "os.getenv('DIRECT_GETENV')\n"
        "env.get('ALIASED_GET')\n"
        "os.environ.get('DIRECT_GET')\n"
        "os.environ['DIRECT_SUBSCRIPT']\n"
        "from os import environ as imported_environment, getenv as read_environment\n"
        "imported_environment.get('IMPORTED')\n"
        "read_environment('FUNCTION')\n"
        "from os import *\n"
        "environ.get('WILDCARD_GET')\n"
        "getenv('WILDCARD_GETENV')\n"
        "def from_environment(environment):\n"
        "    explicit_snapshot = environment\n"
        "    explicit_snapshot.get('MAPPED')\n"
        "def other_reader():\n"
        "    import os as operating_system\n"
        "    from os import environ as local_environment\n"
        "    from os import getenv as read_environment\n"
        "    value = operating_system.environ.get('MODULE_ALIAS_GET')\n"
        "    value = operating_system.environ['MODULE_ALIAS_SUBSCRIPT']\n"
        "    value = operating_system.getenv('MODULE_ALIAS_GETENV')\n"
        "    value = local_environment.get('LOCAL_IMPORT')\n"
        "    return read_environment('LOCAL_GETENV')\n",
        encoding="utf-8",
    )
    expected = {"DIRECT_GETENV", "ALIASED_GET", "DIRECT_GET", "DIRECT_SUBSCRIPT",
                "IMPORTED", "FUNCTION", "MAPPED", "MODULE_ALIAS_GET",
                "MODULE_ALIAS_SUBSCRIPT", "MODULE_ALIAS_GETENV", "LOCAL_IMPORT", "LOCAL_GETENV",
                "WILDCARD_GET", "WILDCARD_GETENV"}
    assert _environment_reads(module, expected) == expected
    assert len(_process_environment_accesses(ast.parse(module.read_text(encoding="utf-8")))) == 13


def test_workload_model_and_registry_have_one_module_owner():
    import gpu_gateway.config as settings_config
    import gpu_gateway.workload_config as workload_config

    assert not hasattr(settings_config, "Workload")
    assert not hasattr(settings_config, "WorkloadRegistrySource")
    assert not hasattr(settings_config, "load_workloads")
    assert workload_config.Workload.__module__ == "gpu_gateway.workload_config"
    assert workload_config.WorkloadRegistrySource.__module__ == "gpu_gateway.workload_config"
    assert workload_config.load_workloads.__module__ == "gpu_gateway.workload_config"


def test_readiness_http_route_delegates_to_one_policy_owner():
    app_path = GATEWAY_ROOT / "app.py"
    app_tree = ast.parse(app_path.read_text(encoding="utf-8"), filename=str(app_path))
    create_app = next(node for node in app_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    readiness = next(node for node in ast.walk(create_app)
                     if isinstance(node, ast.FunctionDef) and node.name == "readiness")
    calls = [node for node in ast.walk(readiness)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
             and node.func.id == "gateway_readiness_response"]
    assert len(calls) == 1
    assert len(readiness.body) == 1
    assert isinstance(readiness.body[0], ast.Return)

    policy_path = GATEWAY_ROOT / "readiness.py"
    policy_tree = ast.parse(policy_path.read_text(encoding="utf-8"), filename=str(policy_path))
    owners = [node for node in policy_tree.body
              if isinstance(node, ast.FunctionDef) and node.name == "gateway_readiness_response"]
    assert len(owners) == 1


def test_mcp_http_route_delegates_transport_policy_to_one_owner():
    app_path = GATEWAY_ROOT / "app.py"
    app_tree = ast.parse(app_path.read_text(encoding="utf-8"), filename=str(app_path))
    create_app = next(node for node in app_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    mcp_route = next(node for node in ast.walk(create_app)
                     if isinstance(node, ast.AsyncFunctionDef) and node.name == "mcp")
    route_calls = [node for node in ast.walk(mcp_route)
                   if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                   and node.func.id == "handle_mcp_request"]
    assert len(route_calls) == 1
    assert len(mcp_route.body) == 2
    assert isinstance(mcp_route.body[0], ast.Expr)
    assert isinstance(mcp_route.body[1], ast.Return)

    transport_path = GATEWAY_ROOT / "mcp_transport.py"
    transport_tree = ast.parse(transport_path.read_text(encoding="utf-8"), filename=str(transport_path))
    owners = [node for node in transport_tree.body
              if isinstance(node, ast.AsyncFunctionDef) and node.name == "handle_mcp_request"]
    assert len(owners) == 1
    owner_calls = {node.func.id for node in ast.walk(owners[0])
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    owner_references = {node.id for node in ast.walk(owners[0]) if isinstance(node, ast.Name)}
    assert {"validate_headers", "required_chatgpt_scope", "_oauth_tool_auth_error"} <= owner_calls
    assert "dispatch" in owner_references
    assert not any(isinstance(node, ast.FunctionDef) and node.name == "_oauth_tool_auth_error"
                   for node in app_tree.body)

    app_imports = {alias.name for node in app_tree.body if isinstance(node, ast.ImportFrom)
                   for alias in node.names}
    app_module_imports = {alias.name for node in app_tree.body if isinstance(node, ast.Import)
                          for alias in node.names}
    assert "json" not in app_imports | app_module_imports

    inputs_path = GATEWAY_ROOT / "http_inputs.py"
    inputs_tree = ast.parse(inputs_path.read_text(encoding="utf-8"), filename=str(inputs_path))
    reader = next(node for node in inputs_tree.body
                  if isinstance(node, ast.ClassDef) and node.name == "RequestBodyReader")
    reader_methods = {node.name for node in reader.body
                      if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert reader_methods >= {
        "raw_body", "parse_json_body", "raw_json_body", "json_body", "form_body",
    }


def test_auth_http_routes_have_one_router_owner():
    auth_paths = {
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
        "/auth/login",
        "/auth/setup",
        "/auth/callback",
        "/auth/logout",
        "/api/session",
        "/.well-known/oauth-authorization-server",
        "/oauth/register",
        "/oauth/authorize",
        "/oauth/token",
        "/oauth/revoke",
    }

    app_paths = _route_paths(GATEWAY_ROOT / "app.py")
    auth_owner_paths = _route_paths(GATEWAY_ROOT / "auth_http.py")
    assert not (app_paths & auth_paths)
    assert auth_owner_paths == auth_paths


def test_sites_delegation_http_route_has_one_router_owner():
    app_paths = _route_paths(GATEWAY_ROOT / "app.py")
    sites_path = "/internal/sites/v1/tools/{name}"
    sites_tree = ast.parse((GATEWAY_ROOT / "sites_http.py").read_text(encoding="utf-8"))
    route_owners = [
        node for node in ast.walk(sites_tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "invoke_from_sites"
    ]
    assert sites_path not in app_paths
    assert len(route_owners) == 1
    assert any(
        isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr == "post"
        and decorator.args
        and isinstance(decorator.args[0], ast.Constant)
        and decorator.args[0].value == sites_path
        for decorator in route_owners[0].decorator_list
    )


def test_browser_tool_and_approval_http_routes_have_one_owner():
    browser_paths = {"/api/tools", "/api/tools/{name}", "/api/approvals/{run_id}"}
    app_paths = _route_paths(GATEWAY_ROOT / "app.py")
    owner_paths = _route_paths(GATEWAY_ROOT / "tools_http.py")
    assert not (app_paths & browser_paths)
    assert browser_paths <= owner_paths


def test_application_installs_shared_http_policies_once():
    app_tree = ast.parse((GATEWAY_ROOT / "app.py").read_text(encoding="utf-8"))
    factory = next(node for node in app_tree.body
                   if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    policy_calls = [node for node in ast.walk(factory)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "install_http_policies"]
    assert len(policy_calls) == 1
    assert not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and node.name in {"headers", "gateway_error"}
                   for node in factory.body)

    policy_tree = ast.parse((GATEWAY_ROOT / "http_policy.py").read_text(encoding="utf-8"))
    policy_factory = next(node for node in policy_tree.body
                          if isinstance(node, ast.FunctionDef)
                          and node.name == "install_http_policies")
    assert len([node for node in policy_factory.body
                if isinstance(node, ast.AsyncFunctionDef)
                and node.name in {"headers", "gateway_error"}]) == 2


def test_gateway_oauth_scope_identifiers_have_one_owner():
    expected = {EXPERIMENTS_READ, EXPERIMENTS_RUN, EXPERIMENTS_CANCEL, OFFLINE_ACCESS}
    found = {}
    for path in GATEWAY_ROOT.rglob("*.py"):
        if path.name == "scopes.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in expected:
                found.setdefault(node.value, set()).add(path)

    assert found == {}
    assert len(GATEWAY_SCOPES) == len(set(GATEWAY_SCOPES)) == 3
    assert LOCAL_OAUTH_SCOPES == (*GATEWAY_SCOPES, OFFLINE_ACCESS)


def test_workload_registry_environment_is_read_only_by_workload_config_owner():
    observed = {setting: [] for setting in REGISTRY_SETTINGS}
    for path in GATEWAY_ROOT.rglob("*.py"):
        for setting in _environment_reads(path, REGISTRY_SETTINGS):
            observed[setting].append(path.name)
    assert observed == {setting: ["workload_config.py"] for setting in REGISTRY_SETTINGS}


def test_local_cpu_policy_path_is_owned_by_admission():
    observed = []
    for path in GATEWAY_ROOT.rglob("*.py"):
        if LOCAL_CPU_POLICY_PATH in _environment_reads(path, {LOCAL_CPU_POLICY_PATH}):
            observed.append(path.name)
    assert observed == ["admission.py"]


def test_registry_source_snapshot_preserves_inline_precedence_and_legacy_default(tmp_path):
    inline = json.dumps({"inline": {"provider": "demo"}})
    source = workload_registry_source({
        "GATEWAY_WORKLOADS_JSON": inline,
        "GATEWAY_WORKLOADS_FILE": str(tmp_path / "missing.json"),
    })
    assert source.configured is True
    assert set(load_workloads(source)) == {"inline"}

    unconfigured = workload_registry_source({})
    assert unconfigured.configured is False
    assert set(load_workloads(unconfigured)) == {"demo"}


def test_registry_source_snapshot_loads_operator_file(tmp_path):
    registry_file = tmp_path / "workloads.json"
    registry_file.write_text(json.dumps({"from-file": {"provider": "demo"}}), encoding="utf-8")
    source = workload_registry_source({"GATEWAY_WORKLOADS_FILE": str(registry_file)})
    assert source.configured is True
    assert set(load_workloads(source)) == {"from-file"}
