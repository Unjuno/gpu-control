# Project status

**Checked:** 2026-12-01. This page is a compact source/release snapshot. GitHub
is authoritative for mutable PR, review, and check state; hosted platform pages
are authoritative for deployed state. Detailed historical notes are preserved
in [the status archive](archive/STATUS-history-through-2026-12-01.md).

## Current source candidate

- **PR:** [#81 — Colab retirement and four-provider lifecycle work](https://github.com/Unjuno/gpu-control/pull/81), open Draft. It is stacked on [#72](https://github.com/Unjuno/gpu-control/pull/72), which is also open. The PR pages are the live authority for branch heads, review decisions, and checks.
- **Snapshot:** PR #81 head `c0da4148468490042fcdc9251b383fc4e7203ac6`; its required checks passed when checked. PR #72 head `eac60eaa6bfbf0088a5a9392ece840a17afa8810`; its required checks passed when checked. Neither has an approving review recorded in the snapshot.
- **Product source:** latest product-code revision `355ea5b60ea1715f63663683883ca8c9a0c1a326`. PR #81 is source-only, unmerged, and not deployed.
- **Activation:** `policies/repository-state.yaml` is `parked`; live paid compute and provider calls are disabled. This work made no provider, credential, budget, admission, deployment, or account changes.

## Product scope and evidence boundary

The intended compute services are Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. The source candidate removes Colab from provider selection and new execution; historical records, forward-only migrations, and owner-scoped read compatibility remain. Do not infer hosted behavior from this source change.

The last recorded production acceptance is dated 2026-11-23 in [the release matrix](RELEASE_MATRIX.md); it is historical, not a current deployment check. Hosted Sites/MCP state, provider account state, active jobs, and external resource cleanup were not rechecked for this snapshot.

## Verification

- PR #81 required exact-head checks: passing at the recorded head; check links and any newer state are on [PR #81](https://github.com/Unjuno/gpu-control/pull/81).
- PR #72 required checks: passing at the recorded head; check links and any newer state are on [PR #72](https://github.com/Unjuno/gpu-control/pull/72).
- Worker static-import graph at product source `355ea5b6`: 102 reachable modules, 375 static import edges, acyclic. This is a source measurement, not hosted evidence.
- The broad independent security review of PR #81 and live four-provider acceptance remain incomplete. Offline tests and source review do not substitute for either.

## Next release gates

1. Resolve the stacked PR order and obtain required exact-head review/check evidence.
2. Complete the independent security review and resolve or explicitly accept its findings.
3. Reconcile source with the deployed Sites/MCP version before publishing or claiming live behavior.
4. Keep provider calls and paid execution disabled unless current policy, exact-plan authorization, and the separate activation gates permit them.

For architecture ownership and remaining work, see [the architecture map](architecture/repository-map.md), [the refactoring backlog](architecture/refactoring-backlog.md), and [the append-only progress log](architecture/refactoring-progress.md).
