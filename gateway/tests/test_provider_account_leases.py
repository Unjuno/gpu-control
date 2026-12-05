"""Lease binding and lifecycle contracts."""

from uuid import uuid4

from gpu_gateway.provider_account_lease_binding import (
    ProviderLeaseIdentity,
    submission_intent_matches_lease,
)
from gpu_gateway.provider_challenge import bind_provider_challenge
from gpu_gateway.store import Store


def test_submission_intent_binding_rejects_identity_and_state_drift():
    identity = ProviderLeaseIdentity(
        provider="runpod", account_scope="a" * 64, run_id="b" * 32,
        owner="owner-a", plan_fingerprint="c" * 64,
        core_plan_fingerprint="d" * 64, authorization_id="auth-1",
    )
    challenge = {"template_id": "template-a", "name": "gpu-control-test"}
    binding = bind_provider_challenge(challenge)
    assert binding is not None
    intent = {
        "provider": identity.provider,
        "account_scope": identity.account_scope,
        "run_id": identity.run_id,
        "owner": identity.owner,
        "plan_fingerprint": identity.plan_fingerprint,
        "core_plan_fingerprint": identity.core_plan_fingerprint,
        "authorization_id": identity.authorization_id,
        "attempt": 1,
        "phase": "dispatching",
        "provider_challenge_sha256": binding.sha256,
    }
    lease = {
        "provider": identity.provider,
        "account_scope": identity.account_scope,
        "run_id": identity.run_id,
        "owner": identity.owner,
        "plan_fingerprint": identity.plan_fingerprint,
        "core_plan_fingerprint": identity.core_plan_fingerprint,
        "authorization_id": identity.authorization_id,
        "request_challenge": binding.payload,
        "request_challenge_sha256": binding.sha256,
        "state": "reserved",
        "lease_token": "e" * 64,
    }
    run = {"attempt": 1}
    common = {
        "run": run,
        "lease": lease,
        "identity": identity,
        "allowed_phases": frozenset({"dispatching"}),
        "allowed_lease_states": frozenset({"reserved"}),
        "lease_token": lease["lease_token"],
    }

    assert submission_intent_matches_lease(intent=intent, **common)
    for field in (
        "provider", "account_scope", "run_id", "owner", "plan_fingerprint",
        "core_plan_fingerprint", "authorization_id", "provider_challenge_sha256",
    ):
        changed = dict(intent)
        changed[field] = "mismatch"
        assert not submission_intent_matches_lease(intent=changed, **common)

    for field in (
        "provider", "account_scope", "run_id", "owner", "plan_fingerprint",
        "core_plan_fingerprint", "authorization_id", "request_challenge_sha256",
        "lease_token",
    ):
        changed = dict(lease)
        changed[field] = "mismatch"
        assert not submission_intent_matches_lease(
            intent=intent, **{**common, "lease": changed},
        )

    assert not submission_intent_matches_lease(
        intent=intent, **{**common, "run": {"attempt": 2}},
    )
    assert not submission_intent_matches_lease(
        intent={**intent, "phase": "unknown"}, **common,
    )
    assert not submission_intent_matches_lease(
        intent=intent, **{**common, "allowed_lease_states": frozenset({"active"})},
    )
    assert not submission_intent_matches_lease(
        intent=intent, **{**common, "lease_token": "f" * 64},
    )


def test_provider_account_lease_excludes_a_second_run_until_confirmed_release(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease.db'}")
    store.initialize()
    scope = "a" * 64
    plan = "b" * 64
    first_run = uuid4().hex
    second_run = uuid4().hex

    lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=first_run,
        owner="owner-a", plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=100,
    )
    assert lease is not None
    assert lease.state == "reserved"
    assert len(lease.lease_token) == 64
    retry_lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=first_run,
        owner="owner-a", plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=100,
    )
    assert retry_lease is not None
    assert retry_lease.lease_token == lease.lease_token
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="reserved", new_state="submitting", now=100,
    )
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"spec": {"api_key": "must-not-persist"}}, now=100,
    )
    for key_name in ("GPU_CONTROL_COMPLETION_KEY_B64", "adapter_signing_key", "private_key_pem"):
        assert not store.provider_account_leases.bind_provider_account_lease_challenge(
            account_scope=scope, run_id=first_run, owner="owner-a",
            plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
            authorization_id="auth-test", lease_token=lease.lease_token,
            request_challenge={"env": {key_name: "test-placeholder"}}, now=100,
        )
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"env": ({"private_key": "test-placeholder"},)}, now=100,
    )
    deeply_nested = {"level": None}
    cursor = deeply_nested
    for _ in range(70):
        cursor["level"] = {"level": None}
        cursor = cursor["level"]
    cursor["completion_key"] = "test-placeholder"
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge=deeply_nested, now=100,
    )
    assert store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"template_id": "gpu-template", "name": "run-" + first_run}, now=100,
    )
    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="reserved", new_state="submitting", now=100,
    )
    assert not store.provider_account_leases.bind_provider_account_lease_challenge(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64,
        authorization_id="auth-test", lease_token=lease.lease_token,
        request_challenge={"template_id": "replacement"}, now=100,
    )
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=retry_lease.lease_token,
        expected_state="reserved", new_state="submitting", now=100,
    )
    assert store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=second_run,
        owner="owner-b", plan_fingerprint="c" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=101,
    ) is None

    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="submitting", new_state="uncertain", now=102,
    )
    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="uncertain", new_state="active",
        provider_job_id="pod-1", now=103,
    )
    assert not store.provider_account_leases.release_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        provider_job_id="pod-1", cleanup_confirmed=False, now=104,
    )
    assert store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="active", new_state="cleanup_pending", now=105,
    )
    assert not store.provider_account_leases.release_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        provider_job_id="pod-2", cleanup_confirmed=True, now=106,
    )
    assert store.provider_account_leases.release_provider_account_lease(
        account_scope=scope, run_id=first_run, owner="owner-a",
        plan_fingerprint=plan, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        provider_job_id="pod-1", cleanup_confirmed=True, now=107,
    )

    next_lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=second_run,
        owner="owner-b", plan_fingerprint="c" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=108,
    )
    assert next_lease is not None
    assert next_lease.run_id == second_run
    assert next_lease.lease_token != lease.lease_token
    store.engine.dispose()


def test_provider_account_lease_transition_rejects_stale_identity_and_state(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'provider-account-lease-fencing.db'}")
    store.initialize()
    scope = "d" * 64
    run_id = uuid4().hex
    lease = store.provider_account_leases.reserve_provider_account_lease(
        provider="runpod", account_scope=scope, run_id=run_id,
        owner="owner-a", plan_fingerprint="e" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", now=100,
    )
    assert lease is not None
    assert lease.state == "reserved"

    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint="f" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="submitting", new_state="active", now=101,
    )
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint="e" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token="0" * 64,
        expected_state="submitting", new_state="active", now=101,
    )
    assert not store.provider_account_leases.transition_provider_account_lease(
        account_scope=scope, run_id=run_id, owner="owner-a",
        plan_fingerprint="e" * 64, core_plan_fingerprint="e" * 64, authorization_id="auth-test", lease_token=lease.lease_token,
        expected_state="active", new_state="cleanup_pending", now=101,
    )
    store.engine.dispose()
