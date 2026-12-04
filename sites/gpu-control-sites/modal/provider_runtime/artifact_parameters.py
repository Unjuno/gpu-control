"""Validate the shared immutable Hugging Face artifact parameter contract."""
from __future__ import annotations

from collections.abc import Collection
import re

from .artifact_contract import (
    PROVIDER_ARTIFACT_PARAMETER_FIELDS,
    PROVIDER_ARTIFACT_PATH_PATTERN,
    PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN,
    PROVIDER_ARTIFACT_REVISION_PATTERN,
    PROVIDER_ARTIFACT_SHA256_PATTERN,
)

_REPOSITORY_ID = re.compile(PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN)
_REVISION = re.compile(PROVIDER_ARTIFACT_REVISION_PATTERN)
_PATH = re.compile(PROVIDER_ARTIFACT_PATH_PATTERN)
_SHA256 = re.compile(PROVIDER_ARTIFACT_SHA256_PATTERN)


def is_allowlisted_artifact_repository(
    repository: object,
    *,
    allowed_repositories: Collection[str],
) -> bool:
    return (
        isinstance(repository, str)
        and _REPOSITORY_ID.fullmatch(repository) is not None
        and repository in allowed_repositories
    )


def is_sha256_hex(value: object) -> bool:
    """Check the canonical lowercase hexadecimal SHA-256 representation."""
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def is_provider_artifact_parameters(
    parameters: object,
    *,
    allowed_repositories: Collection[str],
) -> bool:
    """Check the exact four-field shape and immutable lexical contract.

    Caller-specific repository policy and public error handling stay with the
    plan and provider boundaries that use this predicate.
    """
    if not isinstance(parameters, dict) or set(parameters) != set(PROVIDER_ARTIFACT_PARAMETER_FIELDS):
        return False
    repository = parameters["artifact_repo_id"]
    revision = parameters["artifact_revision"]
    path = parameters["artifact_path"]
    checksum = parameters["artifact_sha256"]
    return (
        is_allowlisted_artifact_repository(
            repository, allowed_repositories=allowed_repositories)
        and isinstance(revision, str)
        and _REVISION.fullmatch(revision) is not None
        and isinstance(path, str)
        and _PATH.fullmatch(path) is not None
        and is_sha256_hex(checksum)
    )
