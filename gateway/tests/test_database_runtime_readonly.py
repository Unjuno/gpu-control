"""PostgreSQL runtime role readonly contracts."""

import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import insert, inspect, select, text, update

from gpu_gateway.config import Settings
from gpu_gateway.run_schema import control, runs
from gpu_gateway.store import Store
from gpu_gateway.worker import Worker
from database_runtime_roles_test_support import (
    DEPLOY, ROLE_NAMES, _store_transactions_as_role,
)


@pytest.mark.skipif(not os.environ.get("GATEWAY_TEST_DATABASE_URL"),
                    reason="requires the dedicated disposable PostgreSQL test database")
def test_check_db_is_read_only_and_reports_current_pr58_schema():
    url = os.environ["GATEWAY_TEST_DATABASE_URL"]
    store = Store(url)
    with store.engine.connect() as connection:
        connection.execute(text("SET ROLE gpu_control_migrate"))
        migration_inspector = inspect(connection)
        assert "gateway_schema_version" in migration_inspector.get_table_names()
        before = connection.execute(text(
            "SELECT version FROM public.gateway_schema_version WHERE id=1")).scalar_one()
        tables_before = set(migration_inspector.get_table_names())
        connection.rollback()
    env = dict(os.environ, GATEWAY_DATABASE_URL=url)
    result = subprocess.run([sys.executable, "-m", "gpu_gateway.worker", "--check-db"],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            capture_output=True, text=True, check=False, timeout=20)
    assert result.returncode == 0, result.stderr
    report = __import__("json").loads(result.stdout)
    assert report["current_version"] == report["target_version"] == 17
    assert report["planned_versions"] == []
    with store.engine.connect() as connection:
        connection.execute(text("SET ROLE gpu_control_migrate"))
        after = connection.execute(text(
            "SELECT version FROM public.gateway_schema_version WHERE id=1")).scalar_one()
        tables_after = set(inspect(connection).get_table_names())
        connection.rollback()
    assert (before, tables_before) == (after, tables_after)
    store.engine.dispose()
