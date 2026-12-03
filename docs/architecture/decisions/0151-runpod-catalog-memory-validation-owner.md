# ADR 0151: RunPod catalog memory validation owner

**Status:** Accepted for the source candidate

## Context

The catalog selector and both pricing-evidence schemas validate the same
provider `memory` / `memory_gb` value as a non-boolean integer meeting a
minimum. The selector's minimum comes from the workload profile; persisted
pricing evidence requires a positive value. Each boundary has established
error text that must remain stable.

## Decision

`runpod_catalog_offer.require_memory_gb` owns this scalar type and minimum
check. The catalog selector and catalog/current pricing evidence call it with
their own minimum and error message. Availability and datacenter validation
remain separate.

## Consequences

Provider memory values are parsed by one implementation across catalog
selection and both pricing evidence schemas. Distinct profile thresholds,
evidence schemas, and caller-facing errors remain explicit at each boundary.
