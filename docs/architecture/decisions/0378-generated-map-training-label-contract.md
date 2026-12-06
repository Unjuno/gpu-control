# ADR 0378: Generate the MAP training label contract cross-runtime

## Status

Accepted

## Context

MAP `dataset` and `run_name` were validated by duplicate JavaScript regular
expressions in the MCP schema and two Sites runtime paths, plus a separate
Python `re.fullmatch` expression in the Modal job. This allowed the control
plane to accept a value the GPU runtime rejected. JavaScript `$` also matches
before a final line terminator, unlike Python `fullmatch`.

## Decision

`contracts/map-training-label.json` owns the shared label body pattern. The
generator emits a Worker exact-end validator and MCP schema pattern, plus a
Modal Python `fullmatch` helper. Existing domain checks remain local, including
MAP-only field availability, step bounds, and dataset filesystem containment.

## Consequences

- Worker preparation and Modal execution share one generated lexical rule.
- Both runtimes reject trailing line terminators consistently.
- Build freshness and tests cover generated outputs and the provider image
  packaging boundary.
- No training plan fields, accepted ordinary labels, or external APIs change.
