# ADR 0406: Centralize the Sites provider-adapter test environment

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-05.

## Context

Sites integration tests repeated the same provider-adapter URL, signing key,
key ID, and proxy-token values in multiple files. The repeated values were
test fixtures, not runtime configuration, but each copy made the expected
adapter environment harder to update consistently. One training authorization
case intentionally uses distinct credentials to exercise its authorization
boundary.

## Decision

`sites/gpu-control-sites/test-support/worker_integration_fixtures.js` owns the
standard and training-authorization adapter test profiles through
`configureProviderAdapterTestEnvironment`. Integration tests select one named
profile instead of declaring credential values. The Worker architecture
check rejects adapter setting names in integration test files, so adding an
inline assignment, object field, or `Object.assign` does not evade the rule.

The helper does not change production settings, credential handling, test
behavior, or provider access. Provider-client unit tests retain their explicit
boundary inputs because those values are the subject of the tests.

## Consequences

- The adapter test endpoint and default dummy credentials have one fixture
  owner.
- Test-specific credentials are selected through a named fixture profile.
- New integration tests cannot silently add another ad hoc adapter setup.
- The common fixture remains test-only and is not included in the Worker
  runtime module graph.

## Validation

The touched integration tests, Sites test suite, build, architecture guard, and
exact PR-head CI are validated with the implementation batch. No provider,
credential, account, or deployed setting is accessed.
