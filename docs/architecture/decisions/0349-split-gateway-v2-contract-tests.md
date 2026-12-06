# ADR 0349: Give Gateway plan and result v2 contracts separate test owners

## Status

Accepted

## Context

`gateway/tests/test_contracts_v2.py` tested two independently consumable public
contracts: persisted execution plans and provider results. Both depend on the
same representative plan/result pair, but their validation, identity, and
compatibility cases have different owners. The combined module made focused
contract work run through one mixed suite and left shared builders embedded in
that suite.

## Decision

`test_plan_contracts_v2.py` owns plan identity, selection binding, canonical
fingerprints, legacy-plan compatibility, and plan cost validation.
`test_result_contracts_v2.py` owns result identity, shared fixed-width vectors,
provider/image binding, GPU success evidence, result cost validation, metrics,
and strict result fields. `contracts_v2_fixtures.py` is the one test-only owner
of the representative plan and result builders. The provider-runtime CI
manifest assigns both suites exactly once.

## Consequences

- Plan and result contract changes can be tested through a focused owner.
- Test builders stay shared, avoiding subtly different baseline records.
- Cost invariants remain tested for both persisted plan and result fields.
- Production schemas, serialization, migrations, and external behavior are
  unchanged.
