"""Provider lease recovery and worker-claim fencing contracts."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import select

from gpu_gateway.run_schema import runs
from gpu_gateway.store import Store
from provider_account_lease_test_support import _queued_for_worker


def test_provider_account_lease_recovery_read_is_bound_to_current_worker_claim(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'provider-account-lease-reload.db'}"
    store = Store(database_url)
    recovery_store = Store(database_url)
    store.initialize()
    run_id, first_worker_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    challenge = {"name": "gpu-control-" + run_id, "template_id": "template-a"}
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=first_worker_token)
    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope="b" * 64, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="c" * 64,
        authorization_id="paid-auth-1", run_lease_token=first_worker_token,
        attempt=1, request_challenge=challenge, now=110,
    )
    assert lease is not None

    loaded = recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=first_worker_token, now=120,
    )
    assert loaded == lease
    assert loaded.request_challenge == challenge
    assert recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="other-owner", plan_fingerprint=fingerprint,
        run_lease_token=first_worker_token, now=120,
    ) is None
    assert recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint="d" * 64,
        run_lease_token=first_worker_token, now=120,
    ) is None
    assert recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=first_worker_token, now=220,
    ) is None

    successor_token = uuid4().hex
    with store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(
            lease_token=successor_token, lease_until=320,
        ))
    assert recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=first_worker_token, now=230,
    ) is None
    recovered = recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=successor_token, now=230,
    )
    assert recovered == lease
    with store.transaction() as connection:
        row = connection.execute(select(runs.c.submission_intent).where(
            runs.c.id == run_id)).scalar_one()
        connection.execute(runs.update().where(runs.c.id == run_id).values(
            submission_intent=row | {"provider_challenge_sha256": "0" * 64},
        ))
    assert recovery_store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=successor_token, now=230,
    ) is None
    recovery_store.engine.dispose()
    store.engine.dispose()


def test_provider_account_intent_conflict_rolls_back_both_records(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-intent-conflict.db'}")
    store.initialize()
    scope = "d" * 64
    winner_id, winner_token = uuid4().hex, uuid4().hex
    loser_id, loser_token = uuid4().hex, uuid4().hex
    challenge = {"name": "same-account"}
    _queued_for_worker(store, run_id=winner_id, owner="winner", plan_fingerprint="e" * 64,
                       run_lease_token=winner_token)
    _queued_for_worker(store, run_id=loser_id, owner="loser", plan_fingerprint="f" * 64,
                       run_lease_token=loser_token)
    winner = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=winner_id, owner="winner",
        plan_fingerprint="e" * 64, core_plan_fingerprint="1" * 64,
        authorization_id="paid-winner", run_lease_token=winner_token, attempt=1,
        request_challenge=challenge, now=110,
    )
    assert winner is not None

    loser = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=loser_id, owner="loser",
        plan_fingerprint="f" * 64, core_plan_fingerprint="2" * 64,
        authorization_id="paid-loser", run_lease_token=loser_token, attempt=1,
        request_challenge=challenge, now=111,
    )

    assert loser is None
    assert store.read(loser_id)["submission_intent"] is None
    assert store.read(loser_id)["attempt"] == 0
    store.engine.dispose()


def test_provider_account_intent_rejects_stale_worker_token_without_lease(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-intent-stale.db'}")
    store.initialize()
    run_id, run_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=run_token)

    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope="b" * 64, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="c" * 64,
        authorization_id="paid-auth-1", run_lease_token=uuid4().hex, attempt=1,
        request_challenge={"name": "run"}, now=110,
    )

    assert lease is None
    assert store.read(run_id)["submission_intent"] is None
    with store.engine.connect() as connection:
        assert connection.exec_driver_sql(
            "SELECT count(*) FROM gateway_provider_account_leases_v1"
        ).scalar_one() == 0
    store.engine.dispose()


def test_provider_account_intent_competition_has_one_commit_across_store_instances(tmp_path):
    database = tmp_path / "provider-account-intent-race.db"
    stores = [Store(f"sqlite:///{database}") for _ in range(2)]
    for store in stores:
        store.initialize()
    candidates = [(uuid4().hex, uuid4().hex), (uuid4().hex, uuid4().hex)]
    for index, (run_id, token) in enumerate(candidates):
        _queued_for_worker(stores[index], run_id=run_id, owner=f"owner-{index}",
                           plan_fingerprint=str(index + 1) * 64, run_lease_token=token)
    barrier = Barrier(2)

    def reserve(index):
        run_id, token = candidates[index]
        barrier.wait(timeout=5)
        return stores[index].provider_account_leases.reserve_provider_account_lease_with_submission_intent(
            provider="runpod", account_scope="9" * 64, run_id=run_id,
            owner=f"owner-{index}", plan_fingerprint=str(index + 1) * 64,
            core_plan_fingerprint="a" * 64, authorization_id=f"auth-{index}",
            run_lease_token=token, attempt=1,
            request_challenge={"name": f"run-{run_id}"}, now=200 + index,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(pool.map(reserve, (0, 1)))

    assert sum(lease is not None for lease in leases) == 1
    committed_runs = [store.read(run_id) for store, (run_id, _) in zip(stores, candidates)]
    assert sum(run["submission_intent"] is not None for run in committed_runs) == 1
    assert sum(run["attempt"] == 1 for run in committed_runs) == 1
    for store in stores:
        store.engine.dispose()


def test_provider_lease_transition_requires_current_worker_claim(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease-worker-fence.db'}")
    store.initialize()
    run_id, first_token = uuid4().hex, uuid4().hex
    fingerprint = "a" * 64
    scope = "b" * 64
    challenge = {"template_id": "template-a", "name": "gpu-control-" + run_id}
    _queued_for_worker(store, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
                       run_lease_token=first_token)
    lease = store.provider_account_leases.reserve_provider_account_lease_with_submission_intent(
        provider="runpod", account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint=fingerprint, core_plan_fingerprint="c" * 64,
        authorization_id="paid-auth-1", run_lease_token=first_token,
        attempt=1, request_challenge=challenge, now=110,
    )
    assert lease is not None

    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=first_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="reserved", new_state="submitting", now=120,
    )

    successor_token = uuid4().hex
    with store.transaction() as connection:
        connection.execute(runs.update().where(runs.c.id == run_id).values(
            lease_token=successor_token, lease_until=300,
        ))
    assert not store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=first_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="submitting", new_state="active", provider_job_id="pod-stale", now=130,
    )
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=successor_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="submitting", new_state="uncertain", now=130,
    )
    loaded = store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=successor_token, now=130,
    )
    assert loaded is not None and loaded.state == "uncertain"
    assert store.provider_account_leases.transition_provider_account_lease_for_run(
        account_scope=scope, run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        lease_token=lease.lease_token, run_lease_token=successor_token,
        core_plan_fingerprint="c" * 64, authorization_id="paid-auth-1",
        expected_state="uncertain", new_state="active", provider_job_id="pod-reconciled", now=140,
    )
    active = store.provider_account_leases.read_provider_account_lease_for_run(
        run_id=run_id, owner="owner-a", plan_fingerprint=fingerprint,
        run_lease_token=successor_token, now=140,
    )
    assert active is not None and active.state == "active"
    assert active.provider_job_id == "pod-reconciled"
    store.engine.dispose()
