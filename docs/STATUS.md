# Project status

**Checked:** 2026-12-02 JST (2026-12-01 18:06 UTC). This page is a compact
source/release snapshot. GitHub is authoritative for mutable PR, review, and
check state; hosted platform pages are authoritative for deployed state.
Detailed historical notes are preserved in
[the status archive](archive/STATUS-history-through-2026-12-01.md).

## Current source candidate

- **PR:** [#81 — Colab retirement and four-provider lifecycle work](https://github.com/Unjuno/gpu-control/pull/81), with related work in [#72](https://github.com/Unjuno/gpu-control/pull/72). Follow GitHub for the live head, PR relationship, review, and checks.
- **Product source:** latest product-code revision `635a5f28828ce873b5d5b88db4035af1e161ff63`. The candidate is source-only and has not been deployed.
- **Activation:** repository policy is `parked`; provider admission and account configuration were not rechecked. Same-run status polls for the four existing Modal runs are recorded below. No new run, provider-resource, credential, budget, admission, or deployment change was made.

## Component state

These labels describe different evidence layers. `LIVE_VERIFIED` entries below
are dated acceptance records, not proof that a provider or deployment remains
available today.

| Component | Candidate source | Latest live evidence |
| --- | --- | --- |
| ChatGPT Sites MCP | `SOURCE_ONLY` for PR #81; its Colab-retirement and lifecycle changes are not deployed. | On 2026-12-01 15:05 UTC, the connected ChatGPT tool catalog still exposed legacy Colab tools. Read-only capabilities returned `GOOGLE_COLAB_OAUTH_NOT_CONFIGURED` and explicitly made no Google API call. |
| Google Colab route | `SOURCE_ONLY`: retired from new selection/execution; migration and read-only history compatibility remain. | Live MCP reports Colab `DISABLED` because OAuth is not configured; owner-scoped `experiment_list(provider=google_colab)` returned zero records. No Google API was called, so Google-side sessions/runtimes remain `UNKNOWN`. No credentials or Google settings were changed. |
| Modal | `TESTED_OFFLINE` in candidate CI. | `LIVE_VERIFIED` historical CPU/GPU canaries (2026-11-15/22); pre-PR capability read showed CPU available and GPU admission disabled. Current account/admission configuration is `UNKNOWN`; see the separate existing-run readback below. |
| Kaggle | `TESTED_OFFLINE` in candidate CI; free-quota route remains fail-closed. | `LIVE_VERIFIED` historical T4 training (2026-11-22); pre-PR capability read showed the route enabled. Current quota and run state are `UNKNOWN`. |
| Hugging Face Hub / ZeroGPU | `TESTED_OFFLINE` in candidate CI; Hub storage and ZeroGPU evaluation remain separate routes. | `LIVE_VERIFIED` historical private artifact round-trip and ZeroGPU evaluation (2026-11-22/23); pre-PR capability read showed the route enabled. Current artifact/Space state is `UNKNOWN`. |
| RunPod | `TESTED_OFFLINE` in candidate CI; paid route remains subject to exact-plan authorization. | `LIVE_VERIFIED` historical RTX 2000 Ada canary (2026-11-22); pre-PR capability read showed the route enabled. Current endpoint/job state is `UNKNOWN`. |
| ZeroGPU durable receipt migration | `SOURCE_ONLY`; migration `0048` is additive and has not been applied. | `UNKNOWN`; no current D1 schema/deployment check was made. |
| Owner-selected training | `TESTED_OFFLINE` source path; repository policy keeps admission disabled while parked. | `DISABLED` by policy; current hosted GitHub App/profile state is `UNKNOWN`. |
| Existing provider runs and cleanup | Current run readback does not establish cleanup. | On 2026-12-02 15:28 UTC, owner-scoped `training_list` returned four MAP runs as `dispatching / cleanup_state=unknown`. Same-run status polling returned two `succeeded` and two `failed`; cleanup remained unknown for all four. A second list still returned all four as `dispatching`. Actual Modal resource/cleanup state is `UNKNOWN`. No new run, cancellation, resource deletion, or cleanup operation was performed. |
| Sites identity-header provenance | `UNKNOWN`: source resolves the Sites identity header against the configured single owner, but source code cannot prove the hosting boundary rejects forged client headers. See A324. | OpenAI's [Sites data and connections documentation](https://learn.chatgpt.com/docs/sites/data-and-connections) describes forwarding email and full name, but does not specify integrity for `oai-authenticated-user-id`. Its SIWC bypass token passes the sign-in gate without a visitor identity. No separately authenticated non-owner spoof test is recorded; do not infer anti-spoofing from anonymous rejection. |

## Product scope and evidence boundary

The intended compute services are Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. The source candidate removes Colab from provider selection and new execution; historical records, forward-only migrations, and owner-scoped read compatibility remain. Do not infer hosted behavior from this source change.

The last recorded production acceptance is dated 2026-11-23 in [the release matrix](RELEASE_MATRIX.md); it is historical, not a current deployment check. Hosted Sites/MCP configuration and provider account settings were not rechecked. The four existing Modal runs were status-polled as recorded above, but no provider-resource inventory or cleanup operation was performed.

## Verification

- Current PR checks and review state are linked from [PR #81](https://github.com/Unjuno/gpu-control/pull/81) and [PR #72](https://github.com/Unjuno/gpu-control/pull/72); GitHub is authoritative for mutable per-check results. Product-code revision `94ad8a6e` passes the previously recorded full local Python suite (791 passed, one skipped, five subtests), full Gateway suite (641 passed, 26 skipped), full Sites Worker/npm suite, Worker build, focused Modal provider-adapter tests, and Python core package-boundary checks. All checks on the latest code-bearing PR head passed, including Gateway and Postgres contracts; the RunPod image build passed while the image-publish step was skipped. The later documentation-only head did not trigger workflows. Full Modal test collection is environment-limited locally because the Python environment does not have the `modal` package; the focused adapter test file passes.
- Full Sites suite passes (308/308); Worker build, artifact validation, and append-only migration checks pass for the product source listed above. The Worker graph is acyclic with 104 reachable modules and 384 static import edges. The current product-code revision `635a5f28` passes the full local Python suite (791 passed, one skipped, five subtests) and Gateway suite (643 passed, 26 skipped). Exact-head CI is pending. The preceding code revision `07680654`, included in documentation head `97cebe1e`, passed Python 3.11/12/13, Gateway, Gateway API/Postgres, Sites Worker/D1, Project bridge, and trusted-reference checks. RunPod image publishing was skipped; the final status-only commits did not trigger CI. Review results remain on GitHub.
- Production Sites MCP checks found zero owner-visible Colab run records and no configured Colab OAuth; because the capability tool did not call Google, it does not prove Google-side runtimes are absent. Same-run Modal status polling found two succeeded and two failed runs, all with cleanup unknown; `training_list` remained stale before and after the polls. No provider resources were changed, and cleanup is unverified.
- A324 identity-header provenance and A326 cleanup/resource reconciliation for the four existing Modal runs remain open. Source tests and historical run records do not establish current hosting trust or live cleanup.

## Next release gates

1. Resolve the stacked PR order and obtain required exact-head review/check evidence.
2. Complete the independent security review and resolve or explicitly accept its findings. The security scan setup inspector validated the exact local diff range, but scan launch still failed with `Review changes requires a non-bare Git worktree with a resolvable HEAD`; no scan report or broad review conclusion exists.
3. Reconcile source with the deployed Sites/MCP version before publishing or claiming live behavior.
4. Keep provider calls and paid execution disabled unless current policy, exact-plan authorization, and the separate activation gates permit them.

For architecture ownership and remaining work, see [the architecture map](architecture/repository-map.md), [the refactoring backlog](architecture/refactoring-backlog.md), and [the append-only progress log](architecture/refactoring-progress.md).
