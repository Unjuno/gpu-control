"""Backup service-stop attestation and systemd quiescence contracts."""

import json
import subprocess
from pathlib import Path

import pytest

from backup_generation_test_support import backup_generation, fake_commands


def test_create_generation_requires_stopped_services_attestation(tmp_path):
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)

    with pytest.raises(ValueError, match="must confirm all Gateway services are stopped"):
        backup_generation.create_generation(str(output))

    assert list(output.iterdir()) == []


def test_backup_cli_requires_and_records_stopped_services_attestation(
        tmp_path, monkeypatch, capsys):
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    called = []

    def create_generation(output_dir, artifact_dir, *, services_stopped_confirmed):
        called.append((output_dir, artifact_dir, services_stopped_confirmed))
        return output / "gpu-control-test-generation"

    monkeypatch.setattr(backup_generation, "create_generation", create_generation)
    with pytest.raises(SystemExit) as missing_confirmation:
        backup_generation.main(["--output-dir", str(output)])
    assert missing_confirmation.value.code == 2
    assert called == []

    result = backup_generation.main([
        "--output-dir", str(output), "--confirm-services-stopped"])
    assert result == 0
    assert called == [(str(output), None, True)]
    assert capsys.readouterr().out.strip().endswith("gpu-control-test-generation")


def test_verify_generation_rejects_explicit_false_service_attestation(tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    generation = backup_generation.create_generation(
        str(output), services_stopped_confirmed=True)
    manifest_path = generation / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["services_stopped_confirmed"] = False
    manifest_path.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="does not record stopped-service confirmation"):
        backup_generation.verify_generation(str(generation))


def test_backup_gate_checks_and_records_every_systemd_unit(monkeypatch):
    monkeypatch.setattr(backup_generation.shutil, "which", lambda _name: "/usr/bin/systemctl")
    calls = []

    def systemctl(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "loaded\ninactive\n", "")

    monkeypatch.setattr(backup_generation.subprocess, "run", systemctl)
    observations = backup_generation._assert_gateway_systemd_units_stopped()

    assert observations == {unit: "inactive" for unit in backup_generation.SYSTEMD_BACKUP_UNITS}
    assert len(calls) == len(backup_generation.SYSTEMD_BACKUP_UNITS) == 7
    assert all(call[-1] in backup_generation.SYSTEMD_BACKUP_UNITS for call in calls)


def test_backup_gate_fails_closed_when_any_unit_is_active(monkeypatch):
    monkeypatch.setattr(backup_generation.shutil, "which", lambda _name: "/usr/bin/systemctl")

    def systemctl(args, **kwargs):
        state = "active" if args[-1] == "gpu-control-worker.service" else "inactive"
        return subprocess.CompletedProcess(args, 0, f"loaded\n{state}\n", "")

    monkeypatch.setattr(backup_generation.subprocess, "run", systemctl)
    with pytest.raises(ValueError, match="must be loaded and inactive"):
        backup_generation._assert_gateway_systemd_units_stopped()


def test_backup_gate_fails_closed_when_systemctl_is_unavailable(monkeypatch):
    monkeypatch.setattr(backup_generation.shutil, "which", lambda _name: None)
    with pytest.raises(ValueError, match="systemctl is required"):
        backup_generation._assert_gateway_systemd_units_stopped()


def test_verify_generation_accepts_legacy_manifest_without_service_attestation(
        tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    generation = backup_generation.create_generation(
        str(output), services_stopped_confirmed=True)
    manifest_path = generation / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.pop("services_stopped_confirmed")
    manifest.pop("systemd_units")
    manifest_path.write_text(json.dumps(manifest))

    assert backup_generation.verify_generation(str(generation))["generation_id"] == \
        generation.name.removeprefix("gpu-control-")
