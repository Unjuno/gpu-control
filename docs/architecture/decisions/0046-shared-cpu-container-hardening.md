# ADR 0046: Share the repository-owned CPU container hardening policy

**Status:** Accepted
**Date:** 2026-11-30

## Context

The Legacy Gateway local CPU backend and the owner-account Project CI runner
had byte-identical `container_hardening_args()` helpers. Both enforced
network-disabled, read-only-root, dropped-capability, non-privileged CPU
containers with the same user and resource limits. Keeping copies in host
packages let the security baseline drift independently.

## Decision

Make `src/gpu_control/container_runtime.py` the sole implementation and have
both host lanes import it. The Gateway already depends on `gpu-control`; the
Project runner adds the repository `src` directory to its import path because
its workflow invokes the script directly without installing the package.
Remove the two duplicate host modules. Keep the exact Docker arguments and
separate lane-specific container lifecycle, environment, image, and admission
policies unchanged.

## Consequences

- Both repository-owned CPU lanes consume one auditable hardening baseline.
- The shared core gains no dependency on either host application.
- A package-boundary regression test rejects duplicate helper definitions and
  requires both callers to import the canonical owner.
- This consolidation does not claim to unify the separate trusted-container
  CI fixture policy or generic external workload execution.
