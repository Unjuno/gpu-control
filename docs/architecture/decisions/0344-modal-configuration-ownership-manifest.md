# ADR 0344: Give Modal configuration ownership one declarative source

## Status

Accepted

## Context

ADR 0324 assigned Modal environment-read and process-environment-handoff
ownership maps to `test_configuration_ownership.py`. The map was data embedded
in a test module, but both that suite and the provider-adapter packaging suite
needed it, and the architecture inventory separately documented the setting
names. This made the test module an accidental data authority and left the
ownership contract difficult for other repository tooling to consume.

## Decision

`sites/gpu-control-sites/contracts/modal-environment-ownership.json` is the
declarative authority for statically named Modal runtime setting readers and
whole-process-environment handoffs. `test_configuration_support.py` loads that
contract and owns the AST discovery implementation. Configuration-ownership
and adapter-packaging tests consume the same loaded map. Tests validate the
manifest shape, exact runtime readers, documented setting names, and allowed
process-environment handoff call sites.

The JSON contract records source ownership only. It does not claim that a
setting is present in a hosted deployment or that a credential is valid. The
architecture document remains explanatory; it does not define a second owner
map. This decision supersedes only the map-placement choice in ADR 0324; the
shared AST scanner and separate resource-ownership tests remain in force.

## Consequences

- Both test suites and repository automation read one explicit owner map.
- Adding a setting or handoff updates the contract, while exact source-reader
  tests reject missing, extra, or misplaced reads.
- No runtime configuration, secret, provider behavior, or deployment changes.
