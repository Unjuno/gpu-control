"""Filesystem capacity probe and machine-readable event contracts."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

from jsonschema import Draft202012Validator

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))
import check_artifact_capacity

CAPACITY_EVENT_SCHEMA = json.loads(
    (DEPLOY / "capacity-event.schema.json").read_text(encoding="utf-8"))
Draft202012Validator.check_schema(CAPACITY_EVENT_SCHEMA)
capacity_event_validator = Draft202012Validator(CAPACITY_EVENT_SCHEMA)


def test_capacity_probe_requires_dedicated_filesystem_and_reports_low_space(tmp_path, monkeypatch):
    root = tmp_path / "artifacts"
    root.mkdir()
    original_stat = check_artifact_capacity.Path.stat

    def different_devices(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        return SimpleNamespace(st_dev=2 if path == root else result.st_dev,
                               st_mode=result.st_mode)

    monkeypatch.setattr(check_artifact_capacity.Path, "stat", different_devices)
    monkeypatch.setattr(check_artifact_capacity.os, "statvfs", lambda _: SimpleNamespace(
        f_bavail=10, f_frsize=1024 * 1024,
    ))
    assert check_artifact_capacity.inspect_capacity(str(root), 5 * 1024 * 1024) == {
        "available": True, "reason": None, "free_bytes": 10 * 1024 * 1024,
        "minimum_free_bytes": 5 * 1024 * 1024,
    }
    low = check_artifact_capacity.inspect_capacity(str(root), 11 * 1024 * 1024)
    assert low["available"] is False
    assert low["reason"] == "below_minimum_free_bytes"


def test_capacity_probe_fails_closed_on_same_filesystem_and_probe_error(tmp_path, monkeypatch):
    root = tmp_path / "artifacts"
    root.mkdir()
    same_fs = check_artifact_capacity.inspect_capacity(str(root), 1024)
    assert same_fs == {"available": False, "reason": "not_dedicated_filesystem"}

    original_stat = check_artifact_capacity.Path.stat

    def different_devices(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        return SimpleNamespace(st_dev=2 if path == root else result.st_dev,
                               st_mode=result.st_mode)

    monkeypatch.setattr(check_artifact_capacity.Path, "stat", different_devices)
    monkeypatch.setattr(check_artifact_capacity.os, "statvfs", lambda _: (_ for _ in ()).throw(OSError()))
    failed = check_artifact_capacity.inspect_capacity(str(root), 1024)
    assert failed == {"available": False, "reason": "probe_failed"}


def test_capacity_monitor_cli_emits_machine_readable_failure_and_nonzero_exit(tmp_path, monkeypatch, capsys):
    root = tmp_path / "artifacts"
    root.mkdir()
    monkeypatch.setenv("GATEWAY_ARTIFACT_DIR", str(root))
    monkeypatch.setenv("GATEWAY_ARTIFACT_MIN_FREE_BYTES", "1024")

    assert check_artifact_capacity.main() == 1
    event = json.loads(capsys.readouterr().out)
    capacity_event_validator.validate(event)
    assert event == {
        "check": "gpu-control-artifact-capacity",
        "status": "alert",
        "available": False,
        "reason": "not_dedicated_filesystem",
    }


def test_capacity_monitor_cli_emits_machine_readable_success(tmp_path, monkeypatch, capsys):
    root = tmp_path / "artifacts"
    root.mkdir()
    original_stat = Path.stat

    def different_devices(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        return SimpleNamespace(st_dev=2 if path == root else result.st_dev,
                               st_mode=result.st_mode)

    monkeypatch.setattr(check_artifact_capacity.Path, "stat", different_devices)
    monkeypatch.setattr(check_artifact_capacity.os, "statvfs", lambda _: SimpleNamespace(
        f_bavail=4, f_frsize=1024,
    ))
    monkeypatch.setenv("GATEWAY_ARTIFACT_DIR", str(root))
    monkeypatch.setenv("GATEWAY_ARTIFACT_MIN_FREE_BYTES", "2048")

    assert check_artifact_capacity.main() == 0
    event = json.loads(capsys.readouterr().out)
    capacity_event_validator.validate(event)
    assert event == {
        "check": "gpu-control-artifact-capacity",
        "status": "ok",
        "available": True,
        "reason": None,
        "free_bytes": 4096,
        "minimum_free_bytes": 2048,
    }


def test_capacity_monitor_preserves_invalid_minimum_alert(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GATEWAY_ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("GATEWAY_ARTIFACT_MIN_FREE_BYTES", "not-an-integer")

    assert check_artifact_capacity.main() == 1
    event = json.loads(capsys.readouterr().out)
    capacity_event_validator.validate(event)
    assert event == {
        "check": "gpu-control-artifact-capacity",
        "status": "alert",
        "available": False,
        "reason": "invalid_minimum_free_bytes",
    }


def test_capacity_event_schema_rejects_invalid_alert_and_recovery_states():
    invalid_alert = {"check": "gpu-control-artifact-capacity", "status": "alert",
                     "available": False, "reason": None}
    invalid_recovery = {"check": "gpu-control-artifact-capacity", "status": "ok",
                        "available": False, "reason": "probe_failed"}
    for event in (invalid_alert, invalid_recovery):
        assert not capacity_event_validator.is_valid(event)
