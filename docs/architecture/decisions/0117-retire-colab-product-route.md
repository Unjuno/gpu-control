# ADR 0117: retire Colab from the product route

## Status

Accepted for the A234 architecture/product-scope batch.

## Context

The earlier A6 decision integrated Google's hosted Colab MCP behind the Sites
ledger. Product direction now selects four provider families: Modal, Kaggle,
Hugging Face Hub/ZeroGPU, and RunPod. Colab's account-level quota evidence,
runtime lifecycle, and remote-control constraints add a provider path that the
user no longer wants.

## Decision

Do not expose Colab as a new-execution provider. Retire provider selection,
MCP discovery, capabilities, prepare/submit/recovery, and OAuth routes. Preserve
owner-scoped reads for historical run/artifact records and already-applied
migrations. Do not revoke Google credentials or delete account resources as a
side effect of source retirement. PR #81 is the current Draft implementation
candidate; merge/deployment and external Google runtime/session inventory are
separate release facts.

## Consequences

- The active execution architecture has four provider families only.
- Old Colab runs remain historical data and cannot initiate new jobs.
- Source retirement does not prove deployed behavior or that external Google
  runtimes/sessions no longer exist.
