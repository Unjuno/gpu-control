"""PostgreSQL transaction, admission and worker-lease contracts."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from queue import Empty
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text, update

from gpu_gateway.backends import DemoBackend
from gpu_gateway.workload_registry import Workload
from gpu_gateway.config import Settings
from gpu_gateway.paid_authorization_bridge import VerifiedPaidAuthorization
from gpu_gateway.service import ExperimentService, Prepare, Principal
from gpu_gateway.run_schema import control, runs
from gpu_gateway.store import Store
from gpu_gateway.worker import Worker

def test_postgres_paid_authorization_rechecks_approval_clock_after_lock_wait():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    store = Store(url); store.initialize()
    run_id, owner, plan, approval = uuid4().hex, 'lock-clock-' + uuid4().hex, 'a' * 64, 'b' * 32
    authorization_id = 'auth-' + uuid4().hex
    envelope = {
        'authorization_id': authorization_id, 'issuer': 'issuer-test',
        'revocation_id': 'rev-' + uuid4().hex, 'run_id': run_id,
        'approval_id': approval, 'owner': owner, 'actor': owner,
        'decision_record_id': approval, 'gateway_plan_fingerprint': plan,
        'core_plan_fingerprint': 'c' * 64,
        'authorization_reference': 'decision-test', 'expires_at': 300,
    }
    verified = VerifiedPaidAuthorization(
        authorization_id=authorization_id, revocation_id=envelope['revocation_id'],
        issuer='issuer-test', run_id=run_id, approval_id=approval, owner=owner,
        actor=owner, decision_record_id=approval, gateway_plan_fingerprint=plan,
        core_plan_fingerprint='c' * 64, valid_until=300,
        authorization_reference='decision-test',
    )
    with store.transaction() as connection:
        connection.execute(insert(runs).values(
            id=run_id, owner=owner, idempotency_key='lock-clock-' + run_id, request_hash='d' * 64,
            fingerprint=plan, plan={'schema_version': 2}, state='approved',
            created_at=1, started_at=0, approved_until=180, approval_id=approval,
            handle=None, result=None, error='', lease_until=0, lease_token='',
            cancel_requested=False, slot_reserved=False,
        ))
    assert store.paid_authorization_store.persist_verified(
        run_id=run_id, owner=owner, plan_fingerprint=plan, approval_id=approval,
        envelope=envelope, verified=verified, now=170,
    ) is True

    clock = {'now': 170}
    reader = Store(url)
    started = threading.Event()
    result = []

    def read_authorization():
        started.set()
        result.append(reader.paid_authorization_store.read_current(
            run_id=run_id, owner=owner, plan_fingerprint=plan,
            approval_id=approval, now=lambda: clock['now'],
        ))

    with store.engine.connect() as blocker:
        transaction = blocker.begin()
        blocker.execute(select(runs.c.id).where(runs.c.id == run_id).with_for_update()).first()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(read_authorization)
            assert started.wait(timeout=5)
            deadline = time.monotonic() + 10
            waiting = False
            while time.monotonic() < deadline:
                with store.engine.connect() as observer:
                    rows = observer.execute(text(
                        "SELECT wait_event_type FROM pg_stat_activity "
                        "WHERE datname = current_database() AND wait_event_type = 'Lock' "
                        "AND query LIKE '%gateway_runs_v1%'"
                    )).all()
                if rows:
                    waiting = True
                    break
                time.sleep(0.05)
            assert waiting, 'reader did not enter a PostgreSQL row-lock wait'
            clock['now'] = 181
            transaction.commit()
            assert future.result(timeout=10) is None
    reader.engine.dispose(); store.engine.dispose()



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



def test_postgres_parallel_admission_and_cross_process_state():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    settings = Settings(database_url=url)
    store = Store(url); store.initialize()
    scopes = frozenset({'experiments:read','experiments:run','experiments:cancel'})
    owner = Principal(uuid4().hex, scopes, browser=True)
    service = ExperimentService(store, settings, {'demo':Workload(provider='demo')})
    request = Prepare(workload='demo', idempotency_key='postgres-test')
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = list(pool.map(lambda _: service.prepare(owner, request), range(20)))
    assert len({job['id'] for job in jobs}) == 1
    job = jobs[0]; service.approve(owner, job['id'], job['fingerprint'])
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: service.submit(owner, job['id']), range(20)))
    with store.engine.connect() as c:
        assert c.execute(select(control.c.active_count)).scalar_one() == 1
    # A second engine represents a different process without shared memory.
    other = Store(url)
    assert other.read(job['id'])['state'] == 'queued'
    service.cancel(owner, job['id'])
    with other.engine.connect() as c:
        assert c.execute(select(control.c.active_count)).scalar_one() == 0
    other.engine.dispose(); store.engine.dispose()



def test_postgres_worker_lease_has_one_current_owner():
    url = os.environ.get('GATEWAY_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires a dedicated PostgreSQL test database')
    settings = Settings(database_url=url)
    store = Store(url); store.initialize()
    scopes = frozenset({'experiments:read', 'experiments:run', 'experiments:cancel'})
    owner = Principal(uuid4().hex, scopes, browser=True)
    service = ExperimentService(store, settings, {'demo': Workload(provider='demo')})
    prepared = service.prepare(owner, Prepare(workload='demo', idempotency_key='lease-' + uuid4().hex))
    service.approve(owner, prepared['id'], prepared['fingerprint'])
    service.submit(owner, prepared['id'])

    workers = [Worker(Store(url), settings, {'demo': DemoBackend()}) for _ in range(8)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        claims = list(pool.map(lambda worker: worker.claim(), workers))
    first_claims = [claim for claim in claims if claim is not None]
    assert len(first_claims) == 1
    stale = first_claims[0]

    # Simulate expiry while the previous process is paused after claiming.
    with store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared['id']).values(lease_until=0))
    replacement = workers[1].claim()
    assert replacement is not None
    assert replacement['lease_token'] != stale['lease_token']
    assert workers[0].update(stale, state='failed', result={'stale': True}) is False
    workers[0].finish(stale, 'failed', {'stale': True})
    saved = store.read(prepared['id'])
    assert saved['lease_token'] == replacement['lease_token']
    assert saved['result'] is None
    assert saved['state'] == 'submit_unknown'

    # The PostgreSQL service is shared by all tests in this module/run.
    # Release this synthetic in-flight reservation so test order cannot affect
    # later admission checks.
    with store.transaction() as connection:
        connection.execute(update(runs).where(runs.c.id == prepared['id']).values(
            state='cancelled', cancel_requested=True, slot_reserved=False, lease_until=0))
        connection.execute(update(control).where(control.c.id == 1).values(
            active_count=control.c.active_count - 1))

    for worker in workers:
        worker.store.engine.dispose()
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
