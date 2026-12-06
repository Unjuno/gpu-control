# ADR 0489: Isolate Project Checks command admission

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** owner-authored GitHub issue command admission.

## Context

The Project Checks runner contained parsing of `/gpu check`, immutable request
binding, main-branch and single-attempt guards, owner identity checks, control
issue validation, and live revalidation of the original comment. These rules
define one admission boundary: whether a GitHub event is a current owner
request for a registered source check.

## Decision

Move request parsing, event validation, and live comment revalidation to
`project_control.command`. Keep transport and JSON decoding delegated to their
existing owners. The runner composes command admission with source staging,
trusted container execution, and reporting. Expand architecture and environment
inventory tests to track the new owner without retaining runner aliases.

## Consequences

- Owner, event, retry, immutable request, and freshness rules have one
  discoverable policy owner.
- The runner no longer mixes admission policy with execution orchestration.
- Workflow environment inventory remains tied to both the command validator
  and entrypoint that reads runtime variables.
- Existing rejection codes and no-retry behavior are preserved.
