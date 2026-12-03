# ADR 0120: distinguish provider target from source and release state

- **Status:** Accepted
- **Date:** 2026-12-03
- **Decision owners:** repository maintainers

## Context

The repository architecture map described a Sites-owned Colab route as part of
the product flow and cited an A225 graph snapshot. The selected product target
had since been changed to Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod.
The Colab retirement implementation is in separate PR #81 and is not included
in the architecture branch PR #82. In addition, PR #84 separately proposes
GitHub App installations covering all repositories for each linked personal
account or organization; that candidate is not part of PR #82's measured
source revision.

Keeping these states mixed in one diagram could lead an agent or operator to
select a retired service, overstate source capabilities, or assume that
owner-wide GitHub access is already available in the current Site.

## Decision

The repository map will present the selected four-provider target in its main
product-flow diagram. It will label Colab modules and routes still present in
the measured PR #82 source as legacy implementation awaiting the separately
stacked PR #81 retirement candidate. It will describe PR #84's All repositories
installation scope as a separate source candidate and preserve exact-repository
read-only source tokens as the execution boundary.

Architecture snapshots will name the exact source commit, graph method, counts,
and reachability/cycle result. They do not imply merge, deployment, provider
availability, connected GitHub accounts, or current repository grants. Those
mutable release facts remain in `docs/STATUS.md` and GitHub's live records.

## Consequences

- The product target is readable without advertising legacy Colab as a current
  option.
- Historical and unmerged source details remain visible without being mistaken
  for the selected product route.
- GitHub installation coverage can include all repositories, while each
  fetched source remains exact-repository and read-only.
- The map requires refresh when a candidate is integrated or its measured graph
  changes; current Site state must be verified separately.

## Evidence

- PR #81 is open and Draft, based on the training cleanup branch.
- PR #82 is open and Draft at A236 source `c9562ce0fa808db090f9f582e0f50f9a3cdaabe3`.
- PR #84 is open and Draft on the PR #81 stack; its candidate supports All
  repositories per personal-account or organization installation.
- At the recorded PR #82 source, the Python core graph is 53 modules/203 edges,
  the Gateway graph is 46/128, and the Sites Worker graph is 109/407. Each is
  acyclic; all 109 Worker modules are reachable from `worker/index.js`.
