# ADR 0294: run remaining offline Gateway contracts in CI

**Status:** Accepted for the source candidate

## Context

After adding backup contracts to CI, a source-to-workflow comparison still
found offline Gateway unit and contract modules that were not selected by any
Gateway job. These covered auth boundaries, config validation, protocol input,
provider account scope, recovery supervision, and deployment/package
contracts. The Docker-backed and credential-dependent integration modules
have environment requirements that the ordinary Gateway contract job does
not provide.

## Decision

Add the remaining locally verified, offline Gateway contract modules to the
Gateway API contract job. Include the PostgreSQL OAuth concurrency and
rollback module in the PostgreSQL-backed job, where its dedicated database is
available. Keep opt-in Docker/provider integration tests in their dedicated
or explicitly configured environments.

## Consequences

Changes to these contracts are exercised in pull-request CI without changing
runtime code, external interfaces, or provider resources. Environment-bound
PostgreSQL tests run against the job's disposable database; opt-in integration
tests remain visibly separate from the default offline contract suite.
