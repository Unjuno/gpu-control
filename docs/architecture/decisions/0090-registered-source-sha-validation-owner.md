# ADR 0090: give registered source SHA validation one owner

## Status

Accepted for the PR #72 architecture refactoring batch.

## Context

The Orbitune Kaggle and ZeroGPU stagers both need to reject any source commit
other than the one registered in the generated workload registry. Template
rendering needs the same check before substituting a commit marker. Each path
previously carried its own copy of the format and registry-equality rule.

## Decision

`provider_runtime.orbitune_workload._require_registered_source_sha` is the
single validator for the registered Orbitune commit. Both stagers and source
identity rendering call it before using the supplied SHA. Checkout equality,
cleanliness, and package-content checks remain in the staging workflow because
they validate different facts than registry membership.

## Consequences

- One implementation owns the registered-commit comparison and input shape.
- Both provider staging paths fail with the same domain error before staging
  an unregistered source.
- Template-marker validation and checkout-integrity checks remain separate,
  preserving their distinct responsibilities.
- Provider resource IDs and runtime policies remain workload-specific.
