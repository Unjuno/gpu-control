"""Test Gateway configuration and deployment validation contracts."""
import pytest

from gpu_gateway.config import Settings


def test_hosted_sqlite_and_unsecured_origin_rejected():
    with pytest.raises(ValueError, match="HTTPS"):
        Settings(hosted=True,
                 client_ip_hash_key="unique-environment-secret-value-32bytes").validate()
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings(hosted=True, public_url="https://gateway.example",
                 client_ip_hash_key="unique-environment-secret-value-32bytes").validate()
    with pytest.raises(ValueError):
        Settings(public_url="http://example.com").validate()


def test_hosted_gateway_requires_unique_client_ip_hash_key():
    with pytest.raises(ValueError, match="GATEWAY_CLIENT_IP_HASH_KEY"):
        Settings(hosted=True, public_url="https://gateway.example",
                 database_url="postgresql+psycopg://user:pass@db.example/gateway",
                 client_ip_mode="trusted_proxy", trusted_proxy_cidrs=("10.0.0.0/8",)).validate_api_security()
    Settings(hosted=True, public_url="https://gateway.example",
             database_url="postgresql+psycopg://user:pass@db.example/gateway",
             client_ip_mode="trusted_proxy", trusted_proxy_cidrs=("10.0.0.0/8",),
             client_ip_hash_key="unique-environment-secret-value-32bytes").validate_api_security()


def test_hosted_worker_settings_do_not_require_api_client_ip_secret():
    # Dedicated worker/supervisor units load only gateway.env, never api.env.
    settings = Settings(hosted=True, public_url="https://gateway.example",
                        database_url="postgresql+psycopg://user:pass@db.example/gateway")
    settings.validate()
    with pytest.raises(ValueError, match="client IP"):
        settings.validate_api_security()


def test_hosted_environment_uses_explicit_origin_not_platform_defaults(monkeypatch):
    monkeypatch.delenv("GATEWAY_DATABASE_URL", raising=False)
    monkeypatch.setenv("GATEWAY_PUBLIC_URL", "https://gateway.example")
    monkeypatch.setenv("GATEWAY_HOSTED", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example/db?sslmode=require")
    monkeypatch.setenv("GATEWAY_ARTIFACT_MIN_FREE_BYTES", "1073741824")
    monkeypatch.setenv("GATEWAY_CLIENT_IP_HASH_KEY", "unique-environment-secret-value-32bytes")

    settings = Settings.from_env()

    assert settings.database_url == "postgresql+psycopg://user:pass@db.example/db?sslmode=require"
    assert settings.public_url == "https://gateway.example"
    assert settings.hosted is True
    assert settings.artifact_min_free_bytes == 1073741824


def test_artifact_minimum_free_bytes_must_be_nonnegative_integer():
    with pytest.raises(ValueError, match="artifact_min_free_bytes"):
        Settings(artifact_min_free_bytes=-1).validate()
    with pytest.raises(ValueError, match="artifact_min_free_bytes"):
        Settings(artifact_min_free_bytes=True).validate()


def test_hugging_face_credentials_are_distinct_and_load_from_environment(monkeypatch):
    monkeypatch.setenv("HF_ARTIFACT_WRITE_TOKEN", "hf_artifact_only")
    monkeypatch.setenv("HF_SPACE_READ_TOKEN", "hf_space_and_billing_read")

    settings = Settings.from_env()

    assert settings.hf_artifact_write_token == "hf_artifact_only"
    assert settings.hf_space_read_token == "hf_space_and_billing_read"
    with pytest.raises(ValueError, match="must be distinct"):
        Settings(
            hf_artifact_write_token="hf_reused",
            hf_space_read_token="hf_reused",
        ).validate()


def test_kaggle_worker_token_is_required_for_execution_and_evidence(monkeypatch):
    monkeypatch.setenv("KAGGLE_API_TOKEN", "kaggle-worker-token")
    loaded = Settings.from_env()
    assert loaded.kaggle_api_token == "kaggle-worker-token"

    with pytest.raises(ValueError, match="execution requires a worker-only API token"):
        Settings(
            enable_kaggle=True,
            kaggle_username="owner",
            kaggle_staging_root="/var/lib/gpu-control/kaggle-stage",
        ).validate()
    with pytest.raises(ValueError, match="evidence collection requires a worker-only API token"):
        Settings(enable_kaggle_evidence=True).validate()
