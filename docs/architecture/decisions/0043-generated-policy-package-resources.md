# ADR 0043: Generate package policy resources from normative policy files

**Status:** Accepted
**Date:** 2026-11-30

## Context

The repository owns human-reviewed policies under `policies/`, while the
installable `gpu_control` wheel needs packaged defaults under
`src/gpu_control/`. The repository and package copies were manually maintained
and only compared semantically by their domain tests. The edit authority and
the mechanics for refreshing runtime resources were therefore implicit.

## Decision

- `policies/gpu-policy.yaml` is the normative source for GPU request limits;
  `src/gpu_control/default_policy.yaml` is its generated installable copy.
- `policies/result-policy.yaml` is the normative source for result and artifact
  handling limits; `src/gpu_control/default_result_policy.yaml` is its generated
  installable copy.
- `policies/paid-execution-policy.yaml` is the normative source for paid
  execution identity/security; `src/gpu_control/default_paid_execution_policy.yaml`
  is its generated installable copy.
- `scripts/sync_policy_resources.py` is the only synchronization command.
  `--check` fails on any byte drift without writing files.
- Root tests verify current freshness and exercise synchronization against a
  disposable temporary tree. Existing domain tests continue checking parsed
  behavior. All three policy schemas remain separate because they govern
  different concepts.

## Consequences

- Policy edits have one documented source and a deterministic package-copy
  update path.
- CI reports stale package resources before release or package use.
- The package copies remain tracked so source checkouts and built wheels both
  have the runtime defaults required by `importlib.resources`.
