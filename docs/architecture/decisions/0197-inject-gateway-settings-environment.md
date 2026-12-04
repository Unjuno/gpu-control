# ADR 0197: Parse Gateway settings from an explicit environment snapshot

Status: accepted

## Context

`Settings.from_env()` combined process-global environment access with parsing,
normalization, and validation of all Gateway settings. That made the canonical
settings parser depend on mutable global state and forced tests to mutate the
process environment to express parser inputs. Artifact-capacity settings
already established the clearer boundary: a thin environment entry point
passes an explicit mapping to a deterministic parser.

## Decision

`Settings.from_environment(environment)` owns Gateway environment parsing and
validation. It accepts a read-only-by-convention `Mapping[str, str]` snapshot
and does not access `os.environ`. `Settings.from_env()` remains the process
entry point and delegates once with `os.environ`, preserving existing callers.

## Consequences

- Parsing and validation can be exercised with an isolated input mapping,
  without changing process-global state.
- Process environment access remains at the outer configuration boundary.
- Existing `Settings.from_env()` call sites and environment semantics remain
  unchanged.
- This does not establish which values are installed on a host or hosted
  platform.
