# ADR 0059: Keep adapter profile projections with their domain owners

**Status:** Accepted  
**Date:** 2026-11-30

## Context

The Modal `provider_adapter_api` function receives MAP and owner-selected
profile values through its function environment. `provider_adapter.py` repeated
the names of both profiles' settings even though separate domain modules own
their parsing and validation. Adding a field required changing both its domain
owner and the adapter composition site, creating avoidable configuration drift.

## Decision

`map_training_configuration.py` owns the MAP adapter environment projection;
`custom_training_plan.py` owns the owner-selected profile projection. The
adapter composes the two domain-owned results. Keep provider credentials in
Modal Secret attachments and keep per-run sandbox environment construction at
the sandbox boundary.

The Modal ownership test compares each projection's exact key set to its
declared reader inventory and checks that `provider_adapter.py` composes both
projections for the adapter function.

## Consequences

- Profile key additions have a single domain owner and the adapter cannot
  silently omit a newly declared field.
- The adapter composition no longer duplicates the cross-domain environment
  key list.
- Dynamic Kaggle subprocess allowlists and deployment-resource provisioning
  remain separate architecture inventory work.
