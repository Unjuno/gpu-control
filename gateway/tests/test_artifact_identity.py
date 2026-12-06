"""Gateway artifact IDs have one lexical owner across storage and contracts."""

import ast
from pathlib import Path

import pytest

from gpu_control.hex import LOWERCASE_HEX_64_FRAGMENT, LOWERCASE_HEX_64_PATTERN
from gpu_gateway.artifact_identity import (
    artifact_blob_name,
    artifact_scope_name,
    ARTIFACT_BLOB_NAME_PATTERN,
    ARTIFACT_SHA256_FIELD_PATTERN,
    ARTIFACT_SCOPE_NAME_PATTERN,
    is_artifact_blob_name,
    is_artifact_id,
    is_artifact_sha256,
    is_artifact_scope_name,
)
from gpu_gateway.contracts import ArtifactMetadata
from gpu_gateway.experiment_api_contracts import ArtifactInput


def test_artifact_id_boundary_is_shared_by_contract_and_storage():
    accepted = ("a", "model.v1", "checkpoint_2", "artifact-3", "x" * 128)
    rejected = ("", ".hidden", "-leading", "with/slash", "with space", "x" * 129)

    assert all(is_artifact_id(value) for value in accepted)
    assert all(not is_artifact_id(value) for value in rejected)

    for artifact_id in accepted:
        assert ArtifactMetadata(
            artifact_id=artifact_id,
            sha256="a" * 64,
            size_bytes=0,
            media_type="application/octet-stream",
            expires_at=None,
        ).artifact_id == artifact_id
        assert ArtifactInput(run_id="a" * 32, artifact_id=artifact_id).artifact_id == artifact_id
    for artifact_id in rejected:
        try:
            ArtifactMetadata(
                artifact_id=artifact_id,
                sha256="a" * 64,
                size_bytes=0,
                media_type="application/octet-stream",
                expires_at=None,
            )
        except ValueError:
            continue
        raise AssertionError(f"contract accepted invalid artifact ID: {artifact_id!r}")

    gateway_package = Path(__file__).parents[1] / "gpu_gateway"
    for filename, owner in (
        ("artifacts.py", "is_artifact_id"),
        ("contracts.py", "ARTIFACT_ID_FIELD_PATTERN"),
        ("experiment_api_contracts.py", "ARTIFACT_ID_FIELD_PATTERN"),
    ):
        source = (gateway_package / filename).read_text(encoding="utf-8")
        assert owner in source
        assert r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}" not in source

    backup_source = (Path(__file__).parents[1] / "deploy" / "backup_generation.py").read_text(encoding="utf-8")
    assert "is_artifact_id" in backup_source
    assert r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}" not in backup_source


def test_artifact_scope_and_blob_names_have_one_shared_syntax_owner():
    assert ARTIFACT_SCOPE_NAME_PATTERN == LOWERCASE_HEX_64_PATTERN
    assert ARTIFACT_BLOB_NAME_PATTERN == rf"^{LOWERCASE_HEX_64_FRAGMENT}\.blob$"
    assert all(is_artifact_scope_name(value) for value in ("a" * 64, "0" * 64))
    assert all(not is_artifact_scope_name(value) for value in (
        "A" * 64, "a" * 63, "a" * 65, "g" * 64, "a" * 64 + "\n",
    ))
    assert all(is_artifact_blob_name(value) for value in (
        "b" * 64 + ".blob", "0" * 64 + ".blob",
    ))
    assert all(not is_artifact_blob_name(value) for value in (
        "B" * 64 + ".blob", "b" * 63 + ".blob", "b" * 64 + ".txt",
        "nested/" + "b" * 64 + ".blob",
    ))

    repository_root = Path(__file__).parents[2]
    consumers = (
        repository_root / "gateway" / "gpu_gateway" / "artifacts.py",
        repository_root / "gateway" / "deploy" / "backup_generation.py",
        repository_root / "gateway" / "deploy" / "migrate_artifact_permissions.py",
    )
    for path in consumers:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        duplicate_patterns = [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "[0-9a-f]{64}" in node.value
        ]
        assert duplicate_patterns == [], f"{path.name} duplicates artifact path syntax"
        assert "is_artifact_scope_name" in source
        if path.name != "artifacts.py":
            assert "is_artifact_blob_name" in source


def test_artifact_sha256_validation_has_one_runtime_owner():
    assert ARTIFACT_SHA256_FIELD_PATTERN == LOWERCASE_HEX_64_PATTERN
    assert all(is_artifact_sha256(value) for value in ("a" * 64, "0" * 64))
    assert all(not is_artifact_sha256(value) for value in (
        "A" * 64, "a" * 63, "a" * 65, "g" * 64, "a" * 64 + "\n", None,
    ))
    for value in ("A" * 64, "a" * 63, "g" * 64):
        with pytest.raises(ValueError):
            ArtifactMetadata(
                artifact_id="checkpoint",
                sha256=value,
                size_bytes=0,
                media_type="application/octet-stream",
                expires_at=None,
            )

    repository_root = Path(__file__).parents[2]
    consumers = (
        repository_root / "gateway" / "gpu_gateway" / "artifacts.py",
        repository_root / "gateway" / "deploy" / "backup_generation.py",
    )
    for path in consumers:
        source = path.read_text(encoding="utf-8")
        assert "is_artifact_sha256" in source
        assert "LOWERCASE_HEX_64_FRAGMENT" not in source
    contract = (Path(__file__).parents[1] / "gpu_gateway" / "contracts.py").read_text(encoding="utf-8")
    assert "ARTIFACT_SHA256_FIELD_PATTERN" in contract


def test_filesystem_path_derivation_has_stable_golden_values():
    assert artifact_scope_name("owner", "0" * 32) == (
        "5189d0c9eac15ce5d4c70dda7cd8408818192cb31aab916d9845a80518fc239b"
    )
    assert artifact_blob_name("checkpoint") == (
        "47320987f9a49d5b00119b960f247a956773f57543982b8bfcb6da5bb3afd9ef.blob"
    )

    repository_root = Path(__file__).parents[2]
    consumers = {
        "gateway/gpu_gateway/artifacts.py": ("artifact_scope_name", "artifact_blob_name"),
        "gateway/deploy/backup_generation.py": ("artifact_scope_name", "artifact_blob_name"),
        "gateway/gpu_gateway/owner_migration.py": ("artifact_scope_name",),
    }
    for relative, owners in consumers.items():
        source = (repository_root / relative).read_text(encoding="utf-8")
        assert all(owner in source for owner in owners)
        assert 'hashlib.sha256((owner + "\\0" + run_id).encode())' not in source
        assert 'hashlib.sha256(artifact_id.encode()).hexdigest() + ".blob"' not in source
