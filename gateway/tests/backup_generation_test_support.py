"""Shared backup-generation command fixtures for Gateway tests."""

import io
from pathlib import Path
import sys
import tarfile

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))
import backup_generation


def quiescent_sql(query: str) -> str:
    if "json_agg(json_build_object('owner', owner" in query:
        return "[]"
    if "state NOT IN" in query:
        return "0"
    if "COALESCE((SELECT active_count" in query:
        return "0"
    if "information_schema.columns" in query:
        return "0"
    if "json_typeof(result->'artifacts')" in query:
        return "0"
    if "to_regclass" in query:
        return ""
    if "SELECT count(*) FROM gateway_runs_v1" in query:
        return "0"
    raise AssertionError(f"unexpected query: {query}")


def fake_commands(monkeypatch, *, fail_prefix: str | None = None):
    def run(args: list[str], *, capture: bool = False, env: dict[str, str] | None = None) -> str:
        if args[0] == "tar" and "--create" in args:
            assert env == {"COPYFILE_DISABLE": "1"}
            assert "--exclude=.gpu-control-probes" in args
        if fail_prefix and args[0] == fail_prefix:
            raise RuntimeError(f"injected {fail_prefix} failure")
        if args[0] == "pg_dump":
            target = Path(next(arg.removeprefix("--file=") for arg in args if arg.startswith("--file=")))
            target.write_bytes(b"synthetic-pg-dump")
        elif args[0] == "tar" and "--create" in args:
            target = Path(args[args.index("--file") + 1])
            scope = "a" * 64
            with tarfile.open(target, "w") as archive:
                directory = tarfile.TarInfo("./" + scope)
                directory.type = tarfile.DIRTYPE
                archive.addfile(directory)
                blob = tarfile.TarInfo("./" + scope + "/" + "b" * 64 + ".blob")
                blob.size = 1
                archive.addfile(blob, io.BytesIO(b"x"))
        return ""

    monkeypatch.setattr(backup_generation, "_sql", quiescent_sql)
    monkeypatch.setattr(backup_generation, "_run", run)
    monkeypatch.setattr(
        backup_generation, "_assert_gateway_systemd_units_stopped",
        lambda: {unit: "inactive" for unit in backup_generation.SYSTEMD_BACKUP_UNITS})
