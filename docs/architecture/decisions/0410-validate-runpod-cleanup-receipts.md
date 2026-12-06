# ADR 0410: Validate persisted RunPod cleanup receipt variants

## Status

Accepted

## Context

ADR 0076 made `runpod_cleanup_receipt.js` the owner of the three RunPod cleanup
receipt constructors. The terminal lease recovery path later parsed persisted
JSON but checked only the provider name before using fields such as
`termination` and `serverless_job_id` to resume lease transitions. This left
the persisted read boundary weaker than the construction boundary.

Receipts created before ADR 0076 can omit `provider_managed`; those owner-run
records must remain readable without rewriting D1 history.

## Decision

The RunPod cleanup receipt module owns validation of the same three receipt
variants it constructs: no-job termination, known-job termination, and
provider-managed terminal status. Validation checks the exact variant field
set, provider identity, job-ID/null relationship, allowed terminal reason or
status, and nonnegative safe-integer observation time. Historical no-job
termination receipts may omit `provider_managed`; any present value must be
`true`. Receipts for a known job or provider-managed terminal status require
`provider_managed: true`.

RunPod terminal lease recovery validates the parsed receipt before using it to
resume or release an account lease. The receipt's job ID must match both the
owner run and account lease; the internal `unknown-<run_id>` lease marker is
accepted only with the matching ambiguous-submit TTL receipt. An invalid or
mismatched receipt is treated as missing cleanup evidence. No database
migration or receipt rewrite is performed.

## Consequences

- Construction and recovery share one RunPod receipt contract.
- Historical receipts with the known legacy omission remain readable.
- Unknown fields and mixed receipt variants cannot authorize lease recovery.
- A structurally valid receipt for another job cannot release this run's lease.
- This contract remains RunPod-specific; other providers' cleanup evidence
  retains its own meaning and owner.
