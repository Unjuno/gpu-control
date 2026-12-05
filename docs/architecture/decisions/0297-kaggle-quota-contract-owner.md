# ADR 0297: give Kaggle quota parsing a provider-contract owner

**Status:** Accepted for the source candidate

## Context

`free_provider_inventory` imported `_remaining_gpu_seconds` from the Kaggle
execution backend. This made read-only capability inventory depend on a
private function in the execution module, which also owned staging, provider
submission, reconciliation, result capture, and cleanup.

## Decision

Move the pure, fail-closed parsing of reviewed Kaggle CLI quota JSON shapes to
`provider_runtime/kaggle_quota.py`. The execution backend and Gateway
capability inventory both use its named `remaining_gpu_seconds` interface.
Keep quota admission behavior and accepted/unknown payload semantics intact.

## Consequences

Quota-format policy has one provider-runtime owner. Inventory no longer
imports the provider execution module, and tests exercise the quota contract
independently from job staging/submission. The new module is included in the
Modal adapter package and both Gateway and adapter CI contracts.
