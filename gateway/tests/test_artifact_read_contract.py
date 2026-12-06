"""Owner-scoped Gateway contract for reading persisted run artifacts."""
import base64
import hashlib
from dataclasses import replace

import pytest
from sqlalchemy import update

from gpu_gateway.backends import ArtifactPayload, Observation
from gpu_gateway.experiment_api import invoke
from gpu_gateway.service import GatewayError, Prepare, Principal
from gpu_gateway.store import runs
from gpu_gateway.worker import Worker


def test_artifact_tool_is_owner_scoped_and_returns_bounded_chunks(system, tmp_path):
    prepared = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="artifact-result-0001"))
    artifact_id = "result.json"
    data = b'{"answer":42}'
    system.service.settings = replace(system.settings, artifact_dir=str(tmp_path / "artifacts"))
    worker = Worker(system.store, system.service.settings, {}, system.clock)
    result = worker.artifact_lifecycle.persist_result_artifacts(
        {"owner": system.owner.owner, "id": prepared["id"]},
        Observation("succeeded", {"artifacts": [], "simulation": False},
                    (ArtifactPayload(artifact_id, data, "application/json"),)))
    metadata = result["artifacts"][0]
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared["id"]).values(
            state="succeeded", cleanup_state="complete", result=result))

    response = invoke(system.service, system.owner, "experiment_artifact", {
        "run_id": prepared["id"], "artifact_id": artifact_id, "offset": 0, "length": 64})
    payload = response["machine_state"]
    assert payload["complete"] is True
    assert payload["sha256"] == metadata["sha256"]
    assert base64.b64decode(payload["data_base64"]) == data

    other = Principal("other", system.owner.scopes)
    with pytest.raises(GatewayError) as error:
        invoke(system.service, other, "experiment_artifact", {
            "run_id": prepared["id"], "artifact_id": artifact_id})
    assert error.value.code == "not_found"


def test_artifact_tool_rejects_unlisted_artifact_and_expiry(system, tmp_path):
    system.service.settings = replace(system.settings, artifact_dir=str(tmp_path / "artifacts"))
    prepared = system.service.prepare(system.owner, Prepare(
        workload="demo", idempotency_key="artifact-expired-0001"))
    expired = {"artifact_id": "old.bin", "sha256": hashlib.sha256(b"x").hexdigest(),
               "size_bytes": 1, "media_type": "application/octet-stream",
               "expires_at": int(system.clock()) - 1}
    with system.store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared["id"]).values(
            state="succeeded", cleanup_state="complete", result={"artifacts": [expired]}))

    with pytest.raises(GatewayError) as error:
        invoke(system.service, system.owner, "experiment_artifact", {
            "run_id": prepared["id"], "artifact_id": "old.bin"})
    assert error.value.code == "artifact_expired"

    with pytest.raises(GatewayError) as error:
        invoke(system.service, system.owner, "experiment_artifact", {
            "run_id": prepared["id"], "artifact_id": "not-listed"})
    assert error.value.code == "not_found"
