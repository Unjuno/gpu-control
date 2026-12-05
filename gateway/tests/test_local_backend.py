import json
from types import SimpleNamespace

import pytest

from gpu_gateway.local_backend import LocalContainerBackend, parse_smoke_result, _timestamp
from gpu_gateway.registry import default_registry

def test_local_backend_timestamp_codec_preserves_explicit_offsets():
    assert _timestamp("2026-11-29T13:05:06+09:00") == _timestamp("2026-11-29T04:05:06Z")
    assert _timestamp(None) is None

def test_local_backend_refuses_unproven_image_before_container_create(monkeypatch):
    backend = LocalContainerBackend(type("Settings", (), {"max_output_bytes": 65536})())
    image_digest = "sha256:" + "a" * 64
    run = {"id": "d" * 32, "owner": "owner-a", "fingerprint": "c" * 64,
           "plan": {"provider": "local_cpu", "image_digest": image_digest,
                    "repository": "Unjuno/gpu-control", "source_sha": "b" * 40}}
    monkeypatch.setattr("gpu_gateway.local_backend.plan_fingerprint_from_run", lambda _: run["fingerprint"])
    calls = []

    def fake_run(args, timeout=20):
        calls.append(args)
        if args[:2] == ["image", "inspect"]:
            value = {"Id": image_digest, "Os": "linux", "Architecture": "arm64",
                     "Config": {"Labels": {}}}
        elif args[:2] == ["info", "--format"]:
            value = {"OSType": "linux", "Architecture": "arm64"}
        else:
            raise AssertionError("unproven image must not create a container")
        return SimpleNamespace(stdout=json.dumps(value).encode())

    backend._run = fake_run
    with pytest.raises(ValueError, match="source provenance"):
        backend.start(run)
    assert [call[:2] for call in calls] == [["image", "inspect"], ["info", "--format"]]

def test_smoke_result_binds_source_and_plan_and_rejects_fake_gpu_claims():
    expected = {"run_id": "d" * 32, "source_sha": "b" * 40, "plan_fingerprint": "c" * 64}
    value = {"schema_version": 1, **expected, "check": "cpu-smoke-v1", "status": "passed",
             "gpu_used": False, "metrics": {"iterations": 10, "checksum_value": 42},
             "checks": ["checksum_valid"], "checksum": "e" * 64}
    result = parse_smoke_result(json.dumps(value).encode(), expected, exit_code=0)
    assert result["simulation"] is False
    assert result["gpu_used"] is False
    assert result["metrics"]["checksum_value"] == 42
    with pytest.raises(ValueError, match="binding"):
        parse_smoke_result(json.dumps({**value, "source_sha": "e" * 40}).encode(), expected, exit_code=0)
    with pytest.raises(ValueError, match="binding"):
        parse_smoke_result(json.dumps({**value, "run_id": "e" * 32}).encode(), expected, exit_code=0)
    with pytest.raises(ValueError, match="GPU"):
        parse_smoke_result(json.dumps({**value, "gpu_used": True}).encode(), expected, exit_code=0)
    for forged_cleanup in (
            {**value, "cleanup_state": "complete"},
            {**value, "cleanup": {"confirmed": True}},
    ):
        with pytest.raises(ValueError, match="schema"):
            parse_smoke_result(json.dumps(forged_cleanup).encode(), expected, exit_code=0)
    with pytest.raises(ValueError):
        parse_smoke_result(json.dumps({**value, "schema_version": True}).encode(), expected, exit_code=0)

def test_bounded_invalid_and_missing_output_is_failure():
    expected = {"run_id": "d" * 32, "source_sha": "b" * 40, "plan_fingerprint": "c" * 64}
    for raw in (
        b"{broken", b"", b'{"metrics":{"bad":NaN}}', b'{"metrics":{"bad":1e999}}',
        b'{"schema_version":1,"schema_version":1}', b'{"schema_version":1}',
    ):
        with pytest.raises(ValueError):
            parse_smoke_result(raw, expected, exit_code=0)
    with pytest.raises(ValueError, match="output limit"):
        parse_smoke_result(b"x" * 65537, expected, exit_code=0)

def test_local_backend_is_registered_but_policy_remains_disabled_by_default():
    registry = default_registry()
    assert "local_cpu" in registry
    assert registry["local_cpu"].execution == "local_worker_container"

def test_reconcile_rejects_run_id_collision_with_wrong_identity_labels():
    backend = LocalContainerBackend(type("Settings", (), {"max_output_bytes": 65536})())
    run = {"id": "d" * 32, "owner": "owner-a", "fingerprint": "c" * 64,
           "plan": {"provider": "local_cpu", "image_digest": "sha256:" + "a" * 64,
                    "source_sha": "b" * 40}}
    labels = {
        "io.unjuno.gpu-control.run-id": run["id"],
        "io.unjuno.gpu-control.owner-sha256": "0" * 64,
        "io.unjuno.gpu-control.plan-sha256": run["fingerprint"],
        "io.unjuno.gpu-control.image-digest": run["plan"]["image_digest"],
        "io.unjuno.gpu-control.source-sha": run["plan"]["source_sha"],
    }
    calls = []

    def fake_run(args, timeout=20):
        calls.append(args)
        if args[0] == "ps":
            return SimpleNamespace(stdout=b"a" * 64)
        if args[0] == "inspect":
            return SimpleNamespace(stdout=json.dumps([{"Config": {"Labels": labels}}]).encode())
        raise AssertionError("reconcile must never mutate or remove an unverified resource")

    backend._run = fake_run
    with pytest.raises(ValueError, match="identity"):
        backend.reconcile(run)
    assert [call[0] for call in calls] == ["ps", "inspect"]
