# ADR 0384: Keep the Kaggle quota parser contract single-owner

## Status

Accepted

## Context

`test_kaggle_quota.py` already owns the exact Kaggle CLI quota JSON parsing
contract, including conservative rounding and fail-closed ambiguous inputs.
The same parser examples were duplicated in `test_kaggle_backend.py`, where
they sat beside backend preparation, submission, reconciliation, and result
capture behavior.

## Decision

Keep parser input and output examples only in `test_kaggle_quota.py`. Keep
`test_kaggle_backend.py` responsible for the backend behavior that consumes
quota data, especially refusal to submit when quota is unknown or insufficient.

## Consequences

- A quota-format change has one parser test owner.
- Backend integration still verifies the safety effect of quota decisions.
- No runtime code, provider behavior, or test-suite assignment changes.
