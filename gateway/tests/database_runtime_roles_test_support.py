"""Shared PostgreSQL runtime-role fixture and role-scoped transaction adapter."""

from contextlib import contextmanager
import os
from pathlib import Path

import pytest
from sqlalchemy import text

from gpu_gateway.store import Store

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
ROLE_NAMES = ("gpu_control_api", "gpu_control_worker", "gpu_control_migrate",
              "gpu_control_unpriv")


@pytest.fixture(scope="module")
def runtime_role_store():
    """Initialize the disposable PostgreSQL database and runtime ACLs once."""
    url = os.environ.get("GATEWAY_TEST_DATABASE_URL")
    if not url:
        pytest.skip("requires the dedicated disposable PostgreSQL test database")

    store = Store(url)
    assert store.engine.dialect.name == "postgresql"
    with store.engine.connect() as connection:
        if not connection.execute(text("SELECT current_setting('is_superuser') = 'on'")).scalar_one():
            store.engine.dispose()
            pytest.skip("runtime role regression requires the disposable PostgreSQL superuser")

    store.initialize()
    with store.engine.begin() as connection:
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-bootstrap.sql").read_text().replace("%", "%%"))
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles-ownership.sql").read_text().replace("%", "%%"))
        connection.execute(text("SET ROLE gpu_control_migrate"))
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles.sql").read_text().replace("%", "%%"))

    try:
        yield store
    finally:
        store.engine.dispose()


@pytest.fixture(scope="module")
def runtime_role_store_with_preexisting_grants(runtime_role_store):
    """Add the deliberately unprivileged comparison role for ACL tests."""
    with runtime_role_store.engine.begin() as connection:
        connection.exec_driver_sql("""DO $$ BEGIN
            CREATE ROLE gpu_control_unpriv NOLOGIN NOINHERIT NOSUPERUSER;
          EXCEPTION WHEN duplicate_object THEN NULL; END $$""")
        connection.exec_driver_sql("REVOKE gpu_control_worker FROM gpu_control_unpriv")
        connection.exec_driver_sql("REVOKE gpu_control_unpriv FROM gpu_control_worker")
        connection.execute(text("SET ROLE gpu_control_migrate"))
        connection.exec_driver_sql(
            "GRANT UPDATE (account_scope) ON TABLE public.gateway_provider_account_leases_v1 "
            "TO gpu_control_worker")
        connection.exec_driver_sql(
            "GRANT UPDATE (envelope) ON TABLE public.gateway_provider_observations_v1 "
            "TO gpu_control_api")
        connection.exec_driver_sql(
            "GRANT UPDATE (envelope) ON TABLE public.gateway_paid_authorizations_v1 "
            "TO gpu_control_worker")
        connection.exec_driver_sql((DEPLOY / "database-runtime-roles.sql").read_text().replace("%", "%%"))
    return runtime_role_store


@contextmanager
def _store_transactions_as_role(store, role):
    original = store.transaction

    @contextmanager
    def role_transaction():
        with store.engine.connect() as connection:
            transaction = connection.begin()
            connection.exec_driver_sql(f"SET LOCAL ROLE {role}")
            try:
                yield connection
                transaction.commit()
            except BaseException:
                transaction.rollback()
                raise

    store.transaction = role_transaction
    try:
        yield
    finally:
        store.transaction = original
