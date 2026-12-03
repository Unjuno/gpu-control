# ADR 0164: synchronize the Sites settings inventory with its owner guard

**Status:** Accepted for the source candidate

## Context

The Worker architecture guard already made statically named environment
settings single-owner and constrained dynamic account-evidence reads to a
small allowlist. The configuration ownership document separately listed those
settings for operators and reviewers, but there was no check preventing the
table from omitting a newly added setting or retaining a removed one.

## Decision

Extend the existing Worker architecture check to extract setting names from
the documented Sites Worker table and compare them with the static owner map
and dynamic account-evidence allowlist. Keep the architecture check as the
single executable validation path; do not introduce a second inventory file or
generator for this bounded cross-check.

## Consequences

Adding, removing, or renaming a Sites setting now requires updating the owner
guard and operator-facing inventory together. The check covers names only; it
does not validate hosted values, secret provisioning, provider state, or the
meaning of each setting's documentation.
