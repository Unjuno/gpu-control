"""Shared role-scoped transaction adapter for PostgreSQL ACL tests."""

from contextlib import contextmanager
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
ROLE_NAMES = ("gpu_control_api", "gpu_control_worker", "gpu_control_migrate",
              "gpu_control_unpriv")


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
