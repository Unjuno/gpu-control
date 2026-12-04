# ADR 0188: Reuse the control-plane text owner in capability and workload contracts

## Status

Accepted.

## Context

Capability evidence and workload requirements duplicated the same lexical
check for selected canonical strings: value must be a nonempty trimmed string
with no ASCII control characters or DEL. Runtime requirement tuples repeated
the same item-level rule in both models. Tuple shape, uniqueness, and public
domain error messages are separate parts of those contracts.

## Decision

Use `gpu_control.text_contract.require_control_text` for the shared lexical
rule. Keep tuple-type checks, uniqueness checks, field grouping, and existing
error messages in the capability/workload owners. Leave fields whose existing
accepted language differs unchanged, including supported OS and architecture
evidence lists.

## Consequences

- Capability evidence and workload requirements no longer implement their own
  ASCII control-character checks for the migrated fields.
- Existing domain-facing rejection messages and tuple semantics stay stable.
- The Python package-boundary test now guards both consumers against a local
  lexical reimplementation.
- No provider routing, selection, persistence, authorization, or execution
  policy is changed.
