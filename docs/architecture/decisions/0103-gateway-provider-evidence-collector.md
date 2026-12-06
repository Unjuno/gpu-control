# ADR 0103: give Gateway provider observations a collector owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The Gateway `Worker` both schedules and recovers experiments and directly
imported the RunPod inventory client, free-provider inventory logic, and the
Kaggle and Hugging Face adapters to publish capability observations while
idle. Those read-only provider observations have separate polling intervals,
signing rules, and supervisor restrictions from experiment execution.

## Decision

`ProviderEvidenceCollector` owns RunPod, Kaggle, and Hugging Face observation
polling, signed observation persistence, and per-provider polling timestamps.
`Worker` constructs one collector using the same `Store`, `Settings`, clock,
and worker role, then asks it to collect due observations only when the queue
is idle. The collector refuses to publish from the recovery supervisor role.
Provider-specific imports remain inside the collector's module.

## Consequences

- Worker scheduling and experiment lifecycle code no longer imports the
  provider observation adapters.
- Observation signing and polling state have one owner, distinct from job
  submission/recovery state.
- The existing cadence, provider enablement, evidence signing, and read-only
  behavior remain covered by tests.
- The runtime graph gains one module and remains acyclic; package-boundary
  checks prevent provider observation adapters returning to `worker.py`.
