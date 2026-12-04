# ADR 0076: Give RunPod cleanup receipt construction one owner

## Status

Accepted

## Context

RunPod cleanup receipts are persisted in the owner run row and hashed into the
provider-account lease journal. Their provider identity, job identity, reason
or terminal status, and observation time were assembled independently in the
RunPod lifecycle and general local-run cancellation path. Several pre-submit
branches omitted `provider_managed`, and the same no-job cancellation receipt
was repeated in both paths. Receipt meaning is provider-specific; it should
not be forced into Modal or Colab cleanup semantics.

## Decision

`worker/runpod_cleanup_receipt.js` owns construction of the three supported
RunPod receipt variants: a no-job termination, a termination for a known job,
and a provider-managed terminal status. It validates timestamps, job IDs, and
the variant-specific reason/status before producing the existing persisted
field shape. All newly constructed RunPod receipts consistently include
`provider_managed: true`. Existing persisted receipts remain readable by the
RunPod recovery path.

## Consequences

- RunPod lifecycle and cancellation paths cannot invent separate receipt
  layouts for the same outcome.
- No migration or rewrite of existing D1 receipt rows is performed.
- This establishes a RunPod receipt owner, not a cross-provider cleanup
  receipt schema; Modal, Colab, and D1 cleanup claims retain their distinct
  evidence meanings.
