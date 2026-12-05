# ADR 0350: Reject conflicting cleanup claims within one provider response

## Status

Accepted

## Context

The delegated provider response supports cleanup state in three envelope
locations: the machine state, its nested result, and the top-level result.
`run_output_policy.js` projected disagreement as `unknown`, so output access
failed closed, but `provider_adapter_run_store.js` validated each location
independently and could persist one response containing contradictory claims.
This made the durable provider record less trustworthy than the read model.

Conflicts between observations from different polls are a separate lifecycle
case: the store must preserve monotonic persisted evidence rather than reject
an otherwise valid later observation.

## Decision

`run_output_policy.js` owns extraction and validation of all cleanup claims in
one response. The provider adapter run store calls that validator before
persisting any state. Invalid values and disagreements within the same
response fail with `GATEWAY_DELEGATION_INVALID_RESPONSE`. Read-side projection
continues to treat conflicting historical records as `unknown`; cross-poll
cleanup rank and monotonic merge behavior remain unchanged.

## Consequences

- New contradictory provider responses cannot become durable observations.
- One shared implementation validates outer, nested, and top-level cleanup
  fields against the generated cleanup vocabulary.
- Existing historical records and across-poll recovery semantics remain
  readable and fail closed where needed.
- The Worker architecture guard protects the persistence call boundary.
