import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest

from backup_generation_test_support import (
    DEPLOY, backup_generation, fake_commands, quiescent_sql,
)


def test_backup_generation_cli_runs_with_gateway_runtime_and_runbook_uses_it():
    result = subprocess.run(
        [sys.executable, str(DEPLOY / "backup_generation.py"), "--help"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--verify-generation" in result.stdout

    runbook = (DEPLOY.parents[1] / "docs/archive/OPERATIONS-legacy-postgresql.md").read_text(
        encoding="utf-8"
    )
    command = "/opt/gpu-control/venv/bin/python /opt/gpu-control/gateway/deploy/backup_generation.py"
    assert runbook.count(command) == 3
    assert "\npython /opt/gpu-control/gateway/deploy/backup_generation.py" not in runbook


def test_backup_generation_publishes_db_artifacts_and_manifest_atomically(tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir(mode=0o700)
    (artifacts / "blob").write_bytes(b"artifact-bytes")

    result = backup_generation.create_generation(
        str(output), str(artifacts), services_stopped_confirmed=True)

    assert result.parent == output
    assert result.is_dir()
    assert {path.name for path in result.iterdir()} == {
        "database.dump", "artifacts.tar", "manifest.json",
    }
    manifest = json.loads((result / "manifest.json").read_text())
    assert manifest["consistency"] == "quiesced"
    assert manifest["services_stopped_confirmed"] is True
    assert manifest["schema_version"] == "unversioned"
    assert manifest["database"]["sha256"] == hashlib.sha256(
        b"synthetic-pg-dump").hexdigest()
    assert manifest["artifacts"]["sha256"] == backup_generation._sha256(result / "artifacts.tar")
    assert not list(output.glob(".gpu-control-incomplete-*"))
    assert backup_generation.verify_generation(str(result))["generation_id"] == result.name.removeprefix("gpu-control-")


def test_real_tar_excludes_transient_artifact_probe_directory(tmp_path):
    tar = shutil.which("tar")
    if tar is None:
        pytest.skip("tar executable is unavailable")
    root = tmp_path / "artifacts"
    scope = root / ("a" * 64)
    probe = root / ".gpu-control-probes"
    scope.mkdir(parents=True)
    probe.mkdir()
    (scope / ("b" * 64 + ".blob")).write_bytes(b"persisted")
    (probe / ".gpu-control-write-probe-test").write_bytes(b"transient")
    archive = tmp_path / "artifacts.tar"

    subprocess.run([tar, "--create", "--file", str(archive),
                    "--exclude=.gpu-control-probes", "--directory", str(root), "."],
                   check=True, capture_output=True, text=True,
                   env={**os.environ, "COPYFILE_DISABLE": "1"})

    with tarfile.open(archive) as result:
        names = result.getnames()
    assert any(name.endswith("b" * 64 + ".blob") for name in names)
    assert not any(".gpu-control-probes" in name for name in names)


def test_artifact_archive_failure_does_not_publish_partial_generation(tmp_path, monkeypatch):
    fake_commands(monkeypatch, fail_prefix="tar")
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    artifacts = tmp_path / "artifacts"
    artifacts.mkdir()
    (artifacts / "blob").write_bytes(b"artifact")

    with pytest.raises(RuntimeError, match="injected tar failure"):
        backup_generation.create_generation(
            str(output), str(artifacts), services_stopped_confirmed=True)

    assert list(output.iterdir()) == []


@pytest.mark.parametrize("failed_command", ["pg_dump", "pg_restore"])
def test_database_backup_failure_does_not_publish_partial_generation(
        tmp_path, monkeypatch, failed_command):
    fake_commands(monkeypatch, fail_prefix=failed_command)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)

    with pytest.raises(RuntimeError, match=f"injected {failed_command} failure"):
        backup_generation.create_generation(
            str(output), services_stopped_confirmed=True)

    assert list(output.iterdir()) == []


def test_database_artifact_manifests_require_artifact_volume(tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    original_sql = backup_generation._sql

    def sql_with_artifacts(query: str) -> str:
        if "json_agg(json_build_object('owner', owner" in query:
            return "[]"
        if "json_typeof(result->'artifacts')" in query:
            return "1"
        return original_sql(query)

    monkeypatch.setattr(backup_generation, "_sql", sql_with_artifacts)
    with pytest.raises(ValueError, match="artifact manifests but --artifact-dir was omitted"):
        backup_generation.create_generation(str(output), services_stopped_confirmed=True)
    assert list(output.iterdir()) == []


def test_nonquiescent_database_is_refused_before_backup_commands(tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)

    def nonquiescent(query: str) -> str:
        if "state NOT IN" in query:
            return "1"
        return quiescent_sql(query)

    monkeypatch.setattr(backup_generation, "_sql", nonquiescent)
    with pytest.raises(ValueError, match="database is not quiescent"):
        backup_generation.create_generation(str(output), services_stopped_confirmed=True)
    assert list(output.iterdir()) == []


def test_cleanup_unknown_v6_run_blocks_backup(tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)

    def unsettled_cleanup(query: str) -> str:
        if "information_schema.columns" in query:
            return "2"
        if "cleanup_state NOT IN" in query:
            return "1"
        return quiescent_sql(query)

    monkeypatch.setattr(backup_generation, "_sql", unsettled_cleanup)
    with pytest.raises(ValueError, match="without cleanup proof"):
        backup_generation.create_generation(str(output), services_stopped_confirmed=True)
    assert list(output.iterdir()) == []


def test_verify_generation_rejects_checksum_mismatch(tmp_path, monkeypatch):
    fake_commands(monkeypatch)
    output = tmp_path / "backups"
    output.mkdir(mode=0o700)
    generation = backup_generation.create_generation(
        str(output), services_stopped_confirmed=True)
    (generation / "database.dump").write_bytes(b"corrupted")

    with pytest.raises(ValueError, match="database archive size or checksum"):
        backup_generation.verify_generation(str(generation))
