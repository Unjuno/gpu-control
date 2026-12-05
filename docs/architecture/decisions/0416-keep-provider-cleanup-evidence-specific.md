# ADR 0416: Keep provider cleanup evidence provider-specific

## Status

Accepted

## Context

The D1 `runs.cleanup_receipt_json` column stores evidence with different
provenance and meaning:

- `worker/runpod_cleanup_receipt.js` creates and validates RunPod job and
  pre-submit termination variants used to resume account-lease transitions.
- `worker/modal_cpu_lifecycle.js` records that a named Modal CPU Sandbox is
  absent after its bounded lifetime and recovery grace period.
- `worker/execution_origin.js` reads the legacy local Runner receipt shape only
  to classify historical runs as `retired_local_runner`; it is not the
  RunPod receipt validator or a general cleanup-recovery path.
- Modal GPU, Kaggle, and Hugging Face adapter paths report cleanup through
  provider observations; their normalized `cleanup_state` is not a RunPod
  receipt.
- Owner-selected training stores a cleanup confirmation timestamp alongside
  provider observations. It is a ledger fact, not a provider receipt.
- The retained Python Gateway has its own `complete` cleanup vocabulary.

The shared column name can suggest a common JSON schema, although these values
do not prove the same claim. RunPod evidence can authorize account-lease
release; Modal CPU absence relies on a bounded runtime plus elapsed grace; a
provider observation or training timestamp has its own verification path.

## Decision

Keep `cleanup_state` as the shared lifecycle projection where the generated
provider contract applies. Keep cleanup evidence payloads owned and validated
by the provider-specific producer and recovery path. In particular,
`runpod_cleanup_receipt.js` is a RunPod-only contract and must not become a
generic receipt parser.

Do not add a cross-provider receipt envelope or rewrite historical D1 values
until two providers make the same evidence claim and share the same trust,
binding, and recovery semantics. Adding a provider requires its own exact
receipt variants, identity binding, replay behavior, and cleanup-release tests.

## Consequences

- A common `cleanup_state` does not imply common proof of resource release.
- The D1 column name remains a storage compatibility detail, not a schema
  contract for every provider.
- Historical RunPod and Modal CPU evidence remains readable in its existing
  provider-owned path; no migration or rewrite is required.
- The historical Runner receipt remains readable for origin classification,
  without promoting that compatibility read into cleanup proof.
- Worker architecture checks keep the RunPod receipt owner limited to the
  RunPod lifecycle, submission, terminal-lease, and cancellation consumers.
