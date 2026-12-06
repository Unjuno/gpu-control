"""Static safety checks for the Linux systemd deployment templates."""
from configparser import ConfigParser
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"


def load_unit(name: str, *, strict: bool = True) -> ConfigParser:
    unit = ConfigParser(interpolation=None, strict=strict)
    unit.optionxform = str
    with (DEPLOY / name).open(encoding="utf-8") as source:
        unit.read_file(source)
    return unit


def test_gateway_api_is_loopback_only_and_has_no_docker_authority():
    unit = load_unit("gpu-control-api.service", strict=False)
    service = unit["Service"]
    assert service["User"] == "gpu-control-api"
    assert service["Group"] == "gpu-control-artifacts"
    assert service["SupplementaryGroups"] == "gpu-control-artifact-probes gpu-control-config"
    env_files = [line.partition("=")[2] for line in
                 (DEPLOY / "gpu-control-api.service").read_text(encoding="utf-8").splitlines()
                 if line.startswith("EnvironmentFile=")]
    assert env_files == ["/etc/gpu-control/gateway.env", "/etc/gpu-control/capacity.env",
                         "/etc/gpu-control/api-db.env",
                         "/etc/gpu-control/api.env"]
    assert "--host 127.0.0.1 --port 8000" in service["ExecStart"]
    assert "--no-proxy-headers" in service["ExecStart"]
    assert "--no-access-log" in service["ExecStart"]
    assert "docker" not in service["SupplementaryGroups"]
    assert service["ReadWritePaths"] == "-/var/lib/gpu-control/artifacts/.gpu-control-probes"
    assert service["StateDirectory"] == "gpu-control-api"


def test_database_migration_unit_is_restricted_and_never_enabled_automatically():
    unit = load_unit("gpu-control-db-migrate.service", strict=False)
    service = unit["Service"]
    assert service["Type"] == "oneshot"
    assert service["User"] == service["Group"] == "gpu-control-migrate"
    assert service["SupplementaryGroups"] == "gpu-control-config"
    env_files = [line.partition("=")[2] for line in
                 (DEPLOY / "gpu-control-db-migrate.service").read_text(encoding="utf-8").splitlines()
                 if line.startswith("EnvironmentFile=")]
    assert env_files == ["/etc/gpu-control/gateway.env", "/etc/gpu-control/capacity.env",
                         "/etc/gpu-control/migrate-db.env"]
    assert service["ExecStartPre"].endswith("-m gpu_gateway.worker --check-db")
    assert service["ExecStart"].endswith("-m gpu_gateway.worker --init-db")
    assert service["SupplementaryGroups"] == "gpu-control-config"
    assert service["ProtectSystem"] == "strict"
    assert service["NoNewPrivileges"] == "true"
    assert "Install" not in unit


def test_database_preflight_unit_is_manual_read_only_and_uses_migration_identity():
    unit = load_unit("gpu-control-db-check.service", strict=False)
    service = unit["Service"]
    assert service["Type"] == "oneshot"
    assert service["User"] == service["Group"] == "gpu-control-migrate"
    assert service["SupplementaryGroups"] == "gpu-control-config"
    env_files = [line.partition("=")[2] for line in
                 (DEPLOY / "gpu-control-db-check.service").read_text(encoding="utf-8").splitlines()
                 if line.startswith("EnvironmentFile=")]
    assert env_files == ["/etc/gpu-control/gateway.env", "/etc/gpu-control/capacity.env",
                         "/etc/gpu-control/migrate-db.env"]
    assert service["ExecStart"].endswith("-m gpu_gateway.worker --check-db")
    assert service["ProtectSystem"] == "strict"
    assert service["NoNewPrivileges"] == "true"
    assert "Install" not in unit


def test_only_worker_and_recovery_supervisor_join_docker_group():
    worker = load_unit("gpu-control-worker.service", strict=False)["Service"]
    supervisor = load_unit("gpu-control-supervisor.service", strict=False)["Service"]
    assert worker["User"] == supervisor["User"] == "gpu-control-worker"
    assert worker["Group"] == supervisor["Group"] == "gpu-control-artifacts"
    assert worker["SupplementaryGroups"] == supervisor["SupplementaryGroups"] == "docker gpu-control-config"
    worker_env_files = [line.partition("=")[2].removeprefix("-") for line in
                        (DEPLOY / "gpu-control-worker.service").read_text(encoding="utf-8").splitlines()
                        if line.startswith("EnvironmentFile=")]
    supervisor_env_files = [line.partition("=")[2].removeprefix("-") for line in
                            (DEPLOY / "gpu-control-supervisor.service").read_text(encoding="utf-8").splitlines()
                            if line.startswith("EnvironmentFile=")]
    assert worker_env_files == ["/etc/gpu-control/gateway.env", "/etc/gpu-control/capacity.env",
                                "/etc/gpu-control/worker-db.env",
                                "/etc/gpu-control/worker-secrets.env",
                                "/etc/gpu-control/worker-provider.env",
                                "/etc/gpu-control/provider-evidence.env",
                                "/etc/gpu-control/worker-crypto.env"]
    assert supervisor_env_files == ["/etc/gpu-control/gateway.env", "/etc/gpu-control/capacity.env",
                                    "/etc/gpu-control/worker-db.env",
                                    "/etc/gpu-control/worker-secrets.env",
                                    "/etc/gpu-control/worker-provider.env"]
    assert worker["StateDirectory"] == supervisor["StateDirectory"] == "gpu-control"
    assert worker["StateDirectoryMode"] == supervisor["StateDirectoryMode"] == "2750"
    assert worker["ReadWritePaths"] == supervisor["ReadWritePaths"] == "-/var/lib/gpu-control/artifacts"
    assert "RequiresMountsFor" not in load_unit("gpu-control-worker.service", strict=False)["Unit"]
    assert "RequiresMountsFor" not in load_unit("gpu-control-supervisor.service", strict=False)["Unit"]
    assert "--supervise" not in worker["ExecStart"]
    assert "--supervise" in supervisor["ExecStart"]


def test_service_unix_users_isolate_worker_secrets_from_api_and_oneshots():
    api = load_unit("gpu-control-api.service", strict=False)["Service"]
    worker = load_unit("gpu-control-worker.service", strict=False)["Service"]
    supervisor = load_unit("gpu-control-supervisor.service", strict=False)["Service"]
    migration = load_unit("gpu-control-db-migrate.service", strict=False)["Service"]
    capacity = load_unit("gpu-control-artifact-capacity.service")["Service"]
    bridge = load_unit("gpu-control-capacity-bridge.service")["Service"]
    assert api["User"] not in {worker["User"], migration["User"], capacity["User"]}
    assert supervisor["User"] == worker["User"]  # Both intentionally receive worker-only credentials.
    assert len({api["User"], worker["User"], migration["User"], capacity["User"],
                bridge["User"]}) == 5
    assert capacity["User"] == "gpu-control-capacity"
    assert capacity["Group"] == "gpu-control-artifacts"
    assert "SupplementaryGroups" not in capacity
    assert bridge["User"] == bridge["Group"] == "gpu-control-capacity-bridge"
    assert bridge["SupplementaryGroups"] == "systemd-journal"
    assert "EnvironmentFile" not in bridge
    assert "ReadWritePaths" not in bridge
    assert "gpu-control-artifact-probes" not in worker["SupplementaryGroups"]
    assert "gpu-control-artifact-probes" not in supervisor["SupplementaryGroups"]


def test_systemd_units_apply_kernel_proc_device_and_socket_restrictions():
    network_units = (
        "gpu-control-api.service", "gpu-control-worker.service",
        "gpu-control-supervisor.service", "gpu-control-db-migrate.service",
    )
    for name in (*network_units, "gpu-control-artifact-capacity.service"):
        service = load_unit(name, strict=False)["Service"]
        assert service["PrivateDevices"] == "true"
        assert service["ProtectProc"] == "invisible"
        assert service["ProcSubset"] == "pid"
        assert service["CapabilityBoundingSet"] == ""
        assert service["RestrictRealtime"] == "true"
        assert service["SystemCallArchitectures"] == "native"
        assert service["ProtectClock"] == "true"
        assert service["ProtectHostname"] == "true"
        assert service["ProtectKernelLogs"] == "true"
    for name in network_units:
        service = load_unit(name, strict=False)["Service"]
        assert service["RestrictAddressFamilies"] == "AF_UNIX AF_INET AF_INET6"
        assert "PrivateNetwork" not in service
    capacity = load_unit("gpu-control-artifact-capacity.service")["Service"]
    assert capacity["PrivateNetwork"] == "true"
    assert capacity["RestrictAddressFamilies"] == "AF_UNIX"
    bridge = load_unit("gpu-control-capacity-bridge.service")["Service"]
    assert bridge["PrivateNetwork"] == "true"
    assert bridge["RestrictAddressFamilies"] == "AF_UNIX"
    assert bridge["SupplementaryGroups"] == "systemd-journal"
    assert bridge["StateDirectory"] == "gpu-control-capacity-bridge"
    assert bridge["StateDirectoryMode"] == "0700"


def test_gateway_ci_runs_systemd_verification_for_all_service_templates():
    workflow = (DEPLOY.parents[1] / ".github/workflows/gateway-ci.yml").read_text(encoding="utf-8")
    helper_path = DEPLOY / "verify_systemd_units_ci.sh"
    assert "bash deploy/verify_systemd_units_ci.sh" in workflow
    helper = helper_path.read_text(encoding="utf-8")
    assert "GITHUB_ACTIONS" not in helper and "RUNNER_OS" not in helper
    assert "mktemp -d" in helper and 'systemd-analyze verify "$copy:$unit"' in helper
    assert "sudo " not in helper and "groupadd" not in helper and "useradd" not in helper
    assert "/etc/" not in helper and "/opt/" not in helper
    for unit in (
        "gpu-control-api.service", "gpu-control-worker.service",
        "gpu-control-supervisor.service", "gpu-control-db-check.service",
        "gpu-control-db-migrate.service",
        "gpu-control-artifact-capacity.service", "gpu-control-artifact-capacity.timer",
        "gpu-control-capacity-bridge.service",
    ):
        assert unit in helper
    assert "systemd-analyze --root" not in helper
    assert "systemctl start" not in helper


def test_service_unit_secret_environment_isolation():
    for name in ("gpu-control-worker.service", "gpu-control-supervisor.service"):
        unit_text = (DEPLOY / name).read_text(encoding="utf-8")
        assert "/etc/gpu-control/api.env" not in unit_text
        assert "Environment=GRADIO_ANALYTICS_ENABLED=False" in unit_text
        assert "Environment=HF_HUB_DISABLE_TELEMETRY=1" in unit_text

    for name in ("gpu-control-api.service", "gpu-control-artifact-capacity.service",
                 "gpu-control-db-check.service", "gpu-control-db-migrate.service",
                 "gpu-control-capacity-bridge.service"):
        unit_text = (DEPLOY / name).read_text(encoding="utf-8")
        assert "worker-secrets.env" not in unit_text
        assert "worker-provider.env" not in unit_text

    for name in ("gpu-control-api.service", "gpu-control-supervisor.service",
                 "gpu-control-db-migrate.service", "gpu-control-db-check.service"):
        unit_text = (DEPLOY / name).read_text(encoding="utf-8")
        assert "worker-crypto.env" not in unit_text
    assert "/etc/gpu-control/provider-evidence.env" not in (
        DEPLOY / "gpu-control-supervisor.service").read_text(encoding="utf-8")


def test_capacity_monitor_timer_is_installed_and_polling_unit_shares_deployment_env():
    timer = load_unit("gpu-control-artifact-capacity.timer")
    assert timer["Timer"]["Unit"] == "gpu-control-artifact-capacity.service"
    assert timer["Timer"]["OnUnitActiveSec"] == "5min"
    service = load_unit("gpu-control-artifact-capacity.service")["Service"]
    capacity_unit = load_unit("gpu-control-artifact-capacity.service")["Unit"]
    assert service["SyslogIdentifier"] == "gpu-control-capacity"
    assert service["StandardOutput"] == service["StandardError"] == "journal"
    assert service["EnvironmentFile"] == "/etc/gpu-control/capacity.env"
    assert capacity_unit["RequiresMountsFor"] == "/var/lib/gpu-control/artifacts"
    assert "check_artifact_capacity.py" in service["ExecStart"]
    assert "SupplementaryGroups" not in service


def test_gateway_services_and_capacity_monitor_load_one_artifact_capacity_file():
    for name in (
        "gpu-control-api.service",
        "gpu-control-worker.service",
        "gpu-control-supervisor.service",
        "gpu-control-db-check.service",
        "gpu-control-db-migrate.service",
        "gpu-control-artifact-capacity.service",
    ):
        unit = (DEPLOY / name).read_text(encoding="utf-8").splitlines()
        assert unit.count("EnvironmentFile=/etc/gpu-control/capacity.env") == 1, name
