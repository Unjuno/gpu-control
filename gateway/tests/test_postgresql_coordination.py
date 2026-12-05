"""PostgreSQL transaction, admission and worker-lease contracts."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text, update

from gpu_gateway.backends import DemoBackend
from gpu_gateway.config import Settings
from gpu_gateway.workload_config import Workload
from gpu_gateway.paid_authorization_bridge import VerifiedPaidAuthorization
from gpu_gateway.service import ExperimentService, Prepare, Principal
from gpu_gateway.store import Store, control, runs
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
