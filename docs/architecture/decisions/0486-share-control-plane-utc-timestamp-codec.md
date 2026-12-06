# ADR 0486: Share the control-plane UTC timestamp codec

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** GitHub Project Checks comment timestamp validation.

## Context

The Project Checks runner parsed GitHub comment timestamps directly with
`datetime.fromisoformat` and a local `Z` rewrite. Python core and Gateway
already use `gpu_control.utc_timestamp` as the canonical parser. The local
copy was an unguarded exception to the repository-wide timestamp owner.

## Decision

Use `parse_utc_timestamp` for the live comment's `created_at` value and map its
bounded codec failure to the existing `invalid_comment_time` rejection. GitHub
comment times are UTC; naive and non-UTC offsets remain rejected. Extend the
architecture ownership test to include the Project Checks runner, and cover
malformed, naive, and non-UTC timestamps.

## Consequences

- The Python control plane has one timestamp parser/formatter implementation.
- The comment-validation error contract is unchanged.
- Future Project Checks timestamp parsing must use the shared codec.
