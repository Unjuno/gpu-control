# ADR 0355: Validate Gateway observation shape at its contract boundary

**Status:** Accepted  
**Date:** 2026-12-05

## Context

Gateway's `Observation` type declared `result` and `candidate_receipt` as
optional dictionaries and `artifacts` as a tuple. Runtime validation enforced
only the state vocabulary; `normalize_observation` separately validated the
artifact container. A malformed adapter value could therefore cross the
normalization boundary and fail later in result persistence or receipt
handling.

Provider runtimes have their own validation boundary, but Gateway also accepts
local and pluggable `Backend` implementations. Gateway cleanup uses legacy
internal values such as `complete`, whereas provider observations use public
cleanup claims such as `confirmed`; these meanings must remain separately
owned.

## Decision

Make the Gateway `Observation` constructor enforce all of its declared
container shapes: result is a dictionary or `None`, artifacts are a tuple,
and candidate receipt is a dictionary or `None`. Keep `normalize_observation`
as the one structural conversion boundary and let construction apply the
contract uniformly to native and provider-runtime values. Do not add cleanup
vocabulary parsing to this generic contract.

## Consequences

- Malformed backend observations fail at the stable Gateway contract boundary.
- Native `Observation` instances and normalized provider observations receive
  the same validation.
- Signature, artifact payload, cleanup, and provider-specific semantics remain
  owned by their existing modules.
- No provider or public response schema changes.
