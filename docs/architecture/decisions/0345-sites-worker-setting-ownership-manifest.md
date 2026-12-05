# ADR 0345: Make Sites Worker setting ownership declarative

## Status

Accepted

## Context

The Worker architecture check enforced one owner for every statically named
environment binding, but the complete setting map lived inline in the check
script. The same setting names were also listed in the architecture inventory.
This coupled the contract data to the scanner implementation and left no
machine-readable source for other checks or repository tooling.

## Decision

`sites/gpu-control-sites/contracts/worker-environment-ownership.json` is the
authority mapping statically named Worker settings to their reader modules.
The architecture check loads the manifest, validates its shape, and compares
the exact static readers with the declared owners. It continues to verify the
architecture inventory against the manifest and the existing bounded
allowlist for computed Modal account-evidence reads. Injected D1/R2 resources
remain capabilities, not scalar settings.

The contract records source ownership only; it does not prove effective hosted
values or external deployment state. The architecture inventory explains
defaults and validation but does not define another owner map.

## Consequences

- A setting's source owner is declared once and checked against runtime reads.
- The docs cannot silently add or omit Worker setting names.
- No runtime behavior, hosted configuration, credential, or deployment
  changes.
