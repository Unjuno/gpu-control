# ADR 0062: Give the MAP Modal provider identity one owner

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The MAP Modal App name was repeated by the app declaration and backend lookup.
The training function name also appeared in backend lookup and plan validation;
the checkpoint reader name appeared in two backend lookups. A rename could
therefore disconnect the declared functions from dispatch or make the
provider resource ID inconsistent with the function the backend calls.

## Decision

`contracts/map-training-identity.json` is the source authority for MAP Modal
App, function, and volume names. The generator emits Worker and Modal modules
from that contract. Modal derives the provider resource ID from the generated
App and training function names; Worker plans derive the same ID from their
generated names. This keeps the cross-runtime execution authorization identity
in sync without making the general provider workload registry own MAP's
owner-selected training profile.

## Consequences

- Renaming either function or resource requires changing one contract and
  regenerating both runtimes; the freshness test and identity test reject drift.
- The Worker plan, plan validator, and Modal dispatch backend cannot silently
  diverge on the training provider resource ID.
- Function symbols remain ordinary Python definitions because Modal derives
  remote function names from them; the test verifies those symbols against the
  canonical names rather than adding a dynamic alias layer.
- No Modal deployment or hosted app state is inferred from these source
  declarations.
