# ADR 0086: call the RunPod timestamp codec directly

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

RunPod pricing, occupancy, and reconciliation code had local wrappers that only
passed constant field labels to the shared timestamp formatter. Some modules
also renamed the shared UTC validator through private aliases. These layers did
not encapsulate behavior and made call paths harder to trace.

## Decision

Call `runpod_time.format_utc` and `runpod_time.require_utc` directly at their
use sites and remove the local wrappers and aliases. Keep each provider
boundary's `_parse_utc` adapter because it translates shared codec failures
into distinct established error messages.

## Consequences

- Timestamp normalization has a direct call path to the canonical codec.
- Domain-specific parse errors and persisted timestamp strings remain stable.
- Fixed-field formatting no longer has a second wrapper vocabulary.
