# ADR 0329: Use one bounded YAML policy parser

## Status

Accepted

## Context

GPU resource limits, result collection limits, and paid-execution authorization
are separate policy domains, but their loaders had separate YAML parsing
implementations. The result and paid-execution loaders accepted duplicate
keys; the result and paid-execution version checks treated YAML `true` as
integer version `1`; and these policy files were read without a byte limit.
Maintaining those parsing rules independently makes security behavior drift
between the policy domains.

## Decision

`gpu_control.yaml_policy.load_yaml_policy_mapping()` is the single loader for
packaged and user-selected YAML policy mappings. It uses safe loading, caps
reads at 256 KiB before decoding, requires valid UTF-8, rejects non-string and
duplicate mapping keys (including duplicates after merge expansion), and
returns a mapping. GPU, result, and paid-execution modules retain ownership of
their domain schema, version, and semantic validation.

## Consequences

- All three policy domains share one parser and byte/duplicate-key contract.
- Domain exceptions remain owned by their respective policy modules.
- Each domain keeps its own schema and validation rules; the shared parser does
  not combine distinct policy meanings.
- Valid packaged policy contents are unchanged.

## Validation

Policy loader tests cover duplicate keys and exact version values; GPU policy
tests also cover byte bounds, invalid UTF-8, non-string keys, and YAML merge
collisions. `tests/test_policy_resource_sync.py` guards the shared parser owner.
