# ADR 0381: one custom-training artifact manifest contract

**Status:** Accepted for the source candidate
**Date:** 2026-12-05

## Context

The trusted custom-training job emitted artifact IDs, paths, sizes and SHA-256
values, while the Modal backend independently validated the same manifest
shape and repeated its path grammar, size ceiling and ID derivation. This made
the producer and consumer's artifact contract drift independently possible.

## Decision

`custom_training_artifact_contract.py` owns the pure manifest contract:
artifact path grammar, path-derived identifier, per-artifact size ceiling,
manifest shape, item-count ceiling and duplicate-ID rejection. The job uses it
when emitting manifests; the backend uses the same validators before exposing
an artifact or accepting a result. Filesystem containment, regular-file checks,
checksum verification, range reads and boundary error handling remain with
their respective execution and provider owners.

## Consequences

The output producer and untrusted-result consumer share one structural
contract without merging their different filesystem trust boundaries. A
duplicate declaration now fails during manifest production rather than later
at result acceptance. The module is dependency-free and covered by Modal CI.
This source change is not a deployment or live-provider claim.
