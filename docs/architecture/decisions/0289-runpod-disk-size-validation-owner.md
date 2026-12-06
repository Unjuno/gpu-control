# ADR 0289: RunPod disk-size validation owner

**Status:** Accepted for the source candidate

## Context

The REST v1 payload builder, REST v2 payload builder, and shared lifecycle
adapter independently rejected booleans, non-integers, and values below one
for the same `disk_gb` setting. Each boundary has its own established error
type and message.

## Decision

`runpod_contracts.require_positive_disk_gb` owns the scalar disk-size rule.
All three boundaries delegate to it and provide their existing exception type
and message. REST-specific request fields and adapter lifecycle validation
remain at their existing boundaries.

## Consequences

The accepted disk-size domain is consistent across transport builders and the
shared adapter without changing observable errors or moving provider-specific
payload construction.
