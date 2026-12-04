import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from gpu_gateway.local_backend import (LocalContainerBackend, container_create_args,
                                      parse_smoke_result,
                                      validate_image_architecture,
                                      _timestamp)
from gpu_gateway.registry import default_registry
from gpu_control.container_runtime import container_hardening_args


def test_local_backend_timestamp_codec_preserves_explicit_offsets():
    assert _timestamp("2026-11-29T13:05:06+09:00") == _timestamp("2026-11-29T04:05:06Z")
    assert _timestamp(None) is None


def test_local_container_constraints():
    plan = {"provider": "local_cpu", "image_digest": "sha256:" + "a" * 64,
            "source_sha": "b" * 40, "repository": "owner/repo", "workload": "cpu-smoke-v1",
            "runtime_seconds": 30, "max_cost_usd": "0",
            "device_requirement": {"requires_gpu": False}, "parameters": {"seed": 1}}
    args = container_create_args(plan, run_id="d" * 32, owner="owner-a", fingerprint="c" * 64)
    assert args[3:3 + len(container_hardening_args())] == container_hardening_args()
    assert "--network" in args and args[args.index("--network") + 1] == "none"
    assert "--read-only" in args and "--cap-drop" in args and args[args.index("--cap-drop") + 1] == "ALL"
    assert "--security-opt" in args and args[args.index("--security-opt") + 1] == "no-new-privileges"
    assert "--pids-limit" in args and args[args.index("--pids-limit") + 1] == "32"
    assert "--memory" in args and args[args.index("--memory") + 1] == "256m"
    assert "--cpus" in args and args[args.index("--cpus") + 1] == "1"
    assert "--log-driver" in args and args[args.index("--log-driver") + 1] == "local"
    assert "max-file=2" in args
    assert not any("docker.sock" in value for value in args)
    projected = [
        args[index + 1]
        for index, option in enumerate(args[:-1])
        if option == "--env"
    ]
    projected = dict(item.split("=", 1) for item in projected)
    assert set(projected) == {
        "GPU_CONTROL_RUN_ID",
        "GPU_CONTROL_SOURCE_SHA",
        "GPU_CONTROL_PLAN_FINGERPRINT",
        "GPU_CONTROL_RUNTIME_SECONDS",
        "GPU_CONTROL_PARAMETERS_JSON",
    }


def test_cpu_supervisor_passes_only_the_registered_run_environment(monkeypatch):
    supervisor_path = (
        Path(__file__).parents[1] / "workloads" / "cpu-smoke" / "supervise.py"
    )
    spec = importlib.util.spec_from_file_location("cpu_smoke_supervisor", supervisor_path)
    assert spec is not None and spec.loader is not None
    supervisor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(supervisor)

    expected_keys = {
        "GPU_CONTROL_RUN_ID",
        "GPU_CONTROL_SOURCE_SHA",
        "GPU_CONTROL_PLAN_FINGERPRINT",
        "GPU_CONTROL_PARAMETERS_JSON",
        "GPU_CONTROL_RUNTIME_SECONDS",
    }
    for key in expected_keys:
        monkeypatch.setenv(key, "30" if key == "GPU_CONTROL_RUNTIME_SECONDS" else "test")
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-reach-smoke")
    monkeypatch.setenv("DATABASE_URL", "must-not-reach-smoke")
    captured = {}

    class FakeChild:
        def wait(self, timeout):
            captured["timeout"] = timeout
            return 0

    def fake_popen(argv, **kwargs):
        captured.update(argv=argv, kwargs=kwargs)
        return FakeChild()

    monkeypatch.setattr(supervisor.subprocess, "Popen", fake_popen)
    assert supervisor.main() == 0
    assert captured["timeout"] == 30
    assert set(captured["kwargs"]["env"]) == expected_keys
    assert "GITHUB_TOKEN" not in captured["kwargs"]["env"]
    assert "DATABASE_URL" not in captured["kwargs"]["env"]


def test_docker_control_process_uses_only_declared_host_environment(monkeypatch):
    docker_variables = {
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "DOCKER_CONFIG",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
    }
    for key in docker_variables:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PATH", "/controlled/bin")
    monkeypatch.setenv("HOME", "/tmp/gpu-control-home")
    monkeypatch.setenv("LANG", "ja_JP.UTF-8")
    monkeypatch.setenv("GITHUB_TOKEN", "must-not-reach-docker")
    monkeypatch.setenv("DATABASE_URL", "must-not-reach-docker")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "must-not-reach-docker")
    for index, key in enumerate(sorted(docker_variables)):
        monkeypatch.setenv(key, f"docker-setting-{index}")

    environment = LocalContainerBackend._docker_env()

    assert set(environment) == {"PATH", "HOME", "LANG"} | docker_variables
    assert environment["PATH"] == "/controlled/bin"
    assert environment["HOME"] == "/tmp/gpu-control-home"
    assert environment["LANG"] == "C"
    assert "GITHUB_TOKEN" not in environment
    assert "DATABASE_URL" not in environment
    assert "AWS_SECRET_ACCESS_KEY" not in environment


def test_missing_or_mutable_image_blocks_container_creation():
    plan = {"provider": "local_cpu", "image_digest": "cpu-smoke:latest",
            "device_requirement": {"requires_gpu": False}}
    with pytest.raises(ValueError, match="immutable image"):
        container_create_args(plan, run_id="d" * 32, owner="owner-a", fingerprint="c" * 64)


def test_missing_image_or_architecture_blocks():
    with pytest.raises(ValueError, match="image is missing"):
        validate_image_architecture(None, {"OSType": "linux", "Architecture": "arm64"})
    with pytest.raises(ValueError, match="architecture mismatch"):
        validate_image_architecture({"Id": "sha256:" + "a" * 64, "Os": "linux", "Architecture": "amd64"},
                                    {"OSType": "linux", "Architecture": "arm64"},
                                    expected_digest="sha256:" + "a" * 64)


def test_image_source_provenance_must_match_the_registered_plan():
    image = {"Id": "sha256:" + "a" * 64, "Os": "linux", "Architecture": "arm64",
             "Config": {"Labels": {
                 "org.opencontainers.image.source": "Unjuno/gpu-control",
                 "org.opencontainers.image.revision": "b" * 40,
             }}}
    host = {"OSType": "linux", "Architecture": "arm64"}
    validate_image_architecture(image, host, expected_digest=image["Id"],
                                expected_source_repository="Unjuno/gpu-control",
                                expected_source_sha="b" * 40)
    with pytest.raises(ValueError, match="source provenance"):
        validate_image_architecture(image, host, expected_digest=image["Id"],
                                    expected_source_repository="Unjuno/gpu-control",
                                    expected_source_sha="c" * 40)
    with pytest.raises(ValueError, match="source provenance"):
        validate_image_architecture({**image, "Config": {"Labels": {}}}, host,
                                    expected_digest=image["Id"],
                                    expected_source_repository="Unjuno/gpu-control",
                                    expected_source_sha="b" * 40)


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


def test_shared_container_hardening_options():
    args = container_hardening_args()
    assert args == ["--network", "none", "--read-only", "--cap-drop", "ALL",
                    "--security-opt", "no-new-privileges", "--user", "10001:10001",
                    "--pids-limit", "32", "--memory", "256m", "--cpus", "1"]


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
