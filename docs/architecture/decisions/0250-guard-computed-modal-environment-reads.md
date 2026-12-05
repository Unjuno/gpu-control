# ADR 0250: guard computed Modal environment reads

## Status

Accepted for the A230 architecture batch.

## Context

`SETTING_OWNERS` and `_environment_reads()` account for statically named
environment reads, but profile projection code also indexes its `environ`
mapping with loop variables and parses settings through a helper that receives
a dynamic key. Those readers are safe only while they remain within the domain
owners whose key sets are separately checked.

## Decision

Add an AST contract that discovers nonliteral `environ[key]` and
`environ.get/pop/setdefault(key)` reads in top-level functions accepting an
`environ` parameter. Assert the exact current owner functions in
`map_training_configuration.py` and `custom_training_plan.py`. Keep static
setting ownership and projection-output checks as the authority for allowed
keys. Do not generalize this scanner into data-flow analysis of arbitrary
environment copies.

## Consequences

- New computed-key profile readers fail CI until their ownership is reviewed.
- The existing profile functions remain the only computed-read boundary, and
  their projected names remain checked against the static setting registry.
- Modal deployment resource declarations, such as Secret/Volume/Dict names,
  remain an independent A11 inventory task.
