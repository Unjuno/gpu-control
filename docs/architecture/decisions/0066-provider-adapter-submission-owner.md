# ADR 0066: Give asynchronous provider submission one lifecycle owner

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The Modal/FastAPI adapter composed the HTTP boundary and Modal resources while
also owning the complete asynchronous submission state machine: durable claim,
worker spawn and execution, timeout classification, recovery of ambiguous
provider acceptance, and status/cancel observation. The state machine could
only be exercised through source inspection or by initializing Modal.

## Decision

`provider_adapter_submission.py` owns the asynchronous provider submission
lifecycle. `ProviderSubmissionLifecycle` receives the durable store, service
factory, Modal worker, mounted data volume, and clock through its constructor.
`provider_adapter.py` remains the composition root: it creates the lifecycle,
exposes the decorated worker, and delegates submit/status/result/cancel calls.

Keep claim identity bound to owner, provider and plan fingerprint. Preserve
one-use creation, terminal-versus-uncertain failure classification, the 125
second stale-claim/worker limits, journal commits, existing public envelopes,
and same-run reconciliation before retry or cancellation.

## Consequences

- Submission recovery and lifecycle transitions are unit-testable without
  constructing Modal objects or contacting providers.
- Modal persistence, worker invocation and volume durability remain explicit
  injected dependencies at the composition boundary.
- Existing Sites and provider wire formats remain unchanged.
- CI runs the focused lifecycle contract in both Python provider workflows.
