"""PostgreSQL restore ownership boundary for security-definer functions."""

import os

import pytest
from sqlalchemy import text

from database_runtime_roles_test_support import DEPLOY
from gpu_gateway.store import Store


@pytest.mark.skipif(not os.environ.get("GATEWAY_TEST_DATABASE_URL"),
                    reason="requires the dedicated disposable PostgreSQL test database")
def test_restore_ownership_reduces_security_definer_function_to_migration_role():
    """A no-owner dump restored by a DBA must not leave the function DBA-owned."""
    url = os.environ["GATEWAY_TEST_DATABASE_URL"]
    store = Store(url)
    assert store.engine.dialect.name == "postgresql"
    with store.engine.connect() as connection:
        if not connection.execute(text("SELECT current_setting('is_superuser') = 'on'")).scalar_one():
            pytest.skip("restore ownership regression requires the disposable PostgreSQL superuser")
    store.initialize()
    with store.engine.begin() as connection:
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-bootstrap.sql").read_text().replace("%", "%%"))
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-ownership.sql").read_text().replace("%", "%%"))
        connection.exec_driver_sql("SET ROLE gpu_control_migrate")
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles.sql").read_text().replace("%", "%%"))
        connection.exec_driver_sql("RESET ROLE")

        # pg_restore --no-owner makes the restore connection the new owner.
        connection.exec_driver_sql(
            "ALTER FUNCTION public.gpu_control_release_finished_slot(text,text) OWNER TO CURRENT_USER")
        owner = connection.execute(text(
            "SELECT pg_get_userbyid(proowner) FROM pg_proc "
            "WHERE oid='public.gpu_control_release_finished_slot(text,text)'::regprocedure"
        )).scalar_one()
        assert owner != "gpu_control_migrate"

        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-ownership.sql").read_text().replace("%", "%%"))
        owner = connection.execute(text(
            "SELECT pg_get_userbyid(proowner) FROM pg_proc "
            "WHERE oid='public.gpu_control_release_finished_slot(text,text)'::regprocedure"
        )).scalar_one()
        assert owner == "gpu_control_migrate"
        connection.exec_driver_sql(
            "ALTER FUNCTION public.gpu_control_lock_provider_observation(text) OWNER TO CURRENT_USER")
        observation_owner = connection.execute(text(
            "SELECT pg_get_userbyid(proowner) FROM pg_proc "
            "WHERE oid='public.gpu_control_lock_provider_observation(text)'::regprocedure"
        )).scalar_one()
        assert observation_owner != "gpu_control_migrate"
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-ownership.sql").read_text().replace("%", "%%"))
        observation_owner = connection.execute(text(
            "SELECT pg_get_userbyid(proowner) FROM pg_proc "
            "WHERE oid='public.gpu_control_lock_provider_observation(text)'::regprocedure"
        )).scalar_one()
        assert observation_owner == "gpu_control_migrate"

        connection.exec_driver_sql("SET ROLE gpu_control_migrate")
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles.sql").read_text().replace("%", "%%"))
        assert connection.execute(text(
            "SELECT has_function_privilege('gpu_control_worker', "
            "'public.gpu_control_release_finished_slot(text,text)', 'EXECUTE')"
        )).scalar_one() is True
        assert connection.execute(text(
            "SELECT NOT EXISTS (SELECT 1 FROM aclexplode((SELECT proacl FROM pg_proc "
            "WHERE oid='public.gpu_control_release_finished_slot(text,text)'::regprocedure)) "
            "WHERE grantee=0 AND privilege_type='EXECUTE')"
        )).scalar_one() is True
        assert connection.execute(text(
            "SELECT NOT EXISTS (SELECT 1 FROM aclexplode((SELECT proacl FROM pg_proc "
            "WHERE oid='public.gpu_control_lock_provider_observation(text)'::regprocedure)) "
            "WHERE grantee=0 AND privilege_type='EXECUTE')"
        )).scalar_one() is True
    store.engine.dispose()
