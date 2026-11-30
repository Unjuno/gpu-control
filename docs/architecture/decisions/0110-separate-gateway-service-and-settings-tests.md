# ADR 0110: separate Gateway service and settings tests

## Status

Accepted for the isolated A227 refactoring batch.

## Context

`gateway/tests/test_service.py` mixed run lifecycle behavior with environment
loading, hosted deployment validation, credentials, and configuration limits.
Those configuration tests exercise `Settings` directly and do not require the
service fixture or service implementation.

## Decision

Keep run preparation, approval, submission, cancellation, recovery, and cleanup
tests in `test_service.py`. Move the existing `Settings` validation and
environment-loading tests unchanged to `test_settings.py`. Do not alter the
settings implementation, schemas, or runtime contracts in this batch.

## Consequences

- Configuration behavior has a clear test owner independent of run lifecycle.
- Service tests are shorter and edits to unrelated settings cases no longer
  collide with service lifecycle changes.
- Test names and function bodies remain unchanged, preserving test behavior.
- This split does not assert that all configuration tests across the repository
  belong in this module; provider-specific configuration remains with its
  provider contract tests.
