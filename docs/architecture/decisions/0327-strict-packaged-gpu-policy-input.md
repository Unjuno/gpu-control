# ADR 0327: Reject ambiguous and permissive packaged GPU policy inputs

## Status

Accepted

## Context

The packaged Python GPU policy is the authority for the standalone control
library's resource ceilings. `yaml.safe_load()` accepts duplicate keys by
silently keeping the last value, and Python treats booleans as integers. A
configuration such as `max_gpu_count: true` could therefore pass an integer
conversion, while an oversized policy could be read without an input bound.
These behaviors make the effective policy depend on YAML/parser conventions
rather than one explicit contract.

## Decision

`gpu_control.policy` remains the sole parser and validator for the packaged
GPU policy. It rejects duplicate or non-string mapping keys, requires integer
version `1`, bounds policy input to 256 KiB, and accepts resource counts,
runtime, and VRAM only as positive integers (excluding booleans). Cost values
must be finite positive numeric scalars; booleans and compound YAML values are
invalid. Duplicate keys are rejected after YAML merge expansion as well; a
merge that overrides an existing key is therefore invalid. Packaged and
user-selected files use the same bounded read and parse path.

## Consequences

- The exact parsed policy no longer depends on duplicate-key last-write wins.
- Boolean, float, missing, and non-positive resource limits fail closed.
- There is one implementation for packaged and user-supplied policy files.
- The public policy schema and valid version-1 configuration remain unchanged.
- Policy validation does not activate a provider or authorize execution.

## Validation

`tests/test_policy.py` covers duplicate/non-string keys, exact versioning,
duplicate keys created by YAML merges, bounded reads, strict integer resource
fields, boolean costs, and the existing valid-policy and resource-limit
contracts. An independent read-only review found no material issue; it noted
the merge behavior, which is now explicit and regression-tested.
