# ADR 0129: package the generated workload registry with Gateway provider runtime

- **Status:** Implemented in PR #72 candidate
- **Date:** 2026-12-01
- **Decision owners:** Gateway maintainers

## Context

The canonical Sites/Modal provider runtime's Orbitune module imports
`workload_registry.py` as a top-level sibling module. The Gateway API and
worker Dockerfiles copied the `provider_runtime/` directory but not that
generated registry module. Running the import in a staged image layout
reproduced `ModuleNotFoundError: No module named 'workload_registry'`.

The registry data is generated from the repository's workload registry JSON.
Copying a separately authored registry would create another source of truth.

## Decision

Both Gateway Dockerfiles copy
`sites/gpu-control-sites/modal/workload_registry.py` to the Gateway image
working directory, where the absolute sibling import resolves. Keep the
registry source in `sites/gpu-control-sites/workloads/registry.json` and keep
the generated Python file as the only Gateway runtime registry artifact.

Add a regression test that checks both Docker recipes and imports the
Orbitune compatibility entry point from a temporary directory containing only
the image's relevant package layout.

## Consequences

- Gateway API and worker images can import the shared Orbitune runtime.
- The Sites registry remains the single source of workload IDs and immutable
  source pins.
- This fixes packaging only; it does not enable provider admission or start an
  experiment.

## Evidence

Before the fix, a staged Gateway image layout failed to import with
`ModuleNotFoundError`. After the fix, the image-layout import regression and
deployment-unit tests pass (19); the Gateway suite passes (607 passed, 26
skipped); package-boundary/acyclic-import checks pass (29); and
`git diff --check` passes.
