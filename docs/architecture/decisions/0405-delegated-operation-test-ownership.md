# ADR 0405: Align delegated integration tests with operation ownership

## Status

Accepted

## Context

ADR 0404 separated adapter-backed delegated plan preparation and provider
submission from existing-run operations. The integration suite remained in one
531-line `delegated_experiment_lifecycle.integration.test.js` file, combining
existing-run status/result/cancel behavior, explicit reconciliation, and a
prepare-submit-recovery journey. That file boundary obscured the production
ownership change and made it harder to select a focused suite during parallel
work.

## Decision

Organize the existing integration cases by the operation boundary they verify:

- `delegated_experiment_operations.integration.test.js` owns existing-run
  status/result/cancel routing and provider observation behavior.
- `delegated_experiment_reconciliation.integration.test.js` owns explicit
  reconciliation entrypoint behavior.
- `delegated_experiment_submission.integration.test.js` owns the complete
  prepare-submit-response-loss-recovery journey.

Use the existing `worker/*.test.js` discovery in `npm test`; do not add a
second explicit test manifest or a generic fixture framework. Keep the shared
Worker fixture and the test-specific provider plan fixture as their existing
owners. Preserve all assertions, including historical Colab reads and
idempotent retry behavior.

## Consequences

- Contributors can run the relevant operation suite without scanning a
  mixed-lifecycle file.
- Test ownership mirrors the production module/dispatcher boundaries from
  ADR 0404 while the end-to-end test still verifies their integration.
- Runtime behavior, MCP schemas, database state, and provider policy do not
  change.
- The three files remain automatically covered by the existing Sites test
  command and CI workflow.
