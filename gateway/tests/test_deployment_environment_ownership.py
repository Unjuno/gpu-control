"""Gateway deployment environment template ownership contracts."""
import re
from pathlib import Path

import pytest

from configuration_environment_test_support import (
    _settings_all_environment_names,
    LOCAL_CPU_POLICY_PATH,
    REGISTRY_SETTINGS,
)
from gpu_gateway.artifact_capacity_config import ARTIFACT_CAPACITY_ENVIRONMENT_NAMES
from gpu_gateway.config import _UNINTEGRATED_AUTHORIZATION_ENV

GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"
GATEWAY_DEPLOY_ROOT = GATEWAY_ROOT.parent / "deploy"
CONFIGURATION_OWNERSHIP_DOC = GATEWAY_ROOT.parents[1] / "docs" / "architecture" / "configuration-ownership.md"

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


def _active_environment_values(template_name):
    values = {}
    for line in (GATEWAY_DEPLOY_ROOT / template_name).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value
    return values


def _is_secret_placeholder(key, value):
    if not value or value == "REDACTED":
        return True
    if key == "GATEWAY_DATABASE_URL":
        return ":REPLACE@DB_HOST:" in value
    return value.startswith(("REPLACE_WITH_", "BASE64_OF_"))


def _gateway_runtime_environment_names():
    return (
        _settings_all_environment_names(
            GATEWAY_ROOT,
            ARTIFACT_CAPACITY_ENVIRONMENT_NAMES,
            _UNINTEGRATED_AUTHORIZATION_ENV,
        )
        | REGISTRY_SETTINGS
        | {LOCAL_CPU_POLICY_PATH, "GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"}
        | MODAL_SDK_ENVIRONMENT_SETTINGS
    )


def test_deployment_environment_templates_match_the_scoped_inventory():
    templates = {path.name: path for path in GATEWAY_DEPLOY_ROOT.glob("*.env.example")}
    assert set(templates) == set(DEPLOY_TEMPLATE_SETTINGS)

    configured_names = set()
    for name, path in templates.items():
        observed = set(_parse_deployment_template(name, path.read_text(encoding="utf-8")))
        assert observed == DEPLOY_TEMPLATE_SETTINGS[name], name
        configured_names.update(observed)

    owned_names = _gateway_runtime_environment_names()
    assert configured_names <= owned_names
    assert set(EXPLICITLY_UNTEMPLATED_SETTINGS) <= owned_names
    assert owned_names <= configured_names | set(EXPLICITLY_UNTEMPLATED_SETTINGS)


def test_gateway_runtime_setting_inventory_documents_every_environment_name():
    document = CONFIGURATION_OWNERSHIP_DOC.read_text(encoding="utf-8")
    heading = "### Gateway runtime setting inventory"
    assert document.count(heading) == 1
    start = document.index(heading)
    next_subsection = re.search(r"(?m)^### ", document[start + len(heading):])
    end = (start + len(heading) + next_subsection.start()
           if next_subsection else len(document))
    inventory = document[start:end]
    documented_names = set(re.findall(r"`([A-Z][A-Z0-9_]*)`", inventory))
    missing = sorted(_gateway_runtime_environment_names() - documented_names)
    assert not missing, f"Gateway runtime setting inventory omits: {', '.join(missing)}"


def test_artifact_capacity_has_one_deployment_template_owner():
    capacity_keys = {"GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"}
    templates = {
        path.name: set(_parse_deployment_template(path.name, path.read_text(encoding="utf-8")))
        for path in GATEWAY_DEPLOY_ROOT.glob("*.env.example")
    }
    owners = {name for name, keys in templates.items() if keys & capacity_keys}
    assert owners == {"capacity.env.example"}
    assert templates["capacity.env.example"] == capacity_keys


def test_shared_deployment_environment_uses_public_https_and_persistent_artifacts():
    values = _parse_deployment_template(
        "gateway.env.example",
        (GATEWAY_DEPLOY_ROOT / "gateway.env.example").read_text(encoding="utf-8"),
    )
    capacity = _parse_deployment_template(
        "capacity.env.example",
        (GATEWAY_DEPLOY_ROOT / "capacity.env.example").read_text(encoding="utf-8"),
    )
    assert values["GATEWAY_PUBLIC_URL"].startswith("https://")
    assert capacity["GATEWAY_ARTIFACT_DIR"] == "/var/lib/gpu-control/artifacts"
    assert int(capacity["GATEWAY_ARTIFACT_MIN_FREE_BYTES"]) > 0
    assert values["GATEWAY_ENABLE_MODAL"] == "false"
    assert values["GATEWAY_ENABLE_RUNPOD_BRIDGE"] == "false"
    assert values["GATEWAY_ENABLE_KAGGLE"] == "false"
    assert values["GATEWAY_ENABLE_HUGGINGFACE_SPACE"] == "false"
    assert values["GATEWAY_KAGGLE_STAGING_ROOT"] == "/var/lib/gpu-control/kaggle-stage"
    assert values["GATEWAY_KAGGLE_SOURCE_CACHE_ROOT"] == "/opt/gpu-control/source-cache/orbitune"
    assert values["GATEWAY_HF_ARTIFACT_REPOSITORIES"].count("/") == 1
    assert values["GATEWAY_HF_SPACE_ALLOWLIST"].count("/") == 1
    assert values["GATEWAY_HOSTED"] == "true"
    assert "GATEWAY_DATABASE_URL" not in values
    assert values["GATEWAY_CLIENT_IP_MODE"] == "trusted_proxy"
    assert values["GATEWAY_TRUSTED_PROXY_CIDRS"] == "127.0.0.1/32,::1/128"
    assert "GATEWAY_COOKIE_KEY" not in values
    assert "GATEWAY_OIDC_CLIENT_SECRET" not in values


def test_authentication_database_and_capacity_values_stay_in_their_templates():
    api = _active_environment_values("api.env.example")
    api_db = _active_environment_values("api-db.env.example")
    worker_db = _active_environment_values("worker-db.env.example")
    migrate_db = _active_environment_values("migrate-db.env.example")
    capacity = _active_environment_values("capacity.env.example")
    api_example = (GATEWAY_DEPLOY_ROOT / "api.env.example").read_text(encoding="utf-8")

    assert "# GATEWAY_COOKIE_KEY=" in api_example
    assert "does not use this" in api_example
    assert "Fernet.generate_key()" in api_example
    assert "GATEWAY_COOKIE_KEY" not in api
    assert "GATEWAY_OIDC_CLIENT_SECRET" not in api
    assert "GATEWAY_CLIENT_IP_HASH_KEY" not in api
    assert all("GATEWAY_DATABASE_URL" in source
               for source in (api_db, worker_db, migrate_db))
    assert "gpu_control_api:" in api_db["GATEWAY_DATABASE_URL"]
    assert "gpu_control_worker:" in worker_db["GATEWAY_DATABASE_URL"]
    assert "gpu_control_migrate:" in migrate_db["GATEWAY_DATABASE_URL"]
    assert all("sslmode=verify-full" in source["GATEWAY_DATABASE_URL"]
               for source in (api_db, worker_db, migrate_db))
    assert all("sslrootcert=/etc/ssl/certs/ca-certificates.crt" in source["GATEWAY_DATABASE_URL"]
               for source in (api_db, worker_db, migrate_db))
    assert "GATEWAY_CLIENT_IP_HASH_KEY=" in api_example
    assert "GATEWAY_CLIENT_IP_HASH_KEY=" not in (
        GATEWAY_DEPLOY_ROOT / "gateway.env.example").read_text(encoding="utf-8")
    assert not (GATEWAY_DEPLOY_ROOT.parent / ".env.example").exists(), (
        "The superseded mixed API template must not compete with the split deployment files")
    assert not {"GATEWAY_DATABASE_URL", "GATEWAY_COOKIE_KEY",
                "GATEWAY_OIDC_CLIENT_SECRET"} & capacity.keys()
    assert set(capacity) == {"GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"}
    gateway = _active_environment_values("gateway.env.example")
    assert not {"GATEWAY_ARTIFACT_DIR", "GATEWAY_ARTIFACT_MIN_FREE_BYTES"} & gateway.keys()
    assert "--no-proxy-headers" in (
        GATEWAY_DEPLOY_ROOT.parent / "Dockerfile").read_text(encoding="utf-8")


def test_provider_signing_and_evidence_credentials_use_separate_templates():
    api_example = (GATEWAY_DEPLOY_ROOT / "api.env.example").read_text(encoding="utf-8")
    secret_example = (GATEWAY_DEPLOY_ROOT / "worker-secrets.env.example").read_text(encoding="utf-8")
    assert "MODAL_TOKEN_ID" in secret_example and "MODAL_TOKEN_SECRET" in secret_example
    assert "KAGGLE_API_TOKEN" in secret_example
    assert "HF_ARTIFACT_WRITE_TOKEN" in secret_example
    assert "HF_SPACE_READ_TOKEN" in secret_example
    assert "HF_TOKEN" not in secret_example
    assert "GATEWAY_PROVIDER_ACCOUNT_SCOPE_HMAC_KEY_B64" not in secret_example
    assert "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64" not in secret_example
    assert "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64" not in secret_example

    evidence_example = (GATEWAY_DEPLOY_ROOT / "provider-evidence.env.example").read_text(encoding="utf-8")
    assert "root:root mode 0600" in evidence_example
    assert "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64" not in evidence_example
    assert "RUNPOD_API_KEY" in evidence_example
    assert "GATEWAY_ENABLE_RUNPOD_EVIDENCE" in evidence_example
    assert "GATEWAY_ENABLE_KAGGLE_EVIDENCE" in evidence_example
    assert "GATEWAY_ENABLE_HUGGINGFACE_SPACE_EVIDENCE" in evidence_example
    assert "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64" not in api_example
    assert "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64" not in api_example

    common_example = (GATEWAY_DEPLOY_ROOT / "gateway.env.example").read_text(encoding="utf-8")
    assert "GATEWAY_RUNPOD_FACTORY" not in common_example
    worker_provider_example = (
        GATEWAY_DEPLOY_ROOT / "worker-provider.env.example").read_text(encoding="utf-8")
    assert "GATEWAY_RUNPOD_FACTORY" in worker_provider_example
    assert all(line.lstrip().startswith("#")
               for line in worker_provider_example.splitlines() if line.strip())
    assert "GATEWAY_PROVIDER_EVIDENCE_PUBLIC_KEYS_JSON" in common_example
    assert "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64" not in common_example
    assert "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64" not in common_example
    assert "GATEWAY_MAX_JOB_COST_USD=1" in common_example
    assert "GATEWAY_MODAL_APP=gpu-control" in common_example

    signing_example = (GATEWAY_DEPLOY_ROOT / "worker-crypto.env.example").read_text(encoding="utf-8")
    assert "GATEWAY_PROVIDER_EVIDENCE_SIGNING_KEY_B64" in signing_example
    assert "GATEWAY_CANDIDATE_RECEIPT_SIGNING_KEY_B64" in signing_example
    assert "GATEWAY_PROVIDER_ACCOUNT_SCOPE_HMAC_KEY_B64" in signing_example
    assert "root:root mode 0600" in signing_example
    assert all(line.lstrip().startswith("#")
               for line in signing_example.splitlines() if line.strip())
    assert all(line.lstrip().startswith("#")
               for line in secret_example.splitlines() if line.strip())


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
