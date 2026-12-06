# ADR 0398: Share Docker daemon readiness for integration tests

## Status

Accepted

## Context

Four opt-in Gateway integration modules independently checked whether Docker
was available before collection. Three let executable lookup and daemon timeout
errors escape module import, while the fourth treated them as an unavailable
daemon. That duplicated a precondition and gave equivalent tests different
failure behavior.

## Decision

`gateway/tests/docker_test_support.py` owns the bounded Docker daemon readiness
check. It returns false when the executable is absent, `docker info` exits
unsuccessfully, or invocation fails or times out. All four opt-in integration
modules import that function for their `skipif` precondition. The Gateway test
structure contract checks both the unique implementation and its consumers.

## Consequences

- Equivalent opt-in tests use one bounded, quiet readiness check.
- Docker-dependent tests skip consistently when Docker is unavailable.
- This only controls test collection; it does not prove Docker-backed runtime
  behavior or change production code.
