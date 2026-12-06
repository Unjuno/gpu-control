# ADR 0487: Isolate Project Checks GitHub transport

- **Status:** accepted in source; exact-head CI pending.
- **Date:** 2026-12-06
- **Scope:** fixed-origin GitHub API and input JSON boundaries for Project Checks.

## Context

The Project Checks runner combined event and execution orchestration with a
fixed-origin GitHub API client, redirect rejection, response-size bounds, and
JSON error normalization. Those transport and decoding rules are security
boundaries with reuse inside the same workflow.

## Decision

Make `project_control.github_api` the sole owner of the fixed-origin bounded
HTTP transport and redirect rejection. Make `project_control.input_json` the
sole owner of Project Checks JSON decoding and stable rejection-code mapping.
The runner imports these operations and retains event, source, execution, and
publication orchestration. Add an AST ownership test and migrate tests to the
new owners rather than preserving runner aliases.

## Consequences

- External HTTP policy is discoverable and changeable at one boundary.
- JSON parsing has one Project Checks error-normalization owner.
- The runner is thinner without adding compatibility aliases.
- Exact API origin, redirect behavior, response bound, and public error codes
  are preserved.
