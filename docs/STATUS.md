# Project status

**Checked:** 2026-12-01. This page is a compact source/release snapshot. GitHub
is authoritative for mutable PR, review, and check state; hosted platform pages
are authoritative for deployed state. Detailed historical notes are preserved
in [the status archive](archive/STATUS-history-through-2026-12-01.md).

## Current source candidate

- **PR:** [#81 — Colab retirement and four-provider lifecycle work](https://github.com/Unjuno/gpu-control/pull/81), open Draft. It is stacked on [#72](https://github.com/Unjuno/gpu-control/pull/72), which is also open. The PR pages are the live authority for branch heads, review decisions, and checks.
- **Snapshot:** PR #81 product source remains `c4b359bdba9b0869ac48e80170d07c28d145614b`; latest verified documentation-only head is `66dbd92c017c46a61bfa9b9bd9924a1de594d95e`. All 10 applicable checks passed on that head; guarded `publish-image` was skipped. PR #72 head `eac60eaa6bfbf0088a5a9392ece840a17afa8810` has all 9 checks passed. GitHub records no review decision for either PR. PR #81 targets PR #72's head; PR #72 targets the existing `codex/gpu-control-refactor-stack-07` stack branch. Neither PR is merged.
- **Product source:** latest product-code revision `355ea5b60ea1715f63663683883ca8c9a0c1a326`. PR #81 is source-only, unmerged, and not deployed.
- **Activation:** `policies/repository-state.yaml` is `parked`; live paid compute and provider calls are disabled. This work made no provider, credential, budget, admission, deployment, or account changes.

## Component state

These labels describe different evidence layers. `LIVE_VERIFIED` entries below
are dated acceptance records, not proof that a provider or deployment remains
available today.

| Component | Candidate source | Latest live evidence |
| --- | --- | --- |
| ChatGPT Sites MCP | `SOURCE_ONLY` for PR #81; its Colab-retirement and lifecycle changes are not deployed. | `DEPLOYED` pre-PR MCP observed 2026-12-01 04:53 UTC; it still exposed Colab tools. No newer hosted check was made. |
| Google Colab route | `SOURCE_ONLY`: retired from new selection/execution; migration and read-only history compatibility remain. | Owner-scoped `experiment_list(provider=google_colab)` returned zero records. This does not enumerate Google-side sessions/runtimes; those remain `UNKNOWN`. |
| Modal | `TESTED_OFFLINE` in candidate CI. | `LIVE_VERIFIED` historical CPU/GPU canaries (2026-11-15/22); pre-PR capability read showed CPU available and GPU admission disabled. Current account/run state is `UNKNOWN`. |
| Kaggle | `TESTED_OFFLINE` in candidate CI; free-quota route remains fail-closed. | `LIVE_VERIFIED` historical T4 training (2026-11-22); pre-PR capability read showed the route enabled. Current quota and run state are `UNKNOWN`. |
| Hugging Face Hub / ZeroGPU | `TESTED_OFFLINE` in candidate CI; Hub storage and ZeroGPU evaluation remain separate routes. | `LIVE_VERIFIED` historical private artifact round-trip and ZeroGPU evaluation (2026-11-22/23); pre-PR capability read showed the route enabled. Current artifact/Space state is `UNKNOWN`. |
| RunPod | `TESTED_OFFLINE` in candidate CI; paid route remains subject to exact-plan authorization. | `LIVE_VERIFIED` historical RTX 2000 Ada canary (2026-11-22); pre-PR capability read showed the route enabled. Current endpoint/job state is `UNKNOWN`. |
| ZeroGPU durable receipt migration | `SOURCE_ONLY`; migration `0048` is additive and has not been applied. | `UNKNOWN`; no current D1 schema/deployment check was made. |
| Owner-selected training | `TESTED_OFFLINE` source path; repository policy keeps admission disabled while parked. | `DISABLED` by policy; current hosted GitHub App/profile state is `UNKNOWN`. |
| Existing provider runs and cleanup | Current run readback does not establish cleanup. | On 2026-12-01, owner-scoped `training_list` returned four MAP runs projected as `dispatching / cleanup_state=unknown`. Same-run status returned two `succeeded` with `gpu_used=true` and checkpoints, and two `failed`; all four still had cleanup unknown. A repeated list retained the stale `dispatching` projection. Actual Modal resource/cleanup state is `UNKNOWN`; no cancel, delete, or resource operation was performed. |
| PR #81 broad independent security review | In progress: offline Standard review is running on snapshot `c4b359bdba9b0869ac48e80170d07c28d145614b`. Five focused trust surfaces have been reviewed: four have no issue found, and owner-header provenance needs follow-up. The full 1,137-file baseline and final report are incomplete. | Source review and offline tests only; no deployed service, live provider, external resource, or account state was queried. The provenance/anti-spoofing contract for `oai-authenticated-user-id` remains an open question. |

## Product scope and evidence boundary

The intended compute services are Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. The source candidate removes Colab from provider selection and new execution; historical records, forward-only migrations, and owner-scoped read compatibility remain. Do not infer hosted behavior from this source change.

The last recorded production acceptance is dated 2026-11-23 in [the release matrix](RELEASE_MATRIX.md); it is historical, not a current deployment check. Hosted Sites/MCP state, provider account state, active jobs, and external resource cleanup were not rechecked for this snapshot.

## Verification

- PR #81 exact-head checks: all 10 applicable checks pass at `66dbd92c017c46a61bfa9b9bd9924a1de594d95e`; `publish-image` is skipped by its guard. Check links and newer state are on [PR #81](https://github.com/Unjuno/gpu-control/pull/81).
- PR #72 required checks: passing at the recorded head; check links and any newer state are on [PR #72](https://github.com/Unjuno/gpu-control/pull/72).
- Local focused validation against unchanged PR #81 product source: Modal delegation-authentication tests 14/14; Colab retirement/history and owner-connection tests 7/7; run lifecycle/read-model/artifact tests 24/24; MCP auth/OAuth and RunPod lifecycle/transport tests 60/60. These do not replace full CI or live acceptance.
- This follow-up reran the full Sites suite (297/297), D1 forward migration contract, 19 root policy/operator docs tests, and SDK-independent Modal custom-training/provider tests. Full Modal pytest collection is unavailable locally because the Modal SDK is not installed; no dependency was installed.
- Read-only production Sites MCP checks found zero owner-visible Colab run records and the four training-run inconsistencies summarized above. They do not prove external Google or Modal resources are absent or cleaned up.
- Worker static-import graph at product source `355ea5b6`: 102 reachable modules, 375 static import edges, acyclic. This is a source measurement, not hosted evidence.
- The full independent security baseline for PR #81 and live four-provider acceptance remain incomplete. Five focused security surfaces have been reviewed; owner-header provenance remains unresolved. Offline tests and source review do not substitute for either.

## Next release gates

1. Resolve the stacked PR order and obtain required exact-head review/check evidence.
2. Complete the independent security review and resolve or explicitly accept its findings.
3. Reconcile source with the deployed Sites/MCP version before publishing or claiming live behavior.
4. Keep provider calls and paid execution disabled unless current policy, exact-plan authorization, and the separate activation gates permit them.

For architecture ownership and remaining work, see [the architecture map](architecture/repository-map.md), [the refactoring backlog](architecture/refactoring-backlog.md), and [the append-only progress log](architecture/refactoring-progress.md).
