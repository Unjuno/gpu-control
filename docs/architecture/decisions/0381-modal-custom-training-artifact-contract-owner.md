# ADR 0381: one custom-training output manifest contract

**Status:** Accepted for the source candidate
**Date:** 2026-12-05

## Context

The trusted custom-training job emitted metrics and artifact manifests, while
the Modal backend independently validated those shapes. Artifact path grammar,
size ceilings and ID derivation were repeated, as were metric key/value rules,
item-count limits and manifest bounds. This made producer and consumer output
contracts drift independently possible.

## Decision

`custom_training_output_contract.py` owns pure metric and artifact manifest
rules: metric key/value syntax, finite numeric values, item and byte bounds,
artifact path grammar, path-derived identifier, artifact size/count ceilings,
manifest shapes and duplicate-ID rejection. The job uses it when emitting
manifests; the backend uses the same validators before accepting results or
exposing artifacts. Filesystem containment, regular-file checks, checksum
verification, range reads, raw metrics JSON parsing and boundary errors remain
with their respective execution and provider owners.

## Consequences

The output producer and untrusted-result consumer share one structural
contract without merging their different filesystem trust boundaries. A
duplicate artifact declaration fails during production rather than later at
result acceptance. The module is dependency-free and covered by Modal CI. This
source change is not a deployment or live-provider claim.
