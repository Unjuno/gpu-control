# ADR 0196: Use one artifact-capacity environment parser

Status: accepted

## Context

`Settings.from_env()` and the independent capacity-monitor CLI each parsed the
artifact directory and minimum free-byte threshold. One path used `int()`
directly while the monitor separately converted malformed input into an alert.
Duplicated conversion could make application readiness and monitoring interpret
the same deployment file differently.

## Decision

`ArtifactCapacitySettings.from_environment()` in
`gpu_gateway/artifact_capacity_config.py` owns parsing both environment keys.
Gateway Settings and `check_artifact_capacity.py` pass an explicit mapping to
this function. The monitor maps parser failure to its existing stable
`invalid_minimum_free_bytes` alert; application validation remains owned by
`Settings.validate()` and the storage probe remains owned by the filesystem
and artifact modules.

## Consequences

- Defaults and integer conversion for the shared settings have one authority.
- The environment ownership test requires both setting names to be read only by
  `artifact_capacity_config.py`.
- The parser accepts an explicit mapping and does not read process-global
  environment state, so tests and callers remain deterministic.
- This does not verify installed host values or filesystem mounts.
