"""PostgreSQL process-atomic RunPod lease and submission-intent contract."""

import os
from multiprocessing import get_context
from queue import Empty
from uuid import uuid4

import pytest
from sqlalchemy import insert, text

from gpu_gateway.store import Store, runs


def _reserve_provider_account_intent_process(url, barrier, result_queue, *, index,
                                             account_scope, run_id, owner,
                                             plan_fingerprint, core_plan_fingerprint,
                                             authorization_id, run_lease_token):
    """Compete through separate processes/connections against shared PostgreSQL."""
    store = Store(url)
    try:
        barrier.wait(timeout=20)
        lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
            provider="runpod", account_scope=account_scope, run_id=run_id,
            owner=owner, plan_fingerprint=plan_fingerprint,
            core_plan_fingerprint=core_plan_fingerprint,
            authorization_id=authorization_id,
            run_lease_token=run_lease_token, attempt=1,
            request_challenge={"name": "gpu-control-" + run_id,
                               "template_id": "template-test"},
            now=2_000_000_000 + index,
        )
        reloaded = store.provider_account_leases.read_provider_account_lease_for_run(
            run_id=run_id, owner=owner, plan_fingerprint=plan_fingerprint,
            run_lease_token=run_lease_token, now=2_000_000_000 + index,
        )
        result_queue.put((index, lease is not None, reloaded is not None,
                          bool(lease and reloaded and lease.lease_token == reloaded.lease_token)))
    except BaseException as error:
        result_queue.put((index, False, type(error).__name__))
        raise
    finally:
        store.engine.dispose()


def test_postgres_provider_account_lease_and_run_intent_are_process_atomic():
    """Two worker processes must not split or duplicate one account reservation."""
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')

    store = Store(url)
    store.initialize()
    account_scope = uuid4().hex + uuid4().hex
    candidates = [(uuid4().hex, uuid4().hex) for _ in range(2)]
    fingerprints = [uuid4().hex + uuid4().hex for _ in candidates]
    owners = ["lease-process-" + uuid4().hex for _ in candidates]
    try:
        with store.transaction() as connection:
            for index, ((run_id, run_token), fingerprint, owner) in enumerate(
                    zip(candidates, fingerprints, owners)):
                connection.execute(runs.insert().values(
                    id=run_id, owner=owner, idempotency_key="lease-" + uuid4().hex,
                    request_hash="1" * 64, fingerprint=fingerprint,
                    plan={"schema_version": 2}, state="submitting", created_at=1,
                    started_at=1, approved_until=2_100_000_000,
                    approval_id="approval-" + uuid4().hex, lease_until=2_000_000_120,
                    lease_token=run_token, attempt=0, submission_intent=None,
                ))

        context = get_context("spawn")
        barrier = context.Barrier(2)
        result_queue = context.Queue()
        processes = []
        for index, ((run_id, run_token), fingerprint, owner) in enumerate(
                zip(candidates, fingerprints, owners)):
            process = context.Process(
                target=_reserve_provider_account_intent_process,
                kwargs={
                    "url": url, "barrier": barrier, "result_queue": result_queue,
                    "index": index, "account_scope": account_scope,
                    "run_id": run_id, "owner": owner,
                    "plan_fingerprint": fingerprint,
                    "core_plan_fingerprint": "c" * 64,
                    "authorization_id": "auth-" + str(index),
                    "run_lease_token": run_token,
                },
            )
            processes.append(process)
            process.start()

        results = []
        for _ in processes:
            try:
                results.append(result_queue.get(timeout=30))
            except Empty:
                break
        for process in processes:
            process.join(timeout=30)
        assert all(not process.is_alive() for process in processes)
        assert all(process.exitcode == 0 for process in processes)
        assert len(results) == 2 and all(len(result) == 4 for result in results)
        assert sum(won for _, won, _, _ in results) == 1
        assert all(reloaded == won and same_lease == won
                   for _, won, reloaded, same_lease in results)

        persisted = [store.read(run_id) for run_id, _ in candidates]
        assert sum(run["submission_intent"] is not None for run in persisted) == 1
        assert sum(run["attempt"] == 1 for run in persisted) == 1
        with store.engine.connect() as connection:
            lease = connection.execute(text(
                "SELECT run_id, state FROM gateway_provider_account_leases_v1 "
                "WHERE account_scope = :scope"
            ), {"scope": account_scope}).one()
        winner_id = next(run["id"] for run in persisted if run["submission_intent"] is not None)
        assert lease.run_id == winner_id and lease.state == "reserved"
    finally:
        with store.engine.begin() as connection:
            connection.execute(text(
                "DELETE FROM gateway_provider_account_leases_v1 WHERE account_scope = :scope"
            ), {"scope": account_scope})
            for run_id, _ in candidates:
                connection.execute(runs.delete().where(runs.c.id == run_id))
        store.engine.dispose()
