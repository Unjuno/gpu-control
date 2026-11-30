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

`map_training_configuration.py` owns the MAP App name, training function name,
checkpoint reader function name and derived training provider resource ID.
The app declaration and backend lookups use those names, and the training job
validates the same provider resource ID. A focused source contract ties the
canonical identifiers to the Python functions exported by the Modal App.

## Consequences

- Renaming or relocating either function has one explicit provider identity
  owner and a regression check.
- The plan validator and dispatch backend cannot silently diverge on the
  training provider resource ID.
- Function symbols remain ordinary Python definitions because Modal derives
  remote function names from them; the test verifies those symbols against the
  canonical names rather than adding a dynamic alias layer.
- No Modal deployment or hosted app state is inferred from these source
  declarations.
