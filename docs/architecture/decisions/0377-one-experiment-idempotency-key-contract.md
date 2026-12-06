# ADR 0377: Share ordinary experiment idempotency-key syntax

## Status

Accepted

## Context

Standard, registered, ZeroGPU, Gateway, and RunPod prepare validation repeated
the same 8–128 character idempotency key grammar. The public MCP schema also
specified the accepted alphabet and bounds separately, allowing the agent's
advertised input contract to drift from runtime acceptance.

## Decision

`worker/idempotency_key_contract.js` owns the ordinary prepare key pattern and
predicate. Runtime validators and the MCP schema consume the same contract.
Owner-training prepare keeps its narrower 16–128 alphanumeric/underscore/
hyphen contract because it is a distinct persisted operation identity.

## Consequences

- Ordinary prepare schemas and runtime validators accept the same keys.
- A source guard prevents duplicate grammar literals and schema drift.
- No idempotency storage, retry, or ownership behavior changes.
