from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Mapping

from .object_contracts import require_schema_version
from .repository_security import RepositorySecurityError, RepositorySecurityEvidence
from .text_contract import require_control_text
from .yaml_policy import load_yaml_policy_mapping


class PaidAuthorizationError(ValueError):
    """Raised when a GitHub Actions context is not allowed to reach paid compute."""


@dataclass(frozen=True)
class PaidExecutionContext:
    actor: str
    triggering_actor: str
    repository: str
    repository_owner: str
    event_name: str
    ref: str
    workflow_ref: str
    run_id: str
    run_attempt: int


@dataclass(frozen=True)
class PaidAuthorizationEvidence:
    actor: str
    triggering_actor: str
    repository: str
    event_name: str
    ref: str
    workflow_ref: str
    run_id: str
    run_attempt: int
    environment_name: str
    concurrency_group: str
    repository_security_reference: str
    authorization_reference: str


def load_paid_execution_policy(path: str | Path | None = None) -> dict[str, Any]:
    if path is None:
        resource = resources.files("gpu_control").joinpath("default_paid_execution_policy.yaml")
        with resource.open("rb") as handle:
            return load_yaml_policy_mapping(
                handle,
                "paid execution policy",
                error_type=PaidAuthorizationError,
            )
    else:
        with Path(path).open("rb") as handle:
            return load_yaml_policy_mapping(
                handle,
                "paid execution policy",
                error_type=PaidAuthorizationError,
            )


def _text(value: object, field: str) -> str:
    return require_control_text(value, field, error_type=PaidAuthorizationError)


def _mapping(value: object, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PaidAuthorizationError(f"{field} must be a mapping")
    return value


def authorize_paid_execution(
    context: PaidExecutionContext,
    policy: Mapping[str, Any] | None = None,
    *,
    repository_security: RepositorySecurityEvidence | None = None,
    require_live_enabled: bool = True,
) -> PaidAuthorizationEvidence:
    """Authorize the one GitHub identity allowed to approach the paid boundary.

    This gate deliberately validates both ``actor`` and ``triggering_actor``. GitHub
    re-runs retain the privileges of the original actor, so checking only ``actor``
    would allow another write-capable user to re-run an owner's historical paid run.

    A live-enabled policy additionally requires trusted evidence that GitHub is
    actually enforcing branch protection on main. Policy text alone is not proof of
    repository configuration and can never substitute for this evidence.

    The function does not grant access to any secret and does not replace the
    protected GitHub Environment. It is an independent fail-closed code gate that
    must run before a paid job enters its global concurrency group.
    """

    policy = load_paid_execution_policy() if policy is None else policy
    if not isinstance(policy, Mapping):
        raise PaidAuthorizationError("paid execution policy must be a mapping")
    require_schema_version(
        policy.get("version"), 1, "paid execution policy", error_type=PaidAuthorizationError,
        error_message="unsupported paid execution policy version",
    )

    live_enabled = policy.get("live_paid_compute_enabled") is True
    if require_live_enabled and not live_enabled:
        raise PaidAuthorizationError("live paid compute remains disabled by policy")

    repository_security_reference = "not-live"
    if live_enabled:
        if repository_security is None:
            raise PaidAuthorizationError("live paid compute requires trusted GitHub branch protection evidence")
        try:
            repository_security.validate_against_policy(policy)
        except RepositorySecurityError as exc:
            raise PaidAuthorizationError(str(exc)) from exc
        repository_security_reference = repository_security.verification_reference

    identity = _mapping(policy.get("github_identity"), "github_identity")
    environment = _mapping(policy.get("github_environment"), "github_environment")
    concurrency = _mapping(policy.get("concurrency"), "concurrency")

    actor = _text(context.actor, "actor")
    triggering_actor = _text(context.triggering_actor, "triggering_actor")
    repository = _text(context.repository, "repository")
    repository_owner = _text(context.repository_owner, "repository_owner")
    event_name = _text(context.event_name, "event_name")
    ref = _text(context.ref, "ref")
    workflow_ref = _text(context.workflow_ref, "workflow_ref")
    run_id = _text(context.run_id, "run_id")
    if not run_id.isdecimal() or int(run_id) <= 0:
        raise PaidAuthorizationError("run_id must be a positive GitHub Actions run id")
    if isinstance(context.run_attempt, bool) or not isinstance(context.run_attempt, int) or context.run_attempt < 1:
        raise PaidAuthorizationError("run_attempt must be a positive integer")

    expected_repository = _text(identity.get("repository"), "policy repository")
    expected_owner = _text(identity.get("repository_owner"), "policy repository_owner")
    expected_actor = _text(identity.get("authorized_actor"), "policy authorized_actor")
    expected_triggering_actor = _text(
        identity.get("authorized_triggering_actor"), "policy authorized_triggering_actor"
    )
    expected_event = _text(identity.get("event_name"), "policy event_name")
    expected_ref = _text(identity.get("ref"), "policy ref")
    expected_workflow_path = _text(identity.get("workflow_path"), "policy workflow_path")

    checks = {
        "repository": (repository, expected_repository),
        "repository_owner": (repository_owner, expected_owner),
        "actor": (actor, expected_actor),
        "triggering_actor": (triggering_actor, expected_triggering_actor),
        "event_name": (event_name, expected_event),
        "ref": (ref, expected_ref),
    }
    for label, (actual, expected) in checks.items():
        if actual != expected:
            raise PaidAuthorizationError(f"{label} is not authorized for paid compute")

    if identity.get("require_actor_and_triggering_actor_match") is not True:
        raise PaidAuthorizationError("paid policy must require actor/triggering_actor equality")
    if actor != triggering_actor:
        raise PaidAuthorizationError("paid workflow re-run by a different triggering actor is forbidden")

    expected_workflow_ref = f"{expected_repository}/{expected_workflow_path}@{expected_ref}"
    if workflow_ref != expected_workflow_ref:
        raise PaidAuthorizationError("workflow_ref is not the owner-only paid workflow on main")

    environment_name = _text(environment.get("name"), "paid environment name")
    reviewer_value = environment.get("required_reviewer")
    if reviewer_value is None:
        raise PaidAuthorizationError("paid environment must configure an independent reviewer")
    required_reviewer = _text(reviewer_value, "paid environment required_reviewer")
    if required_reviewer == expected_actor:
        raise PaidAuthorizationError("paid environment reviewer must be independent from the authorized actor")
    if environment.get("prevent_self_review") is not True:
        raise PaidAuthorizationError("paid environment must prevent self-review")
    if environment.get("secret_scope") != "environment_only":
        raise PaidAuthorizationError("paid provider secret must be environment-scoped")
    secrets = environment.get("secret_names")
    if not isinstance(secrets, list) or secrets != ["RUNPOD_API_KEY"]:
        raise PaidAuthorizationError("paid environment must expose only the expected RunPod secret name")

    group = _text(concurrency.get("group"), "paid concurrency group")
    if type(concurrency.get("max_in_flight")) is not int or concurrency["max_in_flight"] != 1:
        raise PaidAuthorizationError("paid concurrency must allow exactly one in-flight job")
    if concurrency.get("cancel_in_progress") is not False:
        raise PaidAuthorizationError("paid concurrency must not cancel an already-running GPU job")
    if concurrency.get("authorization_before_concurrency") is not True:
        raise PaidAuthorizationError("authorization must run before paid concurrency admission")
    if concurrency.get("unauthorized_runs_must_not_enter_paid_queue") is not True:
        raise PaidAuthorizationError("unauthorized runs must not enter the paid queue")

    reference = f"github-actions:{repository}:run:{run_id}:attempt:{context.run_attempt}:actor:{actor}"
    return PaidAuthorizationEvidence(
        actor=actor,
        triggering_actor=triggering_actor,
        repository=repository,
        event_name=event_name,
        ref=ref,
        workflow_ref=workflow_ref,
        run_id=run_id,
        run_attempt=context.run_attempt,
        environment_name=environment_name,
        concurrency_group=group,
        repository_security_reference=repository_security_reference,
        authorization_reference=reference,
    )
