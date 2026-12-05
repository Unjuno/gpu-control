# ADR 0412: One candidate-success observation contract

## Status

Accepted

## Context

The Kaggle and Hugging Face provider backends independently checked whether a
candidate-bound provider observation proved success. Both compared provider,
source commit, GPU usage, and exit code, but each rejected only `running`;
`failed` or `cancelled` observations could pass if their result object carried
success-shaped claims. Kaggle additionally requires a checksum string, while
Hugging Face has its own immutable artifact-parameter validation.

## Decision

`provider_runtime.contracts.is_successful_candidate_observation` owns the
common success condition: the observation is a provider-runtime `Observation`
in state `succeeded`, its result is an object for the expected provider and
source commit, `gpu_used` is exactly `true`, and `exit_code` is exactly the
integer zero (not a boolean). Kaggle retains its additional checksum-string
requirement. Hugging Face retains its existing Space identity, allowlist,
revision, and artifact-parameter checks.

Shared tests cover the common valid and invalid claims, and backend tests run
the same lifecycle states through both providers while preserving the
provider-specific checksum difference.

## Consequences

- Failed, cancelled, or running observations cannot satisfy candidate-success
  verification based on result-field claims alone.
- Provider-specific identity, artifact, and receipt logic remains at its
  existing owner.
- The two backends use one implementation for their shared success predicate.
- No public result schema, persisted state, provider API, or execution setting
  changes.
