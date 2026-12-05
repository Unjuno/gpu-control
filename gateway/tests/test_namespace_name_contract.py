"""Gateway consumes the repository-wide generated namespace/name contract."""

from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from gpu_control.namespace_name import NAMESPACE_NAME_FIELD_PATTERN, NAMESPACE_NAME_SCHEMA_PATTERN, is_namespace_name
from gpu_gateway.config import Settings
from gpu_gateway.experiment_api_contracts import ListInput, PrepareInput
from gpu_gateway.workload_config import Workload


def test_gateway_repository_boundaries_use_generated_namespace_name_owner():
    gateway_package = Path(__file__).parents[1] / "gpu_gateway"
    consumers = {
        "contracts.py": "NAMESPACE_NAME_FIELD_PATTERN",
        "config.py": "is_namespace_name",
        "experiment_api_contracts.py": "NAMESPACE_NAME_FIELD_PATTERN",
        "workload_config.py": "is_namespace_name",
    }
    duplicate = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
    for filename, owner in consumers.items():
        source = (gateway_package / filename).read_text(encoding="utf-8")
        assert owner in source
        assert duplicate not in source

    accepted = ("owner/repo", "huggingface.co/model", "_owner/.repo", "a-b/c.d")
    rejected = ("owner", "owner/repo/extra", "/repo", "owner/", "owner/repo\n", " owner/repo")
    assert all(is_namespace_name(value) for value in accepted)
    assert all(not is_namespace_name(value) for value in rejected)
    assert NAMESPACE_NAME_FIELD_PATTERN == "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)$"
    assert NAMESPACE_NAME_SCHEMA_PATTERN.endswith("(?![\\s\\S])")

    valid_prepare = {"repository": "owner/repo", "commit": "a" * 40,
                     "workload": "demo", "idempotency_key": "prepare-key-001"}
    assert PrepareInput(**valid_prepare).repository == "owner/repo"
    with pytest.raises(ValidationError):
        PrepareInput(**{**valid_prepare, "repository": "owner/repo\n"})
    assert ListInput(repository="owner/repo").repository == "owner/repo"
    with pytest.raises(ValidationError):
        ListInput(repository="owner/repo\n")
    assert Workload(provider="runpod", source_repository="owner/repo", source_sha="a" * 40)
    with pytest.raises(ValidationError):
        Workload(provider="runpod", source_repository="owner/repo\n", source_sha="a" * 40)

    settings = Settings.from_environment({})
    replace(settings, hf_artifact_repositories=("owner/private-artifacts",)).validate()
    with pytest.raises(ValueError, match="artifact repository allowlist is invalid"):
        replace(settings, hf_artifact_repositories=("owner/repo\n",)).validate()
    replace(
        settings,
        enable_huggingface_space=True,
        hf_space_allowlist=("owner/approved-space",),
    ).validate()
    with pytest.raises(ValueError, match="Space allowlist is invalid"):
        replace(
            settings,
            enable_huggingface_space=True,
            hf_space_allowlist=("owner/repo\n",),
        ).validate()
