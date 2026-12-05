"""Shared persisted-run builder for provider-account lease contracts."""

from gpu_gateway.run_schema import runs


def _queued_for_worker(store, *, run_id, owner, plan_fingerprint, run_lease_token):
    with store.transaction() as connection:
        connection.execute(runs.insert().values(
            id=run_id, owner=owner, idempotency_key="idem-" + run_id,
            request_hash="1" * 64, fingerprint=plan_fingerprint, plan={"schema_version": 2},
            state="submitting", created_at=100, started_at=100, approved_until=500,
            approval_id="approval-" + run_id, lease_until=220, lease_token=run_lease_token,
            attempt=0, submission_intent=None, handle=None,
        ))
