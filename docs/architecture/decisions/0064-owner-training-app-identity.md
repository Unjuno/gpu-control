# ADR 0064: Derive the owner-training adapter App from its resource ID

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The fixed owner-training provider resource ID was checked in
`custom_training_plan.py`, while `provider_adapter.py` repeated its App-name
prefix for Modal registration and Sandbox recovery. A rename could make plan
validation disagree with the Modal App where the run is created and recovered.

## Decision

`custom_training_plan.py` owns
`OWNER_TRAINING_PROVIDER_RESOURCE_ID`. The adapter derives its App name from
the prefix before `/`, then uses that name for the Modal App and Sandbox
lookups. A regression contract checks the canonical ID, derivation, and both
consumers.

## Consequences

- Plan validation, Modal registration and Sandbox recovery share one App
  identity source.
- Owner-training route changes require changing one provider identity value.
- The source declaration does not establish that the Modal App exists in the
  account.
