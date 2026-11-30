# ADR 0067: Fix the owner-training wheel-download environment

**Status:** accepted  
**Date:** 2026-11-30

## Context

`custom_training_dependencies.download_locked_wheels()` invokes pip to fetch
binary wheels whose hashes are pinned by the owner-selected training lockfile.
The subprocess environment was almost fully explicit, but its `PATH` was read
from the surrounding Modal process. That ambient dependency was absent from
the business/runtime configuration inventory and could vary across deploys.

The Kaggle CLI has a different contract: it intentionally forwards selected
host process settings through an allowlist. The two subprocess boundaries must
not be merged just because they both use `PATH`.

## Decision

The owner-selected wheel-download process receives exactly the fixed
environment constructed by `download_locked_wheels()`. Its `PATH` is
`/usr/local/bin:/usr/bin:/bin`; pip configuration, cache, user-site, home,
input, and locale settings remain explicit. The process never copies the
ambient Modal environment.

`test_custom_training_dependencies.py` asserts the full key/value set with an
ambient PATH override and a dummy credential present. The test runs in both
Python provider CI workflows. The Modal environment ownership registry no
longer assigns this fixed process `PATH` as a deployment setting; Kaggle's
allowlisted PATH ownership remains unchanged.

## Consequences

- Wheel download behavior is deterministic across Modal deployment PATHs and
  cannot accidentally inherit unrelated environment values.
- The fixed path is a subprocess policy, not a provider or deployment setting.
- Other child-process environments retain their distinct owners and contracts.
- A11 remains open for the remaining dynamic projections, Modal resources,
  deployment manifests, and other runtime inventory stages.

## Evidence

- Source: `sites/gpu-control-sites/modal/custom_training_dependencies.py`.
- Contract: `sites/gpu-control-sites/modal/test_custom_training_dependencies.py`.
- Exact-head CI: source commit `86700a7435940216cb742e9387a1d58cf327bc33`;
  all nine jobs passed (CI `46360861086`, Project bridge `46360861131`,
  provider/Gateway contracts `46360861109`).
