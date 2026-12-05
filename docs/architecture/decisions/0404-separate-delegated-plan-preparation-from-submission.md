# ADR 0404: Separate delegated plan preparation from provider submission

## Status

Accepted

## Context

`delegated_experiment_lifecycle.js` combined two externally distinct MCP
operations. Preparation calls the adapter to validate and pin a plan, then
persists the owner/idempotency binding in Sites D1. Submission later checks
that exact persisted plan, consumes owner-bound authorization, reserves the
provider's budget/lease, and calls the adapter. The plan is the shared contract,
but each operation has a different authority boundary and failure behavior.

## Decision

Move `prepareDelegatedExperiment` and its plan-validation/persistence logic to
`delegated_experiment_prepare.js`. Rename the remaining owner to
`delegated_experiment_submission.js` and keep exact-plan validation,
authorization, budget/lease claims and one provider submit attempt there.
`experiment_prepare_dispatch.js` and `experiment_tool_dispatch.js` import each
operation directly from its owner. Extend the Worker architecture check so
prepare cannot claim submission authority and submission cannot prepare a new
adapter plan. Existing-run status, cancellation and artifact reads remain in
`delegated_experiment_operations.js`.

## Consequences

- Plan creation and provider submission have explicit module ownership and
  separate dispatcher callsites.
- The shared D1 plan is still the exact binding between both operations.
- Provider-specific policy, authorization, budget, lease and response
  semantics remain unchanged.
- No database schema, public MCP schema, provider setting or admission gate
  changes.
- Historical ADR 0106 records the prior state and points to this successor.

Validation uses existing end-to-end Worker contract tests, architecture guards,
the complete Sites suite and build. No provider calls or live resources are
used.
