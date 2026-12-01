"""Gateway artifact IDs have one lexical owner across storage and contracts."""

from pathlib import Path

from gpu_gateway.artifact_identity import is_artifact_id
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
