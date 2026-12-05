import hashlib

from custom_training_output_contract import (
    MAX_METRICS_BYTES,
    artifact_id,
    valid_artifact_manifest,
    valid_artifact_manifests,
    valid_artifact_path,
    valid_metric_values,
    valid_metrics_manifest,
)


def manifest(path="artifacts/eval.csv", content=b"data"):
    return {"artifact_id": artifact_id(path), "path": path, "size_bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest()}


def test_artifact_contract_owns_path_and_identifier_rules():
    value = manifest()
    assert valid_artifact_path(value["path"])
    assert valid_artifact_manifest(value)
    assert valid_artifact_manifests([value])
    for path in ("artifacts/../secret", "artifacts//file", "artifacts/*.csv", "other/file"):
        assert not valid_artifact_path(path)


def test_artifact_contract_rejects_duplicate_ids_and_out_of_contract_sizes():
    value = manifest()
    assert not valid_artifact_manifests([value, value.copy()])
    assert not valid_artifact_manifest({**value, "size_bytes": 256 * 1024 * 1024 + 1})
    assert not valid_artifact_manifest({**value, "artifact_id": "0" * 64})


def test_metrics_contract_owns_values_and_manifest_bounds():
    value = {"filename": "metrics.json", "size_bytes": 12, "sha256": "a" * 64,
             "values": {"loss": 0.25, "step": 10, "label": "ok"}}
    assert valid_metric_values(value["values"])
    assert valid_metrics_manifest(value)
    assert not valid_metrics_manifest({**value, "size_bytes": MAX_METRICS_BYTES + 1})
    assert not valid_metric_values({"bad key": 1})
    assert not valid_metric_values({"loss": float("nan")})
