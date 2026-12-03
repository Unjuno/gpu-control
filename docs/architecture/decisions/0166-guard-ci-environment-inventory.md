# ADR 0166: guard the CI environment inventory against workflow drift

**Status:** Accepted for the source candidate

## Context

The source configuration ledger lists CI-only settings and built-in token
scopes separately from hosted runtime configuration. Without an executable
comparison, a new workflow/job/step environment variable could be added while
the inventory remains stale. Some CI container values are injected directly
with `docker run -e` and do not appear in a GitHub Actions `env` mapping.

## Decision

Extend the existing workflow-security tests to collect declared `env` names,
built-in token references, and explicit Docker `-e` names across tracked
workflow YAML, then require exact equality with the CI environment inventory
table. Keep the workflows as the source of truth and avoid another generated
configuration file.

## Consequences

Environment additions and removals must update the operator-facing CI
inventory. The contract covers names and scope presence, not whether a hosted
secret exists, what it contains, or the runtime behavior of the value.
