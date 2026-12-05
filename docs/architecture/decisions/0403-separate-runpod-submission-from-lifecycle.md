# ADR 0403: Separate RunPod submission from existing-run lifecycle

## Status

Accepted

## Context

`worker/runpod_lifecycle.js` combined the one-time exact-plan submission flow
with existing-run provider observation, cancellation, reconciliation, and
cleanup. The two operations have different callers and different state
transitions: submission consumes owner-bound authorization and reserves budget
before a single provider create attempt, while lifecycle operations reconcile
an existing D1 run and provider lease.

## Decision

Move `submitRunpodExperiment` and its submission-only helpers into
`worker/runpod_submission.js`. Keep `synchronizeRunpodExperiment` and its
existing-run lifecycle helpers in `worker/runpod_lifecycle.js`. The experiment
dispatcher imports each operation directly from its owner. Move the
`validRunpodApprovedPlan` test import to `runpod_plan.js` and remove the
unneeded re-export from the lifecycle module. Add an architecture guard for
the operation ownership and keep the shared lifecycle tests on their existing
test file and database fixture.

## Consequences

- Submission, authorization consumption, budget reservation, and provider
  creation can be reasoned about independently from existing-run reconciliation.
- Status, cancellation, and cleanup retain the same lifecycle module and
  shared entrypoint used by callers.
- No provider behavior, D1 schema, public response, admission setting, or cost
  policy changes; this is a source-only module-boundary change.
- The module dependency graph gains one module, with no compatibility facade
  or cycle.

Validation exercises the full RunPod lifecycle suite, Worker dependency and
ownership guards, Worker tests, and the exact PR head CI. No live RunPod
requests or paid resources are used.
