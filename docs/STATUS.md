# Project status

**Checked:** 2026-12-03 JST (2026-12-03 01:54 UTC). This page is a compact
source/release snapshot. GitHub is authoritative for mutable PR, review, and
check state; hosted platform pages are authoritative for deployed state.
Detailed historical notes are preserved in
[the status archive](archive/STATUS-history-through-2026-12-01.md).

## Current source candidate

- **PR:** [#84 — support all-repository GitHub installs with scoped source reads](https://github.com/Unjuno/gpu-control/pull/84), based on [#81 — Colab retirement and four-provider lifecycle work](https://github.com/Unjuno/gpu-control/pull/81), with related work in [#72](https://github.com/Unjuno/gpu-control/pull/72). Follow GitHub for the live head, PR relationship, review, and checks.
- **Product source:** PR #81 base source revision `888c1ab4245bfca15ebe3476eebcde99b7873228`; PR #84 adds all-repository source-access support and subsequent ownership/test refactors. The candidate is source-only and has not been deployed.
- **Activation:** repository policy is `parked`; provider admission and account configuration were not rechecked. Same-run status polls for the four existing Modal runs are recorded below. No new run, provider-resource, credential, budget, admission, or deployment change was made.

## Component state

These labels describe different evidence layers. `LIVE_VERIFIED` entries below
are dated acceptance records, not proof that a provider or deployment remains
available today.

| Component | Candidate source | Latest live evidence |
| --- | --- | --- |
| ChatGPT Sites MCP | `SOURCE_ONLY` for PR #81; its Colab-retirement and lifecycle changes are not deployed. | Sites readback on 2026-12-02 20:02 UTC reports the current Site active/public at [gpu-control-sites.unjuno.chatgpt.site](https://gpu-control-sites.unjuno.chatgpt.site), version 95, saved-source SHA `1910c7cf70c337386791eba0fbd5ebcf384c7b06`. This is not PR #81. A direct request with a synthetic non-owner identity was rejected with HTTP 401 by the Sites sign-in edge before Worker identity handling; this does not prove authenticated-header integrity. On 2026-12-01 15:05 UTC, the connected ChatGPT tool catalog still exposed legacy Colab tools. Read-only capabilities returned `GOOGLE_COLAB_OAUTH_NOT_CONFIGURED` and explicitly made no Google API call. |
| Google Colab route | `SOURCE_ONLY`: retired from new selection/execution; migration and read-only history compatibility remain. | On 2026-12-02 20:51 UTC, live capabilities report Colab `DISABLED` because OAuth is not configured, but the connected MCP catalog still exposes legacy Colab connection/capability tools. No Google API was called, so Google-side sessions/runtimes remain `UNKNOWN`. No credentials or Google settings were changed. |
| Modal | `TESTED_OFFLINE` in candidate CI. | `LIVE_VERIFIED` historical CPU/GPU canaries (2026-11-15/22); pre-PR capability read showed CPU available and GPU admission disabled. Current account/admission configuration is `UNKNOWN`; see the separate existing-run readback below. |
| Kaggle | `TESTED_OFFLINE` in candidate CI; free-quota route remains fail-closed. | `LIVE_VERIFIED` historical T4 training (2026-11-22); pre-PR capability read showed the route enabled. Current quota and run state are `UNKNOWN`. |
| Hugging Face Hub / ZeroGPU | `TESTED_OFFLINE` in candidate CI; Hub storage and ZeroGPU evaluation remain separate routes. | `LIVE_VERIFIED` historical private artifact round-trip and ZeroGPU evaluation (2026-11-22/23); pre-PR capability read showed the route enabled. Current artifact/Space state is `UNKNOWN`. |
| RunPod | `TESTED_OFFLINE` in candidate CI; paid route remains subject to exact-plan authorization. | `LIVE_VERIFIED` historical RTX 2000 Ada canary (2026-11-22); pre-PR capability read showed the route enabled. Current endpoint/job state is `UNKNOWN`. |
| ZeroGPU durable receipt migration | `SOURCE_ONLY`; migration `0048` is additive and has not been applied. | `UNKNOWN`; no current D1 schema/deployment check was made. |
| Owner-selected training | `TESTED_OFFLINE` source path; repository policy keeps admission disabled while parked. | At 2026-12-03 01:52 UTC, live `github_connection_status` reports `configured=false`, `connected=false`, and `GITHUB_APP_NOT_CONFIGURED`. The owner-scoped `training_list` was not repeated in this refresh; its 01:33 UTC snapshot shows three registrations (one `can_prepare=true`) and four existing runs still `dispatching / cleanup_state=unknown`. The deployed Site therefore does not yet provide GitHub-backed arbitrary repository selection. |
| Owner GitHub repository access | `SOURCE_ONLY`: PR #84 supports **All repositories** installation coverage for current/future public and private repositories. The linked user's current access and installation coverage are both checked; source tokens are read-only and limited to the exact repository. Migration `0050` and the Worker release are not live-verified. | At 2026-12-03 01:52 UTC, `github_connection_status` returns `GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and `connected=false`; `github_repositories` returns the same blocker and an empty list. A redacted Sites environment inventory (revision 69, last updated 2026-11-28) has none of the seven required `GITHUB_APP_*` runtime settings. Private repository access is not active in ChatGPT. The Site administrator must configure and release the GitHub App, then the owner installs it with **All repositories** for each personal account/organization and completes linked-user authorization. The App requests Contents read and Metadata read only; each source token is further limited to one repository. This grants source reading, not broad write access or permission to execute code. No environment values were displayed or changed. |
| Existing provider runs and cleanup | Current run readback does not establish cleanup. | A fresh owner-scoped `training_list` at 2026-12-03 01:33 UTC returns four MAP runs as `dispatching / cleanup_state=unknown`. Earlier same-run status polling returned two `succeeded` and two `failed`; cleanup remained unknown for all four, and the list stayed stale afterward. Actual Modal resource/cleanup state is `UNKNOWN`. No individual status poll, new run, cancellation, provider resource deletion, or cleanup operation was performed in this refresh. |
| Sites identity-header provenance | `UNKNOWN`: source resolves the Sites identity header against the configured single owner, but source code cannot prove the hosting boundary rejects forged client headers. See A324. | OpenAI's [Sites data and connections documentation](https://learn.chatgpt.com/docs/sites/data-and-connections) describes forwarding email and full name, but does not specify integrity for `oai-authenticated-user-id`. A direct unauthenticated request carrying a synthetic non-owner value got HTTP 401 at the Sites sign-in edge before reaching Worker auth. That does not test an authenticated caller forging the owner ID. Its SIWC bypass token passes the sign-in gate without a visitor identity. No separately authenticated non-owner spoof test is recorded; do not infer anti-spoofing from anonymous rejection. |

## Product scope and evidence boundary

The intended compute services are Modal, Kaggle, Hugging Face Hub/ZeroGPU, and RunPod. The source candidate removes Colab from provider selection and new execution; historical records, forward-only migrations, and owner-scoped read compatibility remain. Do not infer hosted behavior from this source change.

The last recorded production acceptance is dated 2026-11-23 in [the release matrix](RELEASE_MATRIX.md); it is historical, not a current deployment check. This snapshot rechecked owner-scoped GitHub connection status and repository listing at 2026-12-03 01:52 UTC, plus a redacted Sites environment-variable inventory at revision 69 (last updated 2026-11-28). It did not repeat training-list reads, inspect secret values, change Site settings, poll individual Modal runs, or inspect provider resources.

## Verification

- Current PR checks and review state are linked from [PR #84](https://github.com/Unjuno/gpu-control/pull/84), [PR #81](https://github.com/Unjuno/gpu-control/pull/81), and [PR #72](https://github.com/Unjuno/gpu-control/pull/72); GitHub is authoritative for mutable per-check results. GitHub currently reports all three exact-head PR #84 workflows passed. Product-code revision `b831ecdc` passes the full local Gateway suite (679 passed, 26 skipped). An initial Python CI run exposed two status-document contract mismatches; those were corrected and revalidated. RunPod image publishing was skipped; no image was published. An independent read-only Security Review of the PR #84 code candidate (`d17be5e1`) found no actionable security issues; it did not approve, merge, deploy, or validate live GitHub App configuration. The current OAuth completion capacity fix is validated by exact-head CI and 321 passing Sites Worker tests.
- At exact PR #81 head `888c1ab4`, the complete local Sites suite passed (**310 Worker tests and 16 architecture/script tests**), migration tests passed, and the append-only guard reported 50 existing migrations plus only migration `0050`. The Worker graph was acyclic with 105 reachable modules and 387 static import edges. No Python/Gateway suite was rerun for that Sites-only follow-up. Earlier CI evidence remains tied to its historical revisions.
- Production Sites MCP checks found zero owner-visible Colab run records and no configured Colab OAuth; because the capability tool did not call Google, it does not prove Google-side runtimes are absent. Same-run Modal status polling found two succeeded and two failed runs, all with cleanup unknown; `training_list` remained stale before and after the polls. No provider resources were changed, and cleanup is unverified.
- A324 identity-header provenance and A326 cleanup/resource reconciliation for the four existing Modal runs remain open. Source tests and historical run records do not establish current hosting trust or live cleanup.

## Next release gates

1. Resolve the stacked PR order and obtain required exact-head review/check evidence.
2. The independent security review is complete with no actionable findings for the reviewed code candidate; obtain any required GitHub PR approval and exact-head checks after the current documentation refresh.
3. Reconcile source with the deployed Sites/MCP version before publishing or claiming live behavior.
4. Keep provider calls and paid execution disabled unless current policy, exact-plan authorization, and the separate activation gates permit them.

For architecture ownership and remaining work, see [the architecture map](architecture/repository-map.md), [the refactoring backlog](architecture/refactoring-backlog.md), and [the append-only progress log](architecture/refactoring-progress.md).
