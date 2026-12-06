# ADR 0044: Give host Docker commands one environment owner

**Status:** Accepted
**Date:** 2026-11-30

## Context

The legacy Gateway's Docker CLI calls use `_docker_env()` to preserve
operator-selected Docker connection settings while excluding unrelated host
environment. Bounded log retrieval accepted an optional environment and
duplicated a smaller `PATH`/`HOME`/`LANG` fallback. Its only production caller
already supplied `_docker_env()`, so the fallback was unreachable in normal
operation and created a second, incomplete policy.

## Decision

- `LocalContainerBackend._docker_env()` is the sole builder for Docker CLI
  process environment.
- It includes `PATH`, `HOME`, fixed `LANG=C`, and only the allowlisted
  `DOCKER_HOST`, `DOCKER_CONTEXT`, `DOCKER_CONFIG`, `DOCKER_TLS_VERIFY`, and
  `DOCKER_CERT_PATH` values when present.
- `_bounded_output()` requires the caller to pass its environment explicitly;
  it no longer constructs an alternate default.
- A focused test requires the exact projection and rejects ambient GitHub,
  AWS, and database credentials.

## Consequences

- All host-side Docker operations use the same declared environment builder.
- Adding an operator Docker control requires changing one owner and its exact
  contract test.
- The allowlisted Docker connection settings intentionally remain operator
  inputs; this decision does not establish whether the legacy Gateway service
  is deployed.
