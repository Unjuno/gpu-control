from pathlib import Path

import pytest
import yaml

from gpu_control.paid_authorization import (
    PaidAuthorizationError,
    PaidExecutionContext,
    authorize_paid_execution,
    load_paid_execution_policy,
)
from gpu_control.repository_security import RepositorySecurityEvidence


ROOT = Path(__file__).resolve().parents[1]
OWNER = "Unjuno"
REPOSITORY = "Unjuno/gpu-control"
WORKFLOW_REF = "Unjuno/gpu-control/.github/workflows/paid-runpod.yml@refs/heads/main"
REQUIRED_CHECKS = (
    "Python 3.11",
    "Python 3.12",
    "Python 3.13",
    "Trusted reference container",
    "Project bridge tests",
    "Sites Worker and D1 contract",
)


def context(**changes: object) -> PaidExecutionContext:
    values: dict[str, object] = {
        "actor": OWNER,
        "triggering_actor": OWNER,
        "repository": REPOSITORY,
        "repository_owner": OWNER,
        "event_name": "workflow_dispatch",
        "ref": "refs/heads/main",
        "workflow_ref": WORKFLOW_REF,
        "run_id": "123456789",
        "run_attempt": 1,
    }
    values.update(changes)
    return PaidExecutionContext(**values)  # type: ignore[arg-type]


def repository_security(**changes: object) -> RepositorySecurityEvidence:
    values: dict[str, object] = {
        "repository": REPOSITORY,
        "branch": "main",
        "branch_protected": True,
        "pull_request_required": True,
        "required_status_checks_enforced": True,
        "required_status_checks": REQUIRED_CHECKS,
        "required_approving_review_count": 1,
        "approval_after_last_push_required": True,
        "strict_status_checks_required": True,
        "conversation_resolution_required": True,
        "linear_history_required": True,
        "administrators_enforced": True,
        "force_pushes_blocked": True,
        "deletions_blocked": True,
        "verification_reference": "github:Unjuno/gpu-control:main:protection:sha256:" + "a" * 64,
    }
    values.update(changes)
    return RepositorySecurityEvidence(**values)  # type: ignore[arg-type]


def enabled_policy() -> dict:
    policy = load_paid_execution_policy()
    policy["live_paid_compute_enabled"] = True
    # Synthetic test-only reviewer. Production policy must name a real, independent reviewer.
    policy["github_environment"]["required_reviewer"] = "independent-reviewer-for-test"
    return policy


def authorize(ctx: PaidExecutionContext | None = None, policy: dict | None = None):  # type: ignore[no-untyped-def]
    return authorize_paid_execution(
        ctx or context(),
        policy or enabled_policy(),
        repository_security=repository_security(),
    )


def test_bundled_and_repository_paid_policies_match() -> None:
    bundled = load_paid_execution_policy()
    repository = yaml.safe_load((ROOT / "policies" / "paid-execution-policy.yaml").read_text(encoding="utf-8"))
    assert bundled == repository


def test_paid_policy_loader_rejects_duplicate_yaml_keys(tmp_path: Path) -> None:
    path = tmp_path / "duplicate-paid-policy.yaml"
    path.write_text("version: 1\nversion: 1\n", encoding="utf-8")

    with pytest.raises(PaidAuthorizationError, match="unique strings"):
        load_paid_execution_policy(path)


def test_paid_authorization_requires_exact_integer_policy_version() -> None:
    policy = enabled_policy()
    policy["version"] = True

    with pytest.raises(PaidAuthorizationError, match="policy version"):
        authorize(context(), policy)


def test_paid_authorization_rejects_non_mapping_policy_input() -> None:
    with pytest.raises(PaidAuthorizationError, match="policy must be a mapping"):
        authorize_paid_execution(context(), [])  # type: ignore[arg-type]


def test_live_paid_compute_is_disabled_by_default() -> None:
    with pytest.raises(PaidAuthorizationError, match="remains disabled"):
        authorize_paid_execution(context())


def test_live_enablement_still_requires_branch_protection_evidence() -> None:
    with pytest.raises(PaidAuthorizationError, match="branch protection evidence"):
        authorize_paid_execution(context(), enabled_policy())


def test_owner_context_can_be_authorized_only_with_protected_main_evidence() -> None:
    evidence = authorize()

    assert evidence.actor == OWNER
    assert evidence.triggering_actor == OWNER
    assert evidence.environment_name == "paid-runpod"
    assert evidence.concurrency_group == "gpu-control-paid-runpod"
    assert evidence.repository_security_reference.startswith("github:Unjuno/gpu-control:main:protection:")
    assert evidence.authorization_reference == (
        "github-actions:Unjuno/gpu-control:run:123456789:attempt:1:actor:Unjuno"
    )


def test_paid_environment_requires_a_reviewer_other_than_the_workflow_actor() -> None:
    policy = enabled_policy()
    policy["github_environment"]["required_reviewer"] = OWNER

    with pytest.raises(PaidAuthorizationError, match="independent from the authorized actor"):
        authorize(policy=policy)


def test_paid_environment_requires_a_configured_independent_reviewer() -> None:
    policy = enabled_policy()
    policy["github_environment"]["required_reviewer"] = None

    with pytest.raises(PaidAuthorizationError, match="configure an independent reviewer"):
        authorize(policy=policy)


def test_paid_environment_must_prevent_self_review() -> None:
    policy = enabled_policy()
    policy["github_environment"]["prevent_self_review"] = False

    with pytest.raises(PaidAuthorizationError, match="prevent self-review"):
        authorize(policy=policy)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("actor", "someone-else"),
        ("triggering_actor", "someone-else"),
        ("repository", "someone/fork"),
        ("repository_owner", "someone"),
        ("event_name", "pull_request"),
        ("event_name", "repository_dispatch"),
        ("event_name", "schedule"),
        ("ref", "refs/heads/feature"),
        ("workflow_ref", "Unjuno/gpu-control/.github/workflows/ci.yml@refs/heads/main"),
    ],
)
def test_non_owner_or_wrong_entrypoint_is_rejected(field: str, value: str) -> None:
    with pytest.raises(PaidAuthorizationError):
        authorize(context(**{field: value}))


def test_rerun_by_different_triggering_actor_is_rejected_even_if_original_actor_is_owner() -> None:
    with pytest.raises(PaidAuthorizationError, match="triggering_actor"):
        authorize(context(actor=OWNER, triggering_actor="write-collaborator", run_attempt=2))


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("branch_protected", "branch protection"),
        ("pull_request_required", "pull request"),
        ("required_status_checks_enforced", "required status checks"),
        ("approval_after_last_push_required", "approval after last push"),
        ("strict_status_checks_required", "strict status checks"),
        ("conversation_resolution_required", "conversation resolution"),
        ("linear_history_required", "linear history"),
        ("administrators_enforced", "administrator enforcement"),
        ("force_pushes_blocked", "force-push"),
        ("deletions_blocked", "deletion"),
    ],
)
def test_repository_control_weakening_blocks_live_authorization(field: str, message: str) -> None:
    evidence = repository_security(**{field: False})
    with pytest.raises(PaidAuthorizationError, match=message):
        authorize_paid_execution(context(), enabled_policy(), repository_security=evidence)


def test_missing_required_ci_check_blocks_live_authorization() -> None:
    evidence = repository_security(required_status_checks=REQUIRED_CHECKS[:-1])
    with pytest.raises(PaidAuthorizationError, match="missing required status checks"):
        authorize_paid_execution(context(), enabled_policy(), repository_security=evidence)


def test_insufficient_approving_reviews_blocks_live_authorization() -> None:
    evidence = repository_security(required_approving_review_count=0)
    with pytest.raises(PaidAuthorizationError, match="approving reviews"):
        authorize_paid_execution(context(), enabled_policy(), repository_security=evidence)


@pytest.mark.parametrize("schema_version", [1, True, 3])
def test_old_or_malformed_repository_security_evidence_version_is_rejected(schema_version: object) -> None:
    evidence = repository_security(schema_version=schema_version)
    with pytest.raises(PaidAuthorizationError, match="repository security evidence"):
        authorize_paid_execution(context(), enabled_policy(), repository_security=evidence)


def test_policy_requires_single_flight_and_authorization_before_queue() -> None:
    policy = enabled_policy()
    policy["concurrency"]["max_in_flight"] = 2
    with pytest.raises(PaidAuthorizationError, match="exactly one"):
        authorize(context(), policy)

    policy = enabled_policy()
    policy["concurrency"]["authorization_before_concurrency"] = False
    with pytest.raises(PaidAuthorizationError, match="before paid concurrency"):
        authorize(context(), policy)


@pytest.mark.parametrize("value", [True, 1.0, "1"])
def test_paid_policy_requires_exact_integer_single_flight_limit(value: object) -> None:
    policy = enabled_policy()
    policy["concurrency"]["max_in_flight"] = value

    with pytest.raises(PaidAuthorizationError, match="exactly one"):
        authorize(context(), policy)


def test_runpod_secret_must_be_environment_scoped() -> None:
    policy = enabled_policy()
    policy["github_environment"]["secret_scope"] = "repository"
    with pytest.raises(PaidAuthorizationError, match="environment-scoped"):
        authorize(context(), policy)
