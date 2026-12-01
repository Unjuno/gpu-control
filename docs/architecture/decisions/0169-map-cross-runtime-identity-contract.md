# ADR 0169: Define MAP identities once across Worker and Modal

**Status:** Accepted; source implemented  
**Date:** 2026-12-01

## Context

ADR 0062 centralized the Modal-side MAP app and function names, but the Worker
still embedded `gpu-control-map-training/train_map` in its plan. The corpus
volume cleanup then expanded the Modal-only owner to five resource names while
leaving the Worker authorization identity duplicated. A source-level owner
inside one runtime cannot guarantee that the other runtime submits the same
provider resource ID.

## Decision

`sites/gpu-control-sites/contracts/map-training-identity.json` is the single
source authority for MAP's app name, training function, checkpoint reader,
corpus volume, and checkpoint volume. The existing generator pattern emits
small Worker and Modal constants modules. Each runtime derives the training
provider resource ID from the shared app/function names. The regular Sites test
and build checks verify generated-file freshness; a cross-runtime contract test
compares both outputs and verifies that Worker plan construction consumes the
derived identity.

This contract is deliberately MAP-specific. The general provider registry
continues to describe registered workloads and does not own the owner-selected
MAP execution profile. Hosted Modal resource existence, configuration, and
data are outside this source contract.

## Consequences

- Changing a MAP resource identifier requires one contract edit and code
  generation rather than synchronized hand edits in two runtimes.
- A stale generated module fails the standard test and build paths.
- The existing app/function symbol checks remain useful for ensuring Modal
  exports the names declared by the contract.
- No deployment or provider state is inferred by these source-level checks.
