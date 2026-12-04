# Architecture and product-fitness backlog

**Owner:** repository maintainers  
**Last refreshed:** 2026-12-05
**Scope:** make an ordinary ChatGPT request reliably run an authorized
owner-selected experiment on a compatible external compute provider, then
return verified results, while reducing architectural ambiguity.

- **A492 — Distinguish GitHub browser access from the saved GPU Control connection (complete, source/docs):** explain that `connected` means the owner-bound GitHub authorization callback was persisted by GPU Control, not that ChatGPT/GitHub browser sign-in or App installation failed; make the status and repository-listing responses direct the owner to finish the existing one-time connection flow, and add a regression test. See ADR 0336 and the 2026-12-05 progress entry.

- **A493 — Reconcile repository, PR, and live MCP GitHub connection evidence (complete, evidence/docs):** refresh the owner-scoped connection state, inspect the exact main-based integration PR metadata and workflow runs, compare the live tool wording with the source callback contract, and record the source-only release boundary without putting mutable PR heads or check snapshots in Project Status. See the 2026-12-05 progress entry.

- **A494 — Give owner GitHub setup instructions one canonical source (complete, documentation architecture):** make `docs/CHATGPT_SETUP.md` authoritative for installation scope, OAuth/storage semantics, migration, and conversational use; reduce the Site README to the security/lifecycle summary and a canonical-guide link; reject stale duplicated statements in the existing ownership test. See ADR 0337 and the 2026-12-05 progress entry.

- **A495 — Reconcile GitHub App runtime settings with the saved Sites version (complete, evidence/docs):** inspect the production environment variable inventory without printing secret values, compare required GitHub App setting names with the code-owned contract, and compare the live MCP wording/source with the latest PR candidate. Distinguish absent configuration from deployed-source lag, and keep the remaining OAuth/migration blockers explicit. See the 2026-12-05 progress entry.

- **A496 — Scope native training confirmation to the ChatGPT Sites transport (source/security review complete, release gated):** derive submit authorization from server-assigned `auth_method`; generic OAuth clients must complete same-owner exact-plan Site authorization before dispatch. Private-source token minting and source reads stay behind that authorization. Preserve the D1 authorization enum and ChatGPT Sites flow. Focused tests pass 9/9, full Sites Worker tests pass 350/350, and the independent follow-up found no new bypass. A324 Sites identity-header provenance remains unresolved, and source is unreleased. See ADR 0338 and the 2026-12-05 progress entry.

- **A497 — Verify GitHub App installation scope separately from GPU Control owner linkage (complete, evidence/docs):** use GitHub settings to confirm the GPU Control App itself is installed with All repositories selected and read-only contents/metadata permissions; separately verify that GPU Control's owner OAuth remains disconnected and repository listing blocked. Distinguish both from the separate ChatGPT Codex Connector installations. See the 2026-12-05 progress entry.

- **A498 — Publish and verify the training authorization-boundary batch (complete, source/CI/security review):** push the independently committed Sites authorization fix to PR #74; exact-head CI and provider/Gateway contracts passed, the PR RunPod image job built without publishing, and the independent follow-up found no new bypass. The PR remains open with no GitHub review submissions; keep release behind repository review gates and A324 identity-provenance resolution. See the 2026-12-05 progress entry.

- **A500 — Surface generic OAuth's exact-plan authorization path before submit (complete, source/security review):** pass the server-derived `auth_method` through prepare/status; generic OAuth receives the exact plan URL and does not see submit until the same owner confirms, while ChatGPT Sites retains native confirmation. Focused tests 10/10, full Sites suite 350/350, root architecture contracts 6/6, independent review found no bypass/disclosure. Keep A324 Sites identity provenance and deployment as separate open gates. See ADR 0339 and the 2026-12-05 progress entry.

- **A501 — Refresh the saved All-repositories grant against the live owner connection (complete, evidence/docs):** re-read owner-scoped GitHub connection/repository tools and capabilities, confirm the saved grant remains distinct from GPU Control's disconnected owner OAuth, then refresh the stable status and append exact-head PR checks/review evidence. Do not issue another setup link or mutate installation, credentials, provider state, or deployment. See the 2026-12-05 progress entry.

- **A502 — Keep the architecture map's Worker graph command locatable (complete, docs):** point both Worker graph references to the actual `sites/gpu-control-sites/scripts/worker-module-graph.mjs` path, then validate the current 111-module graph through its repository-owned architecture checker and keep the Python/Modal graph-count contract green. See the 2026-12-05 progress entry.

- **A503 — Refresh live GitHub linkage and Gateway CI inventory evidence (complete, evidence/docs):** re-read the owner-scoped GitHub linkage after the user saved the All-repositories grant, refresh the stale Gateway test-suite count from its ownership guard, and record the deployed-source mismatch without changing credentials or provider state. See the 2026-12-05 progress entry.

- **A504 — Verify the refreshed source snapshot on exact-head CI (complete, evidence):** wait for all required checks on the updated PR #74 head; distinguish a skipped PR image publication from a successful build and keep review/merge state separate. See the 2026-12-05 progress entry.

- **A505 — Enforce unique architecture backlog task IDs (complete, test architecture):** reject duplicate task identifiers across the compact and detailed backlog sections so task ownership and progress references remain unambiguous. See the 2026-12-05 progress entry.

- **A506 — Refresh persisted training projections without provider polling (complete, evidence):** read owner-scoped `training_list` only; update the four-run dispatching/unknown-cleanup observation and identify registrations without execution profiles. Do not infer provider state or cleanup, or call same-run status synchronization. See the 2026-12-05 progress entry.

- **A507 — Rebind architecture-map measurements to the current source (complete, documentation architecture):** update the dated graph/hotspot snapshot to the latest code commit in PR #74, correct current module sizes and test-owner names, and remove volatile test-file line counts while preserving contract ownership. Re-run the repository-owned graph and documentation contracts. See the 2026-12-05 progress entry.

- **A508 — Preserve the canonical status/map assertions during evidence refresh (complete, documentation contracts):** keep Project Status links to the active feature PRs, the GitHub authority statement, and the stable main product-code source while adding mutable exact-head evidence. This keeps status refreshes verifiable without storing mutable source heads in the stable-product section. See the 2026-12-05 progress entry.

- **A509 — Keep training lifecycle ownership documented once (complete, architecture map):** remove the duplicate training state/reconciliation owner listing from the Worker test-suite paragraph while preserving the canonical module ownership and the distinct test ownership map. See the 2026-12-05 progress entry.

- **A510 — Refresh the saved GitHub App scope against live MCP and candidate source (complete, evidence/docs):** record the owner's confirmation that All repositories was saved, re-read owner connection, repository listing, and capabilities, and compare the connected MCP tool descriptions with the current PR #74 callback/installation contract. Keep GitHub App installation scope distinct from GPU Control owner OAuth and the source-only release gate. See the 2026-12-05 progress entry and `docs/STATUS.md`.

- **A487 — Give approved execution-plan typed fields one declaration (complete, source):** share the integer, Decimal, and boolean field groups between in-memory validation and JSON restoration; enforce disjoint/exhaustive agreement with the dataclass and wire keys. See ADR 0335 and the 2026-12-04 progress entry.

- **A488 — Reconcile the current ChatGPT capability surface with the four-provider source (complete, evidence):** re-read `experiment_capabilities` and the connected tool catalog; record the disabled-but-listed Colab route, owner GitHub blocker, Modal GPU admission state, and separate control-function fee without running health checks or experiments. Keep source-versus-deployment status explicit. See `docs/STATUS.md` and the 2026-12-04 progress entry.

- **A490 — Refresh the owner training run projection without changing provider state (complete, evidence):** re-read `training_list`, confirm the four persisted runs remain `dispatching / cleanup_state=unknown`, and record which registrations lack an execution profile. Do not poll or mutate provider resources in this evidence-only task. Keep A326 open until same-run provider status establishes terminal state and cleanup. See `docs/STATUS.md` and the 2026-12-04 progress entry.

- **A485 — Share JSON-RPC ID semantics across runtimes (complete, source):** define string and safe integral-number request IDs in a shared contract fixture; normalize them consistently in Sites and Gateway, reject invalid IDs before tool dispatch, and guard both runtimes with the same cases. See ADR 0333 and the 2026-12-04 progress entry.

- **A486 — Remove the unused duplicate Ed25519 key-ring owner (complete, source):** keep `key_config.py` as Gateway's sole key-ring owner, route its syntax through `gpu_control.json_object`, enforce a total input bound and duplicate-key rejection, merge unique Settings contract tests into the current owner suite, and delete the unreferenced legacy parser. Supersede ADR 0278. See ADR 0334 and the 2026-12-04 progress entry.

- **A484 — Reject ambiguous duplicate keys in Sites JSON (complete, source):** extend the shared Sites JSON codec to reject duplicate decoded object keys, including escaped-equivalent names, while retaining native JSON grammar validation, existing byte limits, and caller error mappings. Align Sites request/response decoding with Gateway and Python control-plane parsers. See ADR 0332 and the 2026-12-04 progress entry.

- **A476 — Fail closed on conflicting cleanup evidence (complete, source):** treat divergent explicit cleanup assertions anywhere in a provider response as `unknown`; cover list, result, and artifact visibility with regressions. The independent Security Review confirms the prior HIGH bypass is closed; all exact-head checks passed and PR #87 merged into the refactor stack. See the 2026-12-04 progress entry.

- **A478 — Make packaged GPU policy parsing unambiguous and bounded (complete, source/security):** give `gpu_control.policy` one strict parser for packaged and user-selected policy files; reject duplicate/non-string keys and non-integer resource limits, bound reads, and require exact version `1`. Preserve the valid policy schema and add regression coverage. See ADR 0327 and the 2026-12-04 progress entry.

- **A479 — Enforce effective GPU limits at execution boundaries (complete, source):** prevent the approved-plan builder and RunPod catalog selector from accepting booleans, floats, or numeric strings as integer policy limits; require a textual finite-positive cost ceiling and reject non-mapping input. Preserve the existing effective-policy shape. See ADR 0328 and the 2026-12-04 progress entry.

- **A480 — Give all packaged YAML policies one strict parser (complete, source):** use one bounded safe loader for GPU, result, and paid-execution policies; reject duplicate/non-string keys, oversized/invalid UTF-8 input, and ambiguous version types while retaining each domain's schema owner. Refresh source graph evidence and add a guard against parallel loaders. See ADR 0329 and the 2026-12-04 progress entry.

- **A481 — Give Python schema versions one exact validator (complete, source):** reject boolean/coerced schema versions consistently across execution plans, lifecycle records, signed completion evidence, authorization records, policies, result manifests, and provider evidence; preserve domain error contracts and guard shared ownership. See ADR 0330 and the 2026-12-04 progress entry.

- **A482 — Give JSON-RPC request IDs one Gateway owner (complete, source):** share string/integer ID validation across protocol dispatch, protocol header errors, and HTTP OAuth error responses; preserve invalid-ID handling and guard against transport-local copies. See ADR 0331 and the 2026-12-04 progress entry.

- **A483 — Re-anchor the architecture map to the current source candidate (complete, docs):** refresh Python/Sites hotspot line counts against PR #74, replace stale training-module decomposition, and stop presenting mutable PR head/check/review snapshots as current facts. Mark the already-integrated MCP principal task source-complete while preserving its undeployed release boundary. See `repository-map.md` and the 2026-12-04 progress entry.

- **A468 — Integrate all-repository GitHub OAuth with durable provider observations (complete, source):** combine the existing-installation `update` callback fix with PR #72's compare-and-swap provider-observation store, preserving `claimed` to `queued` normalization and enforcing the generated adapter-state contract. Full local Sites, Gateway, and root suites pass; all nine exact-head checks pass; independent Security Review found no issue. PR #84 merged into the four-provider stack. No deploy or provider execution was performed. See the 2026-12-04 progress entry.

- **A474 — Separate provider observation persistence from training state projection (complete, source):** move provider result validation, bounded persistence, monotonic observation transitions, and terminal result writes into `training_provider_observations.js`; route tools to that owner; keep plan/status reads in `training_plan_state.js`; enforce one-way dependency and caller ownership in Worker architecture CI. Preserve the existing schemas and compare-and-swap behavior. See ADR 0325 and the 2026-12-04 progress entry.

- **A475 — Give training status and cancellation reconciliation one owner (complete, source):** move provider status/cancel polling, cleanup projection, and durable state reconciliation out of the tool router into `training_tool_reconciliation.js`; keep `training_tools.js` as a thin operation router, preserve the existing public response and compare-and-swap lifecycle, and enforce the one-way dependency in Worker architecture CI. See ADR 0326 and the 2026-12-04 progress entry.

- **A473 — Give Modal configuration ownership tests one boundary (complete, test architecture):** consolidate `os.environ` and `getenv` alias resolution for named-read and whole-environment-handoff inventories, separate app/resource/Secret declaration checks into their own test owner, retain exact setting/handoff owner maps and access-form coverage, and include both test owners in CI. See ADR 0324 and the 2026-12-04 progress entry.

- **A472 — Give provider cleanup-envelope interpretation one owner (complete, source):** centralize provider response cleanup-state extraction and generated-vocabulary validation in the run-output policy; migrate delegated status, experiment list, and observation merge; retain local pre-submit cancellation inference and historical Colab/training projections; guard against reintroducing inline parsing. See ADR 0323 and the 2026-12-04 progress entry.

- **A452 — Prove linked-user access to every GitHub App installation (complete, security):** OAuth completion verifies exact installation access for `all` with a one-item user-access probe and preserves the one-repository read-token boundary. Focused and full Sites tests pass; exact-head CI passed and the targeted independent security review found no issues. See the 2026-12-03 progress entry.
- **A455 — Activate the GPU Control GitHub App for all owner repositories (blocked on release):** the App installation is All repositories with Contents/Metadata read only, and the production Site reports App/OAuth configuration present. PR #84 is integrated into the consolidated main-based PR #74 source candidate. PR #74 remains unmerged and undeployed; use GitHub for its live head, checks, and review state. The deployed MCP still reports `connected=false` and `GITHUB_CONNECTION_REQUIRED`. Release the stack through the repository's existing review protection, then complete owner OAuth and verify source listing through ordinary chat. No GPU experiment is part of this task. See A457–A459 and the 2026-12-04 progress entry.
- **A458 — Keep one canonical all-repository GitHub connection path (complete, source/docs):** add the existing-installation `update` callback to the PR #84 stack, verify it at exact head, and close the duplicate main-based PR #85 without deleting its branch. PR #84 was merged into the feature stack; the change is included in main-based PR #74. At the recorded integration checkpoint, PR #74 head `8d7cf9a2` passed its four workflow runs; current head/check/review state is tracked by GitHub. The candidate remains source-only pending PR #74 review and release. See the 2026-12-04 progress entry.
- **A459 — Resolve renamed GitHub installation owners from live identity (complete, source/security):** stop treating persisted account login as authoritative; preserve saved authorization scope, isolate unavailable installations, and keep exact repository ID token binding. At the recorded integration checkpoint, PR #74 source `8d7cf9a2` passed its four workflow runs. Independent Security Review found no authorization bypass: live installation identity, linked-user repository access, immutable repository ID, and one-repository read-only token scope are checked; transient failures fail closed. Current PR head/check/review state is tracked by GitHub. Ordinary ChatGPT acceptance remains blocked on release and owner OAuth. See the 2026-12-04 progress entry.
- **A454 — Refresh the live GitHub App connection blocker (complete, evidence/docs):** read the owner-scoped production `github_connection_status` without listing repositories or calling provider capabilities; record whether the App configuration has changed since the prior check. See the 2026-12-03 progress entry and `docs/STATUS.md`.
- **A453 — Refresh the architecture map after atomic RunPod reservation release (complete, evidence/docs):** remeasure Python core, Gateway, and Sites Worker graphs after the RunPod cancellation changes, preserve the added dependency edge's reason, and record the exact measured commit. See `docs/architecture/repository-map.md` and the 2026-12-03 progress entry.

- **A451 — Keep the source/release snapshot tied to the current exact PR head (complete, evidence/docs):** record PR #84 head `ce79e8eb` and its nine passing checks, without implying the candidate or GitHub App is live. Preserve the last independently observed production configuration timestamp. See `docs/STATUS.md` and the 2026-12-03 progress entry.

- **A457 — Reconcile the live All-repositories installation with ChatGPT MCP (complete, evidence/docs):** record the signed-in installation scope, deployed `configured=true`/`connected=false` state, selected-only start response, blocked repository listing, and ordinary ChatGPT read-only call. Keep PR #84 source support separate from deployed capability. See `docs/STATUS.md` and the 2026-12-04 progress entry.
- **A463 — Reconcile current ChatGPT evidence and architecture measurements (complete, evidence/docs):** replace stale `GITHUB_APP_NOT_CONFIGURED` and old PR-head claims with the current ordinary-chat result (`configured=true`, `connected=false`, `GITHUB_CONNECTION_REQUIRED`) and the latest observed PR #84 review state; bind the architecture map's graph and hotspot counts to the exact measured source. Keep the source-only/release boundary explicit. See `docs/STATUS.md`, `repository-map.md`, and the 2026-12-04 progress entry.
- **A464 — Keep mutable pull-request state out of Project Status (complete, architecture guard):** extend the status contract test so only the stable product-code SHA can appear as a 40-character revision in the current source section; PR heads, checks, and review state remain delegated to GitHub. See `tests/test_project_status_contract.py` and the 2026-12-04 progress entry.
- **A465 — Keep Sites Worker settings inventory aligned with the ownership guard (complete, architecture guard):** compare the documented Sites Worker setting names with the executable static and computed-key owner maps during the existing Worker architecture check. Missing, stale, or undocumented names now fail with one actionable set mismatch. See the 2026-12-04 progress entry.

This backlog is a task pool, not authorization to enable paid compute, change
provider accounts, deploy production, or remove externally used interfaces.
Current mode is `parked` in `policies/repository-state.yaml`.

The agent-facing MCP surface is intended to work from ordinary ChatGPT/Work
and compatible external MCP clients. This is a product requirement, not proof
that every client has been connected or that the source candidate is deployed.
Keep client compatibility, owner authentication, run discovery,
budget/admission boundaries, and lifecycle evidence explicit in release
acceptance.

## Ordering principles

1. Establish true source/release status before refactoring.
2. Close the end-to-end user path and security contract before optimizing
   internal abstractions.
3. Give each core concept one authority; generate cross-runtime copies where
   practical instead of maintaining behavior by hand.
4. Migrate callers, retain only required compatibility, then delete old code.
5. Keep every batch small, independently reviewable, reversible and green.

## Active reconciliation

There are no open A389/A390 reconciliation tasks. The former Gateway recovery
normalization is integrated as A468; training observation persistence and
training lifecycle projection are integrated as A468/A474/A475. Historical
Modal cleanup uncertainty remains tracked separately under A326. Do not reuse
the historical A389/A390 identifiers for new work.

## Agent/client ergonomics

- Make a fresh compatible ChatGPT/Work or external MCP client able to discover
  provider/workload choices, select an authorized source, carry internal IDs,
  and follow the same authenticated lifecycle without manual run-ID invention.
- Define compatibility by the actual connection contract in
  [`MCP_CLIENTS.md`](../../sites/gpu-control-sites/MCP_CLIENTS.md): remote
  Streamable HTTP, OAuth authorization code with PKCE S256, protected-resource
  and authorization-server metadata, and public-client registration. A client
  that lacks these capabilities needs native MCP/OAuth support; credentials
  must not be pasted into prompts or substituted with provider keys.
- Treat plain-language intent as the product interface. Tool schemas and
  descriptions should lead the agent through capability discovery, bounded
  prepare, one exact execution confirmation at the client boundary, submit,
  polling, result/artifact retrieval, and cleanup verification.
- Keep provider additions behind the common lifecycle contract. A provider is
  not usable merely because it has an OAuth connection, health route, or
  separate MCP server; its budget, ownership, idempotency, results, and cleanup
  must be visible in the same agent flow.
- Validate these requirements with scenario-driven tool-contract tests and
  real client acceptance before advertising a route. Source checks do not prove
  that an ordinary chat has the integration enabled or deployed.

## Active architecture cleanup

- **A467 — Make the authenticated MCP principal explicit (complete, source):** when an Authorization bearer is present, validate it as the MCP OAuth identity and never fall back to Sites identity headers. Preserve the Sites path only when no bearer is supplied; conflicting-owner and invalid-bearer regressions are included in PR #74's source candidate. This is not a claim that the source is deployed. See the 2026-12-04 progress entry.

- **A466 — Run Gateway backup commands in the installed runtime (complete, source/docs):** align the archived backup and restore CLI examples with `/opt/gpu-control/venv/bin/python`, the pinned Gateway installation, and guard the CLI invocation/runbook contract with a regression test. This batch is now included in the PR #81 base update; exact-head CI/review remain separate.

- **A462 — Isolate disconnected installations during all-repository discovery (complete, source):** skip only an installation whose listing-token request returns definitive HTTP 404/410, continue discovering repositories from remaining owner-bound installations, and fail closed on transient/API failures. Keep exact-repository access intersection and token scope unchanged. See ADR 0321 and the 2026-12-04 progress entry.
- **A449 — Refresh all-repository GitHub activation evidence against the live MCP (complete, evidence/docs):** re-read owner-scoped GitHub status, repository list, and experiment capabilities after the latest source push; separate all-repository candidate support from the still-unconfigured deployed GitHub App and stale selected-only tool contract. Record readiness projection inconsistencies without enabling providers or changing credentials. See the 2026-12-03 progress entry and `docs/STATUS.md`.
- **A448 — Reconcile leaked budget reservations on repeated RunPod cancellation (complete, source):** when an owner repeats cancellation for a confirmed terminal RunPod run, repair any reservation leaked by an interrupted/older cancellation path. Fast-path only known pre-allocation cancellations; provider-backed terminal runs continue through the existing synchronization projection so job/allocation and cancellation evidence stays intact. See the 2026-12-03 progress entry.
- **A447 — Release RunPod budget reservations atomically with cancellation (complete, source):** use the same D1 batch that records a confirmed pre-submit cancellation to delete only the matching owner/run's RunPod reservation, covering both prepared tombstones and queued runs; retain the existing guarded cleanup helper for lifecycle recovery. Add interruption-focused regression assertions. See the 2026-12-03 progress entry.
- **A446 — Preserve the source-to-release dependency and review state (complete, evidence/docs):** re-read the current PR #74–#84 stack, verify which exact heads have green checks, and record the required review on the main-based PR #74 separately from code/test status. Keep PR #84 explicitly source-only until its base stack is integrated; record the independent A444 code review and the failed dedicated scan without claiming a scan pass. See the 2026-12-03 progress entry.

- **A445 — Keep the architecture map tied to the permission-policy owner (complete, evidence/docs):** remeasure the Python core, Gateway and Worker graphs at A444's exact source commit, update the Worker edge count and GitHub configuration-module size, and preserve the source-versus-release boundary. See the 2026-12-03 progress entry.

- **A444 — Give GitHub App repository permissions one configuration owner (complete, source):** centralize the exact read-only permission map and user-facing summary; reuse it for installation verification, source-token minting, connection responses, and MCP descriptions; guard against inline policy copies and setup-guide drift. See ADR 0245 and the 2026-12-03 progress entry.

- **A443 — Keep GitHub installation scope distinct from execution readiness (complete, evidence/docs):** refresh the live owner-scoped GitHub and capability state, verify all-repository exact-source behavior with focused integration tests, and preserve the source-only versus deployed distinction. State that the App remains unconfigured, owner-selected GPU training remains disabled, and installation grants source-read access rather than executable-code authority. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A442 — Tie the measured architecture map to the current candidate (complete, evidence):** remeasure Python core, Gateway and Sites Worker runtime graphs at the exact PR #84 head after the A440 contract changes; record module/edge counts and cycle status without inferring deployment readiness. See the 2026-12-03 progress entry.

- **A441 — Refresh the release snapshot without retaining stale PR check claims (complete, evidence/docs):** re-read owner-scoped GitHub readiness and capabilities, confirm the live repository list remains empty while the App is unconfigured, compare the connected tool catalog's selected-only wording with the all-repository source contract, and remove stale exact-head CI assertions from the status page in favor of GitHub's live PR. Keep all-repository access marked source-only. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A439 — Reject non-object provider observation results at both runtime boundaries (complete, source):** make `result` object-or-null at the Modal adapter and Sites Worker persistence boundaries; share scalar/array rejection vectors and a stable generated adapter error. Preserve valid object results and existing size checks. See ADR 0243 and the 2026-12-03 progress entry.

- **A440 — Give provider-adapter run responses their own state vocabulary (complete, source):** distinguish adapter responses (`queued`, `uncertain`, and provider-observation states) from pre-submit/public projection states; generate the vocabulary for Worker and Modal, then reject `prepared` and `expired` at the persisted adapter-response boundary while retaining legitimate submit/recovery states. See ADR 0244 and the 2026-12-03 progress entry.

- **A438 — Give Gateway artifact reads a focused contract owner (complete, test organization):** move the two MCP artifact-read authorization/chunking/expiry cases from the combined filesystem store/readiness/pruning module into `test_artifact_read_contract.py`; preserve their assertions, register the new suite exactly once in Gateway API-contract CI, and leave runtime behavior unchanged. See ADR 0242 and the 2026-12-03 progress entry.

- **A437 — Refresh all-repository GitHub access readiness after owner scope clarification (complete, evidence/docs):** re-read GPU Control's live GitHub connection status, capabilities, and repository listing; distinguish source support for **All repositories** from the unconfigured production App; record the stale connected MCP description and preserve least-privilege exact-repository read tokens. Do not configure credentials, change the GitHub App, or start compute. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A436 — Give Gateway configuration validation a focused test owner (complete, test organization):** move the seven hosted, environment, and provider-credential Settings tests out of the experiment lifecycle service tests into `test_service_configuration.py`, preserve their assertions, and include the module exactly once in the Gateway API-contract manifest. Remove imports made unused by the move; runtime behavior and public contracts remain unchanged. See the 2026-12-03 progress entry.

- **A435 — Give the shared filesystem-measurement contract a domain test owner (complete, test organization):** move the cross-consumer assertion for Gateway artifact capacity out of Settings ownership tests, keep the assertions unchanged, register the new focused module exactly once in the Gateway API-contract manifest, and remove the unused deploy-root test constant. Runtime behavior and public contracts remain unchanged. See the 2026-12-03 progress entry.

- **A434 — Reconcile the Sites identity skill with the public header contract (complete, evidence/docs):** record that the installed Sites skill describes a stable per-Site authenticated user ID while the public docs omit it, and keep A324 open because neither source specifies spoof resistance for client-supplied IDs. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A433 — Refresh live GitHub source readiness after connector-scope check (complete, evidence/docs):** re-read the owner's GPU Control GitHub connection status and repository listing after confirming the separate ChatGPT GitHub connector installation. Record that GPU Control remains unconfigured and repository listing empty; do not infer its state from the connector installation. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A432 — Distinguish ChatGPT GitHub connector scope from GPU Control App readiness (complete, evidence/docs):** record the live GitHub MCP connector installation scope and explicitly state that it is separate from GPU Control's own GitHub App and does not configure the Site. Keep the existing `GITHUB_APP_NOT_CONFIGURED` evidence authoritative for the product path. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A431 — Refresh the existing Modal run projection without provider calls (complete, evidence):** perform an owner-scoped `training_list` read only; record whether the four persisted runs remain dispatching with cleanup unknown; do not call status, reconcile, cancel, or allocate. Keep A326 open because list evidence cannot establish Modal-side cleanup. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A430 — Refresh the exact architecture graph after setup-guidance ownership (complete, evidence):** remeasure Python core, Gateway, and Sites Worker graphs at A429's exact commit, refresh changed GitHub module line counts, and document the removed capability-to-connection dependency. Preserve the stable source/release boundary. See the 2026-12-03 progress entry.

- **A429 — Keep GitHub setup guidance in configuration ownership (complete, source):** move the canonical setup-guide URL from GitHub connection orchestration into shared App configuration; migrate all callers; structurally forbid capability-to-connection dependency; preserve the public MCP response. See ADR 0241 and the 2026-12-03 progress entry.

- **A428 — Reconcile all-repository source access with live Site configuration (complete, evidence/docs):** refresh the owner-scoped connection and repository-list tools, inspect the redacted production Site environment-key inventory without reading values, and state clearly whether all public/private GitHub repositories are available now or only supported by the PR source. Preserve the distinction between an all-repository read grant and exact-repository, read-only source tokens. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A427 — Refresh the architecture map after the GitHub connection-store refactor (complete, evidence):** remeasure Python core, Gateway, and Sites Worker import graphs at the exact PR #84 product source; update GitHub connection/store hotspots and name their new persistence boundary. Preserve the stable product-code reference separately from candidate measurements. See the 2026-12-03 progress entry.

- **A426 — Give GitHub connection persistence one store operation (complete, source):** move OAuth completion and disconnect writes plus their conflict classification from the external GitHub connection orchestrator into the installation store. Keep remote verification and token sealing in the orchestrator; assert a rejected concurrent installation leaves no partial identity or consumed setup state, and guard that table SQL stays in the store. See ADR 0240 and the 2026-12-03 progress entry.

- **A425 — Keep the architecture map to one current structural snapshot (complete, documentation):** replace the duplicated stale PR/source graph chronology with the exact measured PR #84 candidate, retain historical deltas only in the append-only progress log, and refresh the affected GitHub App module sizes after A423. Re-run the Python and Sites Worker graph guards and preserve the source-versus-live boundary. See the 2026-12-03 progress entry.

- **A424 — Refresh owner-scoped GitHub and training readiness evidence (complete, evidence):** read the deployed connection status, repository list, and training list without provider status synchronization. Record the live `GITHUB_APP_NOT_CONFIGURED` blocker, empty repository list, three registrations (one `can_prepare=true`), and four existing Modal runs still projected as `dispatching / cleanup_state=unknown`. Keep A326 open; do not infer provider cleanup or trigger a potentially billed status call. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A423 — Enforce GitHub installation capacity when OAuth completes (complete, source):** the setup-time count was only a preflight; overlapping callbacks could exceed the 20-installation bound and make all owner installation reads fail closed. Put the capacity predicate in the atomic one-use completion claim, allow idempotent reconnects for an already-owned installation, and return the existing limit error when a new installation cannot fit. A regression reproduces 19 existing installs plus two pending callbacks. See ADR 0239 and the 2026-12-03 progress entry.

- **A422 — Refresh the exact PR #84 architecture map after Gateway test reorganization (complete, evidence):** remeasure the reusable Python, Gateway, and Sites Worker runtime graphs at the current product source; refresh named Gateway ownership-test sizes; record that test-only changes do not alter runtime graphs; and retain source/deployment separation. See the 2026-12-03 progress entry.

- **A421 — Separate deployment environment contracts from Settings ownership tests (complete, test organization):** move the exact deployment-template inventory, secret-placeholder parser, and deployment-only environment assertions into a cohesive test module; register it in Gateway API contract CI; preserve every assertion and leave runtime behavior unchanged. See ADR 0238 and the 2026-12-03 progress entry.

- **A420 — Separate process-environment ownership tests from Settings contracts (complete, test organization):** move scanner, alias, wrapper and environment-owner tests into a dedicated module; keep scanner code in its shared support owner; preserve assertions and add the new module to Gateway API contract CI. See ADR 0237 and the 2026-12-03 progress entry.

- **A419 — Split Gateway workload-registry ownership tests by domain (complete, test organization):** move registry model/loader ownership, environment access, source precedence, local CPU policy path, and OAuth-scope ownership contracts out of the broad configuration test module; put the environment AST scanner in one shared test-support owner; retain all assertions and assign the new suite to Gateway API contract CI. See ADR 0236 and the 2026-12-03 progress entry.

- **A418 — Reconfirm the Modal list projection without provider calls (complete, evidence):** refresh owner-scoped `training_list` only and preserve the result that the four existing MAP runs remain `dispatching` with cleanup unknown. Do not claim provider-side state or invoke potentially billed Modal status synchronization. A326 remains open. See the 2026-12-03 progress entry.

- **A417 — Keep all-repository candidate and live GitHub readiness distinct (complete, evidence/docs):** rerun the owner-scoped connection read and exact-head CI after the status-contract correction; record that all current checks pass while the production App remains unconfigured and PR #84 has no review decision. Do not imply that private-source access is active. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A416 — Refresh All repositories live readiness and exact-head evidence (complete, evidence):** verify the owner-scoped GitHub App connection and PR #84 checks at the exact current head. Keep source support distinct from the live Site; record the unavailable production prerequisite and any review-tool limitation without claiming the scan passed. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A414 — Separate Gateway HTTP-route ownership checks from configuration ownership tests (complete, test organization):** move the six route-composition assertions and their route-discovery helper into `gateway/tests/test_http_route_ownership.py`, keep Gateway environment/configuration checks in `test_configuration_ownership.py`, and run both suites in Gateway CI. Preserve assertions and runtime behavior. See ADR 0234 and the 2026-12-03 progress entry.

- **A415 — Make Gateway CI test ownership explicit (complete, test organization):** define one manifest per routine Gateway CI suite and a documented opt-in manifest; assign every Gateway test module exactly once; enforce the assignment and workflow references in a structural contract. Preserve isolation boundaries and keep infrastructure-destructive tests opt-in. Exact-head PR #84 CI passed for Gateway API, PostgreSQL, and provider-runtime suites. See ADR 0235 and the 2026-12-03 progress entry.

- **A413 — Identify the missing production GitHub App configuration (complete, evidence/docs):** compare the owner-scoped MCP blocker against a value-redacted Sites production variable inventory and the source-owned required setting contract. Record missing setting names only, update setup guidance, and preserve the no-secret-output boundary. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A412 — Align owner-selected source language with All repositories access (complete, documentation):** describe source choice as a per-experiment user decision over repositories covered by connected GitHub App installations and current linked-user access. State that an All repositories installation removes per-repository installation selection while commit pinning and execution-profile validation remain per experiment. Refresh the live connection blocker separately from the candidate contract. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A411 — Split GitHub repository-access tests by contract (complete, test organization):** move source authorization, all-repository access, scoped-token, refresh, and multi-installation cases into a dedicated integration test; share only the fixtures they need. Preserve every assertion and ensure test support is excluded from the Worker runtime bundle. See ADR 0233 and the 2026-12-03 progress entry.

- **A410 — Centralize GitHub installation capacity reads (complete, source):** move the setup-time installation count query into the installation store, prevent connection orchestration from querying that table for capacity, and test that an owner at the bound creates no setup intent. Keep the existing bound, error, and all-or-selected access contract. See ADR 0232 and the 2026-12-03 progress entry.

- **A409 — Refresh exact PR and live GitHub readiness evidence (complete, evidence):** check all PR #84 Actions at its exact head and use the authenticated production MCP's read-only `github_connection_status` to establish current App readiness. Keep all-repository candidate support distinct from an installed/authorized production App. See the 2026-12-03 progress entry and `docs/STATUS.md`.

- **A408 — Separate GitHub App configuration and installation reads (complete, source):** move composed App/OAuth/vault readiness and owner-scoped installation queries into narrow owners; migrate callers directly; enforce the dependency direction. Preserve all-or-selected access, exact-repository read-token scope, and live authorization behavior. See ADR 0231 and the 2026-12-03 progress entry.

- **A407 — Separate GitHub App connection lifecycle from repository source access (complete, source):** move linked-user token refresh/identity checks, live repository authorization, bounded listing, and exact-repository token minting to `github_app_repository_access.js`; migrate MCP/tool callers and integration imports; enforce one-way module ownership. Preserve the existing all-or-selected access contract and exact read-token scope. See ADR 0230 and the 2026-12-03 progress entry.

- **A406 — Refresh the exact-head architecture map after A405 (complete, evidence):** remeasure the Python, Gateway, and Sites Worker graphs and current cohesion hotspots at PR #84 head `a8f0c716`; correct stale “current head” and test-suite labels, and record A405's four added Worker import edges. See the 2026-12-03 progress entry.

- **A405 — Separate GPU workload admission from monetary budget policy (complete, source):** give the environment kill switch plus D1 workspace gate one owner in `modal_gpu_policy.js`; remove admission reads from the provider-budget read model and its assessment; make capabilities and prepare/status/submit combine budget and admission independently; keep legacy output aliases for compatibility; and keep the D1 gate in the atomic reservation SQL. MCP guidance now treats `providers[].enabled` and `ready_to_prepare` as readiness signals. See ADR 0229 and the 2026-12-03 progress entry.

- **A404 — Reconfirm the live Modal run-list discrepancy without provider calls (complete, evidence):** read owner-scoped `training_list` only; record that the four persisted Modal runs still project as `dispatching` with cleanup unknown, while keeping prior same-run observations distinct. No status polling, provider call, cleanup, or replacement submission. A326 remains open. See the 2026-12-03 progress entry.

- **A403 — Refresh exact-head architecture graph and hotspot evidence (complete, evidence):** remeasure Python core, Gateway, and Sites Worker graphs plus named module/test line counts at PR #84 head `0d86c067`; retain analyzer scope and distinguish the Draft candidate from live deployment. See the 2026-12-03 progress entry.

- **A402 — Name GitHub App installation coverage accurately in capabilities (complete, source):** replace the stale selected-repository-only capability value with a mode-neutral installation-coverage value, retain actual all-or-selected scope in connection status, and guard the public projection. See ADR 0228 and the 2026-12-03 progress entry.

- **A401 — Route remaining artifact-filesystem simulations through the shared fixture owner (complete, source):** migrate capacity monitor, local admission, and readiness tests to `stat_with_distinct_artifact_device`, and extend the architecture guard to reject copied device simulations. See ADR 0227 and the 2026-12-03 progress entry.

- **A400 — Give the dedicated artifact-filesystem test fixture one owner (complete, source):** migrate in-process and isolated worker tests to one narrow test-support module, remove copies from the prior fixture owner and test modules, guard against reintroducing duplicates, and add the direct artifact-storage suite to Gateway CI. See ADR 0226 and the 2026-12-03 progress entry.

- **A399 — Reconfirm live GitHub App readiness after all-repository source changes (complete, evidence):** call only the owner-scoped read-only connection-status tool and preserve the current live blocker separately from PR candidate support. See the 2026-12-03 progress entry.

- **A398 — Refresh the architecture map after direct GPU policy binding (complete, evidence):** measure the exact PR #84 source head after A397, record graph and dispatch hotspot counts, and identify the direct policy-owner injection boundary. See the 2026-12-03 progress entry.

- **A397 — Bind Modal GPU evidence at the Worker composition root (complete, source):** remove the unused forwarding exports through experiment and MCP dispatch, import the policy-owned reader directly from `index.js`, and use its owner name in the injected service contract. Keep the module boundary in the architecture guard. See ADR 0225 and the 2026-12-03 progress entry.

- **A396 — Record independent Security Review for PR #84 (complete, evidence):** review the exact code candidate `d17be5e1` against PR #84's base, focusing on all-repository installation scope, linked-user access, token restrictions, and the latest module-boundary refactors. No actionable issue was found. This is not a GitHub approval, merge, deployment, or live authorization. See the 2026-12-03 progress entry.

- **A395 — Refresh the architecture map after forwarding-export removal (complete, evidence):** measure the exact PR #84 head after A394, update contract ownership notes and the Worker graph/hotspot source stamp. See the 2026-12-03 progress entry.

- **A394 — Remove internal Worker forwarding exports (complete, source):** move input normalization and MCP result contract consumers to their actual owner modules, remove three unused forwarding exports, and guard the import ownership. Preserve the MCP and experiment input contracts. See ADR 0224 and the 2026-12-03 progress entry.

- **A393 — Refresh the architecture map after GitHub boundary cleanup (complete, evidence):** measure the exact PR #84 head after A392, update the Worker graph and the changed module size, and retain prior measurements as dated evidence. See the 2026-12-03 progress entry.

- **A392 — Remove lower-level GitHub capability re-exports (complete, source):**
  have OAuth routes, external MCP OAuth, and focused tests import JWT,
  Installation API, user identity, and token-vault capabilities from their
  owning modules; remove the shallow re-exports from connection orchestration
  and guard the boundary. Preserve all-repository and selected-repository
  source semantics. See ADR 0223 and the 2026-12-03 progress entry.

- **A391 — Refresh the architecture map at the exact PR #84 source (complete, evidence):** remeasure the reachable Worker graph and named Site/Python/Gateway/Modal hotspots at the exact candidate head, record A390's graph delta, and confirm unaffected runtime roots match the PR base. See the 2026-12-03 progress entry.

- **A390 — Give GitHub repository identity syntax one owner (complete, source):** centralize GitHub owner, repository, full-name and exact metadata-path validation; migrate source registration, access checks, OAuth path fencing, App token minting and API response validation; preserve operation error semantics and reject grammar drift in architecture checks. See ADR 0222 and the 2026-12-03 progress entry.

- **A389 — Recheck the persisted Modal training projection without provider calls (complete, evidence):** repeat the owner-scoped `training_list` read after the earlier same-run status reads. Record whether the four existing runs still disagree with terminal provider observations, without polling/reconciling or changing provider resources. Keep A326 open because a list read cannot prove current provider cleanup. See the 2026-12-03 progress entry.

- **A388 — Keep live MCP catalog and candidate tool contracts distinct (complete, evidence):** compare the connected production MCP catalog and read-only capability/connection responses against the exact PR #84 candidate. Record that production still exposes legacy Colab connection tools and returns the older GitHub setup response, while the candidate removes Colab from new execution and returns explicit all-repository setup guidance. Do not present candidate behavior as live; keep the production GitHub App and owner-selected execution blockers explicit. See the 2026-12-03 progress entry.

- **A387 — Make All repositories usable without full-list enumeration (complete, source):** separate bounded repository discovery from authorization of a user-named repository. Verify the linked user's exact repo access and the connected installation's exact scope, preserve selected-installation repository IDs, and mint only a one-repository read token. All-mode OAuth completion must not fail because the account exceeds the listing cap. See ADR 0221 and the 2026-12-03 progress entry. Runtime release remains pending.

- **A386 — Refresh live owner-source and provider capability evidence (complete, evidence):** read the deployed owner-scoped capability and GitHub connection status without preparing or submitting an experiment. Record current owner authorization separately from GitHub App readiness, and distinguish Modal GPU admission from the four fixed workload routes. See the 2026-12-03 progress entry.

- **A385 — Explain all-repository access versus experiment registration (complete, documentation):** make clear that All repositories is the installation-wide private-source permission, while `training_register` pins a source commit for one experiment and does not create a permanent repository allowlist. Document natural-language selection/internal IDs and state that source access does not imply arbitrary-code execution or live GPU admission. See the 2026-12-03 progress entry.

- **A384 — Reconcile live GitHub connection readiness (complete, evidence):** call the deployed, read-only `github_connection_status` tool and record its authoritative configuration state without exposing installation IDs or credentials. The current Site returns `GITHUB_APP_NOT_CONFIGURED`, so live private-source access is not ready regardless of PR #81's source support. See the 2026-12-03 progress entry; GitHub App setup remains an explicit external configuration step.

- **A383 — Refresh live Sites release and anonymous-auth evidence (complete, evidence):** read the current published Site metadata and latest saved-version provenance, then send a read-only MCP request with a synthetic non-owner identity without credentials. Record the active/public release separately from PR #81 and treat the HTTP 401 at the Sites sign-in edge as anonymous-rejection evidence only. A324 stays open pending trusted identity-header integrity evidence or a separately authenticated non-owner spoof test. See the 2026-12-03 progress entry.

- **A382 — Restore status and D1 contract checks after refactors (complete, source/docs):** make the status page follow ADR 0181 by linking to live PR state rather than copying mutable Draft/head/check snapshots; update the full migration replay test to assert that migration 0050 moves encrypted user tokens to `github_owner_identities` and leaves per-installation rows normalized. Focused tests and exact-head CI pass on `f6fc7022`; see the 2026-12-03 progress entry.

- **A381 — Align GitHub source authority policy with all-repository installations (complete, policy):** define access as the live intersection of connected App installation coverage and the linked user's GitHub access. State that All repositories covers current and future repositories without per-repository installation selection, while selected mode remains narrower and read tokens remain exact-repository/read-only. Update normative agent and repository policies and assert the contract. See ADR 0219 and the 2026-12-03 progress entry. Runtime behavior is unchanged; migration 0050 and the Site release remain pending.

- **A380 — Refresh current release and architecture evidence after GitHub ownership work (complete, evidence):** use the live PR API, exact-head Actions/status lookup, current local test output, and Worker graph to refresh `docs/STATUS.md` and `repository-map.md`. Keep historical provider evidence dated, distinguish the PR head from deployed source, and record missing hosted CI/security review rather than infer success. See the 2026-12-03 progress entry.

- **A379 — Give GitHub repository listing bounds one policy owner (complete, source):** centralize page size and per-installation/per-owner repository ceilings used by GitHub App listing, linked-user access listing, and their union. Preserve bounded requests and fail-closed over-limit behavior while preventing the same numerical limit from drifting across modules. See ADR 0218 and the 2026-12-03 progress entry.

- **A378 — Link multiple GitHub App installations to one owner identity (complete, source):** let one Sites owner connect their personal account and the organizations they administer, including **All repositories** for private, current, and future repositories in each installation. Store the linked GitHub OAuth identity/token once per owner and each App installation separately; discover the union of live installation/user-access intersections and mint only exact-repository read tokens. Retain selected-installation scope, cross-owner identity checks, bounded listings, and disconnect-all semantics. Add an append-only migration and integration coverage. See ADR 0217. The migration is not applied and the Site is not deployed.

- **A377 — Support all-repository read-only GitHub App installations (complete, source):** distinguish installation-wide read availability from per-source authorization. Enumerate the live intersection of installation repositories and current linked-user access, but mint a one-repository read token for source operations; preserve selected-mode behavior and all existing D1 bindings with an append-only migration. Keep MCP descriptions, OAuth completion copy, and setup instructions explicit that all-repository read access does not register or authorize execution of a source. See ADR 0216 and the 2026-12-03 progress entries. The migration and Site deployment are not yet applied.

- **A376 — Route Gateway RunPod lease finalization through its coordinator (complete, source):** make `RunPodAccountLeaseCoordinator` the only worker-facing caller of `ProviderAccountLeaseStore` operations, including pre-submission abort and cleanup-confirmed completion. Preserve the atomic cross-table transaction and resource/lease identity checks. Add a repository-wide architecture guard. See ADR 0215 and the 2026-12-02 progress entry.

- **A375 — Share Gateway short-run runtime bounds (complete, source):** use one 1–3600 second constraint for service/API prepare inputs and registered workload configuration while preserving defaults and field roles. Keep persisted `PlanV2`'s 24-hour runtime separate. See ADR 0214 and the 2026-12-02 progress entry.

- **A374 — Centralize Gateway provider-active run states (complete, source):** name and share the `submitting`/`submit_unknown`/`running` subset across worker claiming, provider-account lease queries, submit idempotency, and delegated submission validation. Keep queue and terminal states distinct. See ADR 0213 and the 2026-12-02 progress entry.

- **A373 — Share Gateway workload field bounds (complete, source):** use the common workload-key minimum/maximum in prepare, list-filter, and persisted-plan schemas. Preserve requiredness, optionality, defaults, and model responsibilities. See ADR 0212 and the 2026-12-02 progress entry.

- **A372 — Align backup quiescence with Gateway run states (complete, source):** build the backup's `NOT IN` list from the Gateway state owner and test the static PostgreSQL slot-release function against that owner. Keep SQL DDL deployable without an application-runtime import and do not apply or rewrite database functions in this batch. See ADR 0211 and the 2026-12-02 progress entry.

- **A371 — Share Gateway prepare field constraints (complete, source):** centralize the duplicated max-cost string grammar and idempotency-key syntax/length limits consumed by the service and ChatGPT-facing prepare models. Preserve each model's defaults and distinct fields. See ADR 0210 and the 2026-12-02 progress entry.

- **A370 — Give Gateway-owned experiment run states one authority (complete, source):** centralize Gateway run-state values and terminal membership across the typed list-input schema, service/MCP lifecycle checks, slot release, artifact pruning, delegated approval, and provider-account lease completion. Keep provider observations and cross-runtime lifecycle states distinct. See ADR 0209 and the 2026-12-02 progress entry.

- **A369 — Migrate Gateway namespace/name checks to the generated contract (complete, source):** route Gateway plan/artifact/MCP/workload repository fields through the existing cross-runtime owner, with a generated Pydantic-compatible field pattern and exact end-of-input tests. Keep GitHub-specific and path-component grammars separate. See ADR 0208 and the 2026-12-02 progress entry.

- **A368 — Share bounded text validation across authorization envelopes (complete, source):** centralize the identical length, control-character, and outer-whitespace predicate used by Paid and Credit verifiers while retaining field-specific errors. See ADR 0207 and the 2026-12-02 progress entry.

- **A367 — Give authorization issuer IDs one lexical owner (complete, source):** share the issuer grammar across Paid/Credit signature verification and Paid authorization persistence, including both namespaced signing-key patterns. Keep authorization IDs and other identifier domains separate. See ADR 0206 and the 2026-12-02 progress entry.

- **A366 — Share canonical USD amount parsing across authorization envelopes (complete, source):** centralize the exact nonnegative decimal-string grammar and conversion while retaining paid-positive and credit-zero business rules in their verifiers. See ADR 0205 and the 2026-12-02 progress entry.

- **A365 — Give Gateway artifact IDs one lexical owner (complete, source):** use one artifact identity contract across private artifact storage, backup verification, Pydantic artifact metadata, and MCP artifact input. Preserve the existing accepted syntax, keep unrelated identifier domains separate, and guard every consumer. See ADR 0204 and the 2026-12-02 progress entries.

- **A363 — Give Gateway authorization identifiers one lexical owner (complete, source):** centralize the exact bounded authorization-ID grammar used by paid-authorization persistence and RunPod account-lease admission, binding, finalization, and release. Make lease release apply the same validation as reservation, and guard the shared owner across consumers. Keep Sites one-use delegation IDs and other identifier domains separate. See ADR 0202 and the 2026-12-02 progress entry.

- **A362 — Give cross-runtime namespace/name identifiers one grammar authority (complete, source):** define the shared broad identifier grammar once, generate Python core, Sites Worker, and Modal runtime matchers/schema pattern, and migrate same-semantics consumers. Keep stricter GitHub repository-name validation and path-component grammars separate. Generate the artifact-reference contract from the shared authority and add exact cross-runtime conformance. See ADR 0201 and the 2026-12-02 progress entry.

- **A361 — Give Gateway settings validation explicit domain owners (complete, source):** keep `Settings.validate()` as the stable ordered entry point while grouping client-IP, endpoint/storage, limits, cryptographic keys, provider evidence, and provider execution checks into private methods. Preserve check and error order. Guard the composition and update existing ownership tests. See ADR 0200 and the 2026-12-02 progress entry.

- **A360 — Give comma-separated Gateway settings one normalizer (complete, source):** route subject, Hugging Face repository/Space allowlists, trusted proxy CIDRs, and candidate-receipt signing key IDs through one pure trim/split/empty-filter function. Preserve order and duplicates; keep each field's domain validation separate. Add a source ownership regression. See ADR 0199 and the 2026-12-02 progress entry.

- **A359 — Confine Gateway process-environment access to its entry point (complete, test):** strengthen the configuration ownership guard so it enumerates direct and imported `os.environ`/`getenv` access forms and requires every access in `config.py` to remain inside `Settings.from_env()`. Keep `Settings.from_environment(mapping)` independent of process-global state. See ADR 0198 and the 2026-12-02 progress entry.

- **A358 — Separate Gateway settings parsing from process-global environment access (complete, source):** make `Settings.from_environment(mapping)` the parser owner and retain `Settings.from_env()` as the unchanged process entry point. Extend the configuration ownership guard to follow environment mapping aliases and require only the wrapper to read `os.environ`. Preserve parsing, validation, error, and secret-redaction behavior. See ADR 0197 and the 2026-12-02 progress entry.

- **A357 — Refresh architecture evidence after Gateway artifact-capacity extraction (complete, evidence):** remeasure the Python core, Gateway, and Sites Worker dependency graphs and module/test line counts at PR #81 product source `03eb82a8`; correct the source revision, Gateway graph counts, and ownership inventory. Keep the A347 snapshot as historical progress evidence. See the 2026-12-02 progress entry.

- **A356 — Give artifact-capacity environment parsing one owner (complete, source):** parse the shared artifact root and minimum-free-space settings once in `ArtifactCapacitySettings`, consumed by both Gateway Settings and the restricted capacity monitor. Preserve monitor alert output for malformed values and keep filesystem readiness/write validation separate. Guard the exact environment-reader owner. See ADR 0196 and the 2026-12-02 progress entry.

- **A353 — Give candidate-receipt signing-key ID normalization one owner (complete, source):** combine the retained singular compatibility ID and configured ID tuple once, preserving order and duplicate-elimination semantics; use that projection for validation and signer selection, and guard against reimplemented normalization. See ADR 0193 and the 2026-12-02 progress entry.

- **A352 — Remove the deprecated empty worker environment template (complete, source):** delete the unreferenced example that contains no settings and explicitly says not to install it. Require the exact deployment-template inventory to reject its return; keep historical upgrade notes and leave the separate Legacy Gateway retirement decision open. See ADR 0192 and the 2026-12-02 progress entry.

- **A350 — Give canonical provider identifier syntax one owner (complete, source):** centralize the exact plan/authorization/adapter grammar in `gpu_control.validation`, migrate its callers, and guard against duplicate regexes. Keep capability evidence's stricter grammar local because its accepted language differs. See ADR 0190 and the 2026-12-02 progress entry.

- **A349 — Give Python provider adapter identity checks one owner (complete, source):** unify adapter-name validation, plan/receipt binding, and provider job-ID validation in `gpu_control.providers.base`; migrate lifecycle and result-capture callers, remove duplicate helpers, and test the stricter shared acceptance contract. See ADR 0189 and the 2026-12-02 progress entry.

- **A348 — Close the control-text architecture guard gap (complete, test):** an independent review showed alternate `str.isprintable()` and regex checks could bypass the existing `ord()` guard. Reject alternate control-character implementations and add a synthetic regression case. See the 2026-12-02 progress entry.

- **A347 — Refresh architecture complexity evidence at the current source head (complete, evidence):** replace stale module/test line counts, remove references to the deleted Colab lifecycle module, and record that Sites uses shared server-rendered HTML rather than a component UI/design system. Verify each measurement from the current PR product source; no runtime code changes. See the 2026-12-02 progress entry.

- **A346 — Reuse the shared text owner in capability/workload contracts (complete, source):** migrate capability evidence and workload requirements checks with exact shared lexical semantics; keep uniqueness, tuple shape, domain errors, and fields with different accepted text locally owned. Guard against local character checks. See ADR 0188 and the 2026-12-02 progress entry.

- **A345 — Give shared authorization text checks the same lexical owner (complete, source):** extend `gpu_control.text_contract` with an optional length bound and migrate paid/human authorization wrappers without adding arbitrary limits; preserve domain exceptions and leave differing repository-security text semantics intact. Extend the AST ownership guard. See ADR 0187 and the 2026-12-02 progress entry.

- **A344 — Give bounded control-plane text validation one owner (complete, source):** migrate exact-semantics execution, result, provider-controller, finalization, and RunPod reconciliation checks to `gpu_control.text_contract`; retain each caller's domain exception contract and remove local character/length implementations. Add an architecture guard against duplicate ownership. See ADR 0186 and the 2026-12-02 progress entry.

- **A343 — Guard the terminal training projection owner (complete, architecture test):** assert the public terminal projection has exactly one Worker implementation and that live status plus persisted run reads consume it. Keep behavior in integration tests; this guard protects the ownership rule from duplicate reimplementation. See the 2026-12-02 progress entry.

- **A342 — Give terminal training projection one owner (complete, source):** route live provider terminal responses and persisted owner-run reads through one pure rule for `cleanup_pending`, while keeping durable verification and result gating in their existing owners. Cover unverified provider `confirmed` claims and both list/status paths. See ADR 0185 and the 2026-12-02 progress entry.

- **A341 — Lock failed-run cleanup-pending projection (complete, source test):** reproduce a failed terminal Modal observation with unknown cleanup; require exact status and owner run list to agree on `cleanup_pending` and keep failure/checkpoint details hidden until cleanup is confirmed. See the 2026-12-02 progress entry.

- **A339 — Share the canonical RunPod result-test plan (complete, test-only):** replace identical plan constructors in result-capture and result-finalization tests with one typed fixture builder. Keep scenario-specific lifecycle and artifact assertions local to each test module; no runtime contract changes. See the 2026-12-02 progress entry.

- **A338 — Re-run full candidate verification after the release-evidence refresh (complete, local):** run the complete Sites and Python suites, generated-contract/artifact validation, Worker/Modal artifact build, and append-only D1 migration checks at the current PR head. Keep hosted security proof, Modal resource cleanup, independent review, and deployment acceptance as separate open gates. See the 2026-12-02 progress entry.

- **A337 — Refresh Colab retirement and PR release evidence (complete, read-only):** confirm the deployed pre-PR tool catalog still exposes the old Colab surface; query the capability and owner-scoped run list without executing or changing provider state. Record that OAuth is unconfigured, no Google API was called, the GPU Control run list is empty, and Google-side runtimes remain unknown. Refresh the single release snapshot and exact-head CI links. Keep the source retirement separate from deployment. See the 2026-12-02 progress entry.

- **A336 — Use the Azure Ubuntu mirror for the RunPod canary image (complete):** HTTPS access to Canonical archive endpoints still failed on GitHub Actions. Switch only the Ubuntu archive host in the pinned canary image, preserving the CUDA base digest, package set, workload, and main-only image-publish boundary. Local linux/amd64 image build, container import check, Dockerfile check, diff check, and exact-head CI pass; the PR `publish-image` job remains skipped. No image was published and no provider was contacted. See the 2026-12-01 progress entry.

- **A334 — Record the public Sites identity contract boundary (evidence captured):** keep A324 open after checking the current OpenAI Sites docs: they document forwarding email/full name, not the integrity of `oai-authenticated-user-id`; SIWC bypass requests carry no visitor identity. Preserve the requirement for either an authoritative integrity guarantee or a separately authenticated non-owner spoof test. See the 2026-12-01 progress entry.

- **A333 — Synchronize the single release snapshot with the tested product source (source implemented):** update the stable product-code SHA and Worker graph counts after A332; remove mutable PR/review state duplicated in setup/README/status prose; keep GitHub as authority for current PR relationship and CI. Preserve dated hosted evidence and unresolved A324/A326 gates. See the 2026-12-01 progress entry.

- **A332 — Reuse strict JSON byte parsing for training and RunPod evidence (source implemented):** route the pinned training manifest and dependency-lock UTF-8 decoding, plus RunPod completion marker JSON syntax, through `json_codec.js`. Keep manifest/lock validation, canonical marker byte equality, bounds, identity checks, and stable domain errors in their current owners. Extend the Worker architecture guard and malformed-byte regressions. See ADR 0033 and the 2026-12-01 progress entry.

- **A331 — Reuse the canonical Sites JSON codec for GitHub responses (source implemented):** route GitHub OAuth/App response parsing and authenticated source-read parsing through `json_codec.js`, while keeping each caller's body limit and domain error mapping. Keep response-byte acquisition in `http_response_body.js`; do not merge distinct OAuth/source-request semantics. Extend focused regression coverage and update the architecture map. See ADRs 0033 and 0184 and the 2026-12-01 progress entry.

- **A330 — Align configuration inventory status with existing guards (source implemented):** record the exact MAP/owner profile projection tests, Kaggle child-process key-set and ownership checks, and completed workflow-variable inventory under A313. Keep dynamic arbitrary-key dataflow, deployment ownership, and hosted resource state explicitly out of scope. This prevents completed source checks from being repeated while preserving the remaining A11 work. See the 2026-12-01 progress entry and ADR 0060.

- **A298 — Publish ZeroGPU receipts first observed by status polling (source implemented):** re-derive the existing run-bound callback capability for eligible submitted HF runs until the write-once D1 receipt exists; pass it only through the authenticated adapter and publish terminal results returned by normal status/result polling. The provider handle and MCP response never contain the capability. This closes the adapter-response-loss window when a later poll first sees terminal state; it cannot recover a result lost by the Space before any poll observes it. Independent read-only security review found no issues. Exact-head CI passes on `c9170fd9e22107792900a93468a8d5dc7bcedf60` (CI 46612785910, provider/Gateway contracts 46612785909, Project bridge 46612785943). Migration deployment and live acceptance remain outstanding. See ADR 0167.

- **A299 — Refresh the candidate Worker graph snapshot (complete):** remeasure the exact PR #81 runtime graph after A298 and update the repository map and progress ledger. The candidate now has 101 reachable runtime modules and 370 static import edges, with no cycles. This source measurement does not establish the deployed graph. See the 2026-12-01 progress entry.

- **A300 — Remove the unused mixed Gateway environment template (complete):** delete `gateway/.env.example`, which had no current consumer and duplicated API, worker, and provider settings now split across `gateway/deploy/` templates. Add a regression preventing its return; retain the real process-specific examples. This is a bounded cleanup and does not complete A11's broader inventory. See the 2026-12-01 progress entry.

- **A301 — Centralize the MAP corpus volume identity (superseded by A302):** make `map_training_configuration.py` the sole source owner for the MAP corpus volume name, alongside its existing app/function/checkpoint resource identities. ADR 0169 extends that owner across Worker and Modal from one generated contract. This does not inspect hosted Modal resources. See ADR 0168 and the 2026-12-01 progress entry.

- **A302 — Canonicalize MAP identity across Worker and Modal (source implemented):** define app/function/volume names once in `contracts/map-training-identity.json`, generate both runtimes, derive the same provider resource ID, and package the generated Python module into Modal function images. Sites freshness and cross-runtime tests plus Modal packaging tests cover the boundary. Source checks do not verify hosted resource state. See ADR 0169 and the 2026-12-01 progress entry.

- **A303 — Make the fixed RunPod endpoint catalog-owned (source implemented):** move the fixed endpoint ID into the existing cross-runtime provider catalog, have Worker and Modal consume its generated value, and remove the duplicate Sites environment setting. Preserve repository-state policy as a separate approval fact and test that it matches the runtime catalog. No provider account or endpoint was accessed. See ADR 0170 and the 2026-12-01 progress entry.

- **A304 — Keep Project Status synchronized with the candidate (complete for 2026-12-01):** refresh the single release-status record from live PR/ref/CI evidence, distinguish the product-code commit from a docs-only head, and keep deployed MCP observations explicitly pre-PR. Avoid repeating changing head and deployment claims in architecture records. See the 2026-12-01 progress entry.

- **A305 — Give paid Sites budget ceilings one catalog authority (source implemented):** move provider-specific monthly and per-run ceilings into the existing generated Provider Catalog; make D1-row validation, owner-training maxima, and MCP cost descriptions consume those values. Keep D1 as the runtime reservation/configuration authority, preserve narrower MAP lane bounds and applied migrations, and test that migration seeds/constraints match the catalog. See ADR 0171 and the 2026-12-01 progress entry.

- **A306 — Put included-quota zero-cost policy in the Provider Catalog (source implemented):** add Kaggle and Hugging Face ZeroGPU's zero monetary ceilings to that same catalog; validate D1 free-policy rows and capability amounts against it, while keeping provider compute quota separate and never enabling paid fallback. Preserve and test the append-only D1 migration. See ADR 0172 and the 2026-12-01 progress entry.

- **A307 — Route custom GitHub experiments through the training tools (source implemented):** make `experiment_prepare` state that it accepts registered fixed workloads only, and direct user-selected GitHub models through `training_register` → `training_prepare`. Keep `registration_id` agent-internal. Lock the routing guidance with an MCP tool-contract test so a repository argument on the fixed-workload schema is not mistaken for arbitrary-code admission. See ADR 0173 and the 2026-12-01 progress entry.

- **A308 — Inventory and guard Modal resource declaration owners (source implemented):** record the Sites, Provider Adapter, MAP, and isolated canary app/resource identities, including the intentional cross-boundary canary equality check. Add an AST ownership contract for Modal Apps, persistent Volumes, Dicts, and Secrets, while keeping runtime lookups and hosted account state distinct. See ADR 0174 and the 2026-12-01 progress entry.

- **A309 — Centralize Modal Provider Adapter resource identities (source implemented):** give the existing owner-training resource ID, derived App name, Volumes, Dicts, and Secrets one runtime owner; migrate declarations and in-package consumers; guard against duplicate resource-name literals. Preserve every hosted resource name and lookup/create option. See ADR 0175 and the 2026-12-01 progress entry.

- **A310 — Bind Modal declarations to their canonical names (source implemented):** verify that each Provider Adapter App, Volume, Dict, and Secret declaration uses its corresponding identity constant, in addition to prohibiting duplicate literals. See ADR 0175 and the 2026-12-01 progress entry.

- **A311 — Keep resource ownership documentation aligned with implementation (complete):** update the deployment/resource inventory and historical backlog summaries to name the current Modal Provider Adapter identity module and generated MAP identity contract as authorities. Preserve earlier ADRs as dated decisions. See the 2026-12-01 progress entry.

- **A312 — Restrict full Modal environment handoffs to domain parsers (source implemented):** inventory the five current callers that pass the whole process environment, resolve imported and assigned aliases in the AST guard, and reject undeclared receivers. Keep per-setting ownership and exact output projection contracts. This closes only the Modal adapter handoff slice of A11; deployment and CI variable inventory remains open. See ADR 0176 and the 2026-12-01 progress entry.

- **A313 — Inventory GitHub Actions environment values and scopes (source implemented):** make the workflow files the authority for CI-only values and require a complete test inventory of workflow/job/service/step scopes. Lock GitHub token consumers to source verification, sanitized issue reporting, and package publication; classify local test sentinels and database values as fixtures. The source test does not establish hosted GitHub policy or runtime token grants. This closes only the workflow-environment slice of A11; see ADR 0177 and the 2026-12-01 progress entry. Remaining deployment inventory covers hosted Sites bindings/environment revisions, GitHub effective grants, and Modal resources/secrets.
- **A316 — Validate the ChatGPT Sites deployment manifest contract (source implemented):** treat `sites/gpu-control-sites/.openai/hosting.json` as the authority for its Sites project ID, D1/R2 binding aliases, and MCP capability. Validate the exact supported shape and aliases as part of artifact validation, while keeping hosted resource IDs and runtime values explicitly external. Do not introduce Wrangler configuration to describe this product path. See ADR 0179 and the 2026-12-01 progress entry.
- **A317 — Guard Modal Secret attachment scope (source implemented):** inventory every non-test `app.function(secrets=...)` attachment and permit only the two Provider Adapter functions to receive the existing provider and adapter-auth Secrets. Keep resource names source-owned and hosted deployment state external. See ADR 0180 and the 2026-12-01 progress entry.

- **A318 — Refresh hosted GitHub policy evidence (complete, read-only):** record the current Actions token defaults, SHA-pinning setting, and `main` protection from the GitHub API without changing settings. Keep this platform evidence separate from source workflow contracts. See the 2026-12-01 progress entry.

- **A319 — Keep the current release snapshot synchronized (complete):** refresh the top-level status from the exact PR #81 and #72 heads, exact-head checks, and current GitHub policy evidence. Keep architecture-batch detail in the progress log and dated deployed behavior explicitly pre-PR. See the 2026-12-01 progress entry.

- **A320 — Refresh the Worker dependency graph snapshot (complete at source):** rerun the repository-owned graph analyzer at the latest product-code revision and synchronize the architecture map/status when reachable module or edge counts have drifted. Preserve the analyzer's static-import scope and do not infer hosted graph state. See the 2026-12-01 progress entry.

- **A321 — Remove self-staling PR state from Project Status (source implemented):** use the live GitHub PR for changing head/review/check state, and label repository-held observations as dated snapshots. Keep the product-code SHA and source/release boundary in `docs/STATUS.md`. See ADR 0181 and the 2026-12-01 progress entry.

- **A322 — Keep Project Status concise and preserve its evidence (complete):** move the repeated dated status history verbatim to a dated archive and make `docs/STATUS.md` a compact source/release snapshot with explicit live-state authority and verification boundaries. Keep batch detail in the append-only progress log. See ADR 0182 and the 2026-12-01 progress entry.

- **A323 — Classify source and hosted capability evidence separately (complete):** use the required state vocabulary for each provider and release component, retain observation dates, and show where current runtime state remains unknown. Historical live acceptance must not be presented as current availability. See the 2026-12-01 progress entry.

- **A324 — Establish Sites identity-header provenance (open, security follow-up):** obtain authoritative evidence that the deployed Sites boundary strips or overwrites client-supplied `oai-authenticated-user-id` before forwarding the trusted principal, or reproduce the boundary with a separately authenticated non-owner OAuth client and a forged owner header. The installed Sites skill describes a stable per-Site ID, but the public OpenAI docs omit it and neither source specifies spoof resistance. Do not mark owner isolation proven from anonymous rejection alone. Keep the review read-only and do not expose bearer tokens. See the 2026-12-01 and 2026-12-03 progress entries.

- **A325 — Keep README current-state claims subordinate to the release snapshot (complete):** replace stale PR #68/#72 and pre-retirement deployment claims with the current PR #81 source/deployment boundary, and label dated provider runs and limits as historical acceptance evidence. Point the setup guide at the current stacked candidate. Preserve historical run records. See the 2026-12-01 progress entry.

- **A326 — Reconcile the four existing Modal training projections (open, external cleanup evidence required):** source candidate projects persisted status consistently in `training_list` and same-run status. On 2026-12-02, same-run status polling returned two succeeded and two failed runs, all with `cleanup_state=unknown`; the list still showed all four as `dispatching`. Read-only `training_list` refreshes at 2026-12-03 00:21 UTC and 02:23 UTC, 2026-12-04 12:33 UTC, and 2026-12-04 22:40 UTC again showed four persisted records as `dispatching` with cleanup unknown. The latest read showed two additional registrations without an execution profile. The candidate is not deployed, so its source tests do not close this live discrepancy. Do not cancel, delete, or recreate provider resources until their current Modal identities and owner authorization for the exact operation are established. Do not report cleanup complete from result state alone. See the 2026-12-02, 2026-12-03, 2026-12-04, and 2026-12-05 progress entries.

- **A327 — Keep mutable PR evidence out of Project Status (complete):** remove copied PR heads, check counts/results, and review state from the current snapshot; link to GitHub for mutable state and retain only the stable product-code revision and release boundary. Add a regression test so future docs-only commits cannot make the status page stale by construction. See ADR 0183 and the 2026-12-01 progress entry.

- **A328 — Centralize the authenticated GitHub source-read boundary (source implemented):** route owner-selected repository metadata/commit reads and immutable manifest/lockfile reads through one GET-only helper for origin validation, token attachment, redirect denial, timeout, bounded bodies and JSON decoding. Keep source and manifest errors owned by their respective domains. Test credential confinement, request bounds, error mapping and the single transport owner. See ADR 0184 and the 2026-12-01 progress entry.

- **A329 — Refresh source and dependency-graph snapshots after the GitHub reader extraction (complete):** measure the exact product-code source, update the stable source identity and Worker module/edge counts, and account for the new module in the comparison with PR #72 base. Keep mutable PR head/check state on GitHub. See the 2026-12-01 progress entry.

- **A314 — Prevent RunPod canary checkout credential persistence (source implemented):** disable `actions/checkout` credential persistence in both PR build and manual main-only publish jobs, keeping the generated package-write token confined to the explicit GHCR login step. Test both scopes. No image was published and hosted token grants were not inspected. See ADR 0178 and the 2026-12-01 progress entry.

- **A296 — Persist ZeroGPU completion on the existing run ledger (source implemented):** ADR 0166 adds bounded receipt fields to the existing `gateway_delegated_plans` row, accepts a run-scoped HMAC-derived capability at the fixed Sites callback, and feeds the stored receipt through the existing Python normalizer. The Modal adapter sends it after the pinned Space evaluation call returns; no Space endpoint or second ledger is introduced. Invalid capabilities are HMAC-checked before D1 and redirect forwarding is disabled. Offline tests pass. Follow-up independent review confirmed the redirect and D1 amplification fixes and found no new issues. Exact-head CI passes on A297 (CI 46610543892, provider/Gateway contracts 46610544052, Project bridge 46610543914). Migration deployment and live post-deploy acceptance remain outstanding. Any lost receipt remains unresolved and must never resubmit; callback data does not prove cleanup.

- **A294 — Guide agents through unresolved run status (complete at source):** when `experiment_status` returns `PROVIDER_STATE_UNAVAILABLE`, retain the existing run identity, retry status or reconcile, and never submit a replacement. A tool-contract test locks this recovery guidance. The underlying ZeroGPU receipt can still be unrecoverable after Space restart. See ADR 0165 and the progress ledger.

- **A293 — Preserve typed ZeroGPU state errors in the submit journal (complete at source):** when a Space has lost an in-memory receipt during asynchronous submission, retain `provider_state_unavailable` in the durable Modal submit record while keeping the run uncertain. Status retry uses the same run and cannot trigger a second allocation. See ADR 0164 and the progress ledger.

- **A292 — Preserve uncertain Hugging Face ZeroGPU state (complete at source):** a missing in-memory Space receipt returns `unknown`, maps to the bounded `PROVIDER_STATE_UNAVAILABLE` MCP error, and cannot become terminal failure or trigger a replacement submission. ZeroGPU cancellation is explicitly unsupported in adapter behavior and the registered workload; its compatibility endpoint does not fabricate a cancelled result. Results remain process-memory-only, so a Space restart can leave a run unresolved. Durable receipt persistence is a separate design item and must not be inferred from this correction. See ADR 0163 and the progress ledger.

- **A284 — Gate local run outputs on terminal cleanup (complete at source):** `experiment_status` now withholds persisted results from active states even when cleanup is marked confirmed, and shares the successful-output predicate with the owner run list. The canonical lifecycle contract explicitly partitions provider observations into terminal and nonterminal states; generation fails if a future state is unclassified. Confirmed terminal failure diagnostics remain readable; artifact metadata remains success-only. See ADR 0155 and the progress ledger.

- **A285 — Gate direct artifact reads on successful cleanup (complete at source):** R2 chunk reads now consume the same successful-run readiness predicate as status and list, so a stale artifact reference cannot bypass pending cleanup. Preserve owner checks, immutable metadata and checksum verification. See ADR 0156 and the progress ledger.

- **A286 — Remove duplicate provider terminal-state decisions (complete at source):** delegated result/artifact reads, delegated list availability, RunPod lease recovery/cancellation, lease-release SQL, and reconciliation selection now use the generated provider terminal set. A Worker graph guard rejects duplicate JS arrays and SQL `IN` lists, including alternate order, comments, and trailing commas; training lifecycle states remain separate. See ADR 0157 and the progress ledger.

- **A287 — Give public run terminal states one authority (complete at source):** add a disjoint, exhaustive public terminal/nonterminal partition distinct from provider observation states, generate it for Worker and Modal, and use it for persisted delegated-response fallback. The architecture guard blocks duplicate public terminal arrays and SQL lists. `expired` stays a local public terminal state, not a provider observation. See ADR 0158 and the progress ledger.

- **A288 — Preserve legacy terminal training evidence (complete at source):** when an older training row contains a terminal result without the independent cleanup marker, project it as `cleanup_pending` with its execution state in both list and exact status. Continue withholding the result payload until cleanup is confirmed. No migration or provider call is required. See ADR 0159 and the progress ledger.

- **A289 — Keep owner-training budget readiness on one assessment (complete at source):** derive `provider_budget_policy_ready` from the validated Modal budget assessment rather than only the shared envelope state, so an incomplete Modal row cannot be reported ready for that lane. See ADR 0160 and the progress ledger.

- **A290 — Give concurrent owner-training reconciliation one ordering authority (complete at source):** move the stale-response comparison order out of `training_tools.js` into the generated lifecycle contract. Keep `uncertain` unordered, define terminal tie semantics, and verify Worker/Modal generated bindings. See ADR 0161 and the progress ledger.

- **A291 — Give training cancellation eligibility one authority (complete at source):** use the lifecycle contract for cancellable/pollable states across training status projection and provider delegation. A `cancel_requested` state remains pollable without offering a duplicate cancel action. See ADR 0162 and the progress ledger.

- **A283 — Give retired-provider compatibility one policy owner (complete at source):** centralize the retired Colab provider/workload identifiers, exact legacy tool names, and rejection predicates; route the MCP edge and internal guards through those predicates; make historical readers consume the same IDs; and add an architecture guard against duplicate runtime literals. Existing history remains read-only. See ADR 0154 and the progress ledger.

- **A282 — Gate retired-provider results on terminal state (complete at source):**
  historical Colab result payloads no longer become available from cleanup
  evidence alone. Require the persisted run to be terminal, cleanup to be
  confirmed, and a result payload to exist for both status availability and
  result reads. Keep the compatibility path owner-bound and provider-free. See
  ADR 0151 and the progress record.

- **A281 — Gate result and artifact visibility on terminal cleanup (complete at source):**
  withhold provider payloads from active status/result reads, require terminal
  cleanup for local and delegated results and artifacts, and derive list
  availability from the same cleanup evidence. Preserve status polling and
  same-run recovery. See ADR 0150 and the progress record.

- **A280 — Isolate retired Colab artifact reads (complete at source):** keep
  legacy object access in the common raw-R2 owner but name the reader for the
  historical Colab namespace, reject active artifact keys on that path, and
  remove its unreferenced writer. Preserve owner-scoped, checksum-verified
  history reads and existing D1 migrations. See ADR 0149 and the progress
  record.

- **A279 — Preserve cleanup evidence across conflicting terminal observations (complete):**
  retain the persisted cleanup value when a later provider response has weaker
  or equal-rank conflicting cleanup evidence, including across an execution
  state advance. Keep compatible result enrichment and fail closed on response
  overflow. The lifecycle generator also verifies that training cleanup states
  remain a subset of the public cleanup contract. See ADR 0148.

- **A278 — Keep lifecycle ordering in the shared contract (complete):** move
  provider and owner-training state sets/ranks into the canonical generated
  lifecycle contract, while keeping their distinct transition semantics.
  Worker and Modal generated contracts now share the same values; persistence
  modules consume them instead of maintaining local copies. See ADR 0147.

- **A277 — Keep delegated provider observations monotonic (complete):**
  compare-and-set owner-bound D1 observations so stale concurrent submit/status
  responses cannot regress provider state, terminal outcome, cleanup evidence,
  or saved results. Return the persisted view and preserve provider-handle
  upgrades. This closes the delegated D1 response-write boundary; A3 remains
  open for provider-side journal retention and background recovery. See ADR
  0146.

- **A276 — Atomically release unused training reservations after definite rejection (complete):**
  when Modal rejects the one-time submit before allocation because admission is
  disabled or authorization expired, atomically persist the rejection and
  release only the matching run's unused reservation. Status/list mark cleanup
  as not required, while a stale rejection cannot overwrite persisted provider
  observations/results or release their budget. Uncertain dispatch keeps its
  reservation. See ADR 0145.

- **A275 — Align ZeroGPU cancellation metadata with its adapter contract (complete):**
  mark the approved Hugging Face Space route as cancellable through its
  revision-pinned `/cancel` endpoint followed by terminal `/status` polling.
  Keep Kaggle's status-only limitation explicit and tell agents that pending is
  not proof of provider termination.

- **A274 — Distinguish malformed adapter responses from connection failure (complete):**
  expose a stable bounded
  `PROVIDER_ADAPTER_RESPONSE_INVALID` code for malformed, mismatched, or
  oversized adapter replies. Keep network/configuration failures mapped to
  `PROVIDER_ADAPTER_UNAVAILABLE`, authentication failures to
  `PROVIDER_ADAPTER_AUTH_FAILED`, and timeouts distinct. This improves future
  diagnosis; it does not establish the cause of historical live failures.

- **A273 — Keep owner-training reconciliation monotonic and result-safe (complete):**
  prevent concurrent provider polls from moving execution or cleanup evidence
  backward, preserve stronger cleanup evidence when a terminal result arrives,
  return the latest owner-bound D1 state after a stale poll loses the write, and
  withhold checkpoint, artifact, metrics, and logs until terminal cleanup is
  durably confirmed. This closes a bounded owner-training poll path; A3 remains
  open for cross-provider journal loss, response loss, and durable recovery.

- **A272 — Correct the candidate Worker graph measurement (complete):**
  rerun the graph guard against exact base and candidate commits, correct the
  candidate from 97 to 98 modules, and account for Colab modules removed and
  the two new runtime owners. Keep historical Python/Gateway graph measurements
  distinct from current candidate source.

- **A271 — Describe explicit multi-provider reconciliation accurately (complete):**
  remove the summary's claim that user-invoked reconciliation is scheduled, and
  lock the wording with a two-provider regression test. The tool remains an
  explicit owner-authenticated action, not a background job.

- **A270 — Mark superseded Colab claims in foundational architecture records (complete):**
  update the baseline lifecycle, run-state, conversation-first and
  selected-repository documents so historical Colab source work cannot be read
  as a current provider, rollout target, or active implementation. Preserve
  the historical implementation evidence and link the retirement decision.

- **A269 — Keep the current release snapshot aligned with the exact PR head (complete):**
  update the source/release status and A268 progress ledger after the latest
  documentation commit and exact-head CI, while keeping earlier source and
  production observations explicitly historical. This prevents the top-level
  status from saying CI is pending after it has passed. No release boundary or
  live provider state changed.

- **A262 — Give owner-training status and list one persisted-state projection (complete):**
  route both reads through one pure projection of provider results, observations,
  and cleanup evidence. Keep status-specific readiness and list-specific
  dispatching behavior at their callers. Cover dispatching, running,
  cleanup-pending, and confirmed terminal results with a migrated-D1 parity
  test. See ADR 0143.
- **A263 — Keep terminal training states in the projection owner (complete):**
  keep the canonical terminal-state set private and share its predicate between
  persisted-result validation, observation transitions, and owner-visible
  projection. Avoid a mutable exported set or second vocabulary in
  `training_plan_state`. See ADR 0143.
- **A264 — Project persisted dispatch rejection into the owner run list (complete):**
  make the shared projection include cancellation, rejection, dispatch, and
  expiry fallbacks, then supply the persisted rejection to the list query. This
  fixes the concrete case where `training_status` said `blocked` while
  `training_list` showed `dispatching`. Cover the state and reason in the
  migrated-D1 parity test. See ADR 0143.
- **A265 — Preserve the rejection reason at the status response boundary (complete):**
  surface a persisted training rejection as top-level `blocking_reason` and a
  user-readable summary, matching the result originally returned by submit.
  See ADR 0143.
- **A266 — Decode the retired Colab result envelope for historical reads (complete):**
  old successful Colab runs stored result fields directly in `machine_state`.
  Project only the historical result fields after verifying the owner-bound run,
  provider/workload identity, terminal state, and confirmed cleanup. Do not
  restore Colab execution or contact Google. See ADR 0144.
- **A267 — Share legacy Colab result availability across list and result reads (complete):**
  use the same historical-envelope decoder for `experiment_list` and
  `experiment_result`; do not advertise a result until cleanup is confirmed.
  This keeps the owner-facing list and retrieval contract consistent. See ADR
  0144.
- **A268 — Keep the architecture index and repository map aligned with Colab retirement (complete):**
  remove stale claims that Colab OAuth is an active consumer of shared Worker
  modules, remove obsolete setup/implementation instructions from the retired
  provider specification, mark the historical Colab ADRs superseded or
  archival, and make the four supported providers the only current architecture
  paths. Preserve the retirement rationale, decision links, and standalone-
  client boundary.

- **A261 — Remove retired Colab instructions from the operator Skill (completed):**
  update the discoverable Skill and reference so agents do not offer retired
  Colab tools or execution plans; replace tests that previously enforced those
  obsolete instructions with a regression check for the retired-provider rule.
- **A260 — Align owner-selected architecture criteria with Colab retirement (completed):**
  remove retired Colab from the current owner-selected acceptance criteria and
  keep historic implementation references explicitly historical. Remove the
  stale fixed Worker-setting count from the architecture map.
- **A259 — Make retired Colab configuration ownership explicit (completed):**
  remove obsolete Google Colab settings from the active ownership inventory,
  mark the historical token-encryption ADR superseded, and guard active Worker
  modules against reintroducing retired Colab setting reads. Preserve append-only
  migrations and historical run data.
- **A243 — Make Colab retirement the only current architecture plan (completed):** the
  implementation branch removed Colab execution but retained its internal
  schemas for hidden tools, while this branch's backlog still described Colab
  integration as future work. Remove inactive schema/annotation entries,
  retain old-name rejection and owner-scoped historical reads, and supersede
  active Colab plans. The full Sites suite and all nine exact-head checks pass
  at `8868a961`. No provider credential or runtime state changed.
  See ADR 0142 and the progress ledger.

- **A258 — Parse Gateway boolean settings strictly:** route all eight boolean
  environment settings through one `true`/`false` parser. Unset values keep
  their declared defaults; malformed or empty values fail startup without
  echoing input. A focused AST/runtime contract protects complete usage.
  Completed at source `6d67991`; local Gateway and package-boundary suites and
  all exact-head CI checks pass. See ADR 0141 and A258 progress.

- **A257 — Reject dormant Gateway PAID/CREDIT authorization settings:** remove
  the unconsumed trust-map fields from `Settings`; fail startup when their
  legacy environment variables are present. Retain the pure PAID/CREDIT
  verifiers as injected utilities, not runtime capabilities. Completed at
  source `2d7d09c4`; full Gateway, package-boundary, compileall, whitespace,
  and exact-head CI pass. See ADR 0140 and A257 progress.

- **A256 — Put Gateway worker cryptographic keys in one worker-only file:**
  keep Ed25519 private keys and the RunPod account-scope HMAC key in
  `worker-crypto.env`, loaded by the normal worker only. Add the missing HMAC
  setting to the template and expose the default maximum job estimate and
  Modal app name in `gateway.env.example`. Guard placement and defaults in the
  deployment contract. Local tests and exact-head CI pass at `1102af9f` (CI
  `46523596155`, Gateway `46523596108`, Project bridge `46523596221`). See
  ADR 0139 and A256 progress.

- **A255 — Keep Gateway process-environment reads in explicit owners:** extend
  configuration ownership tests so new direct or aliased `os.environ` and
  `os.getenv` reads cannot appear outside the existing Settings, workload,
  admission, and local subprocess environment owners. This closes the gap where
  only names already present in `Settings.from_env()` were protected. Full
  Gateway and package-boundary suites pass; focused ownership suite: 16 tests.
  Exact-head CI passed at `76f92586` (CI `46523890194`, Gateway
  `46523891770`, Project bridge `46523889645`). See ADR 0138 and A255 progress.

- **A254 — Isolate Gateway signing keys to the worker environment:** move
  candidate-receipt and provider-evidence private keys out of broad worker
  secret files into an optional root-owned `worker-crypto.env` loaded only by
  the normal worker. Keep the recovery supervisor, API, and one-shot units
  outside this environment boundary; preserve separate trust maps and key
  purposes. Gateway and package suites pass; exact-head CI passed at
  `dc1a063b`. The shared Docker socket means this is routine environment
  minimization, not hard compromise isolation. See ADR 0137 and A254 progress.

- **A253 — Give Gateway HMAC key decoding one owner:** share strict Base64
  decoding and the 32–4096-byte bound for provider-account-scope and Sites
  delegation keys while preserving purpose-specific errors and key-ID policy.
  Gateway suite: 620 passed, 26 skipped; package boundaries: 32 passed; graph:
  67 modules / 193 edges, acyclic. See ADR 0273 and A253 progress.

- **A252 — Give Gateway Ed25519 signing keys one loader:** use the same
  purpose-labelled parser for candidate-receipt and provider-evidence private
  keys. Keep key-ID scoping, trusted-key binding, and authorization policy at
  their distinct owners. The focused contract suite guards both settings
  paths. Gateway suite: 617 passed, 26 skipped; package boundaries: 32 passed;
  graph: 67 modules / 193 edges, acyclic. See ADR 0272 and A252 progress.

- **A251 — Give Gateway public-key maps one parser:** unify the repeated
  Ed25519 key-map JSON/PEM validation while retaining separate purpose-specific
  key-ID grammars and trust domains. A focused suite now guards validation
  cases and single ownership in Gateway CI. Gateway suite: 647 passed, 26
  skipped; graph: 67 modules / 193 edges, acyclic. See ADR 0271 and A251
  progress.

- **A250 — Keep provider behavior tests on the canonical runtime namespace:**
  Gateway behavior suites now import the Sites-owned provider runtime directly;
  only the isolated compatibility suite exercises the legacy aliases. It
  verifies all five import aliases in source and Gateway image layouts. Keep
  aliases until A4 resolves external Gateway callers. Gateway suite: 639
  passed, 26 skipped. See ADR 0270 and A250 progress.

- **A249 — Give external OIDC its own Gateway owner:** move remote JWT/JWKS
  verification, bounded OAuth responses, PKCE browser callback, and encrypted
  sessions behind `ExternalOIDC`; keep `Auth` as the mode/request composition
  facade and put Gateway cookie names in one owner. No external auth behavior
  or contract changes. Gateway suite: 638 passed, 26 skipped; package graph:
  66 modules/192 edges, acyclic. See ADR 0269 and A249 progress.

- **A248 — Align Gateway login-limit tests with owner-auth responsibility:**
  move the source/global password-login abuse tests to
  `test_local_owner_auth.py`, patch the owner-auth clock directly, remove
  unrelated OAuth imports, and include the new owner suite in Gateway CI.
  OAuth registration/grant tests remain with the protocol owner. Focused
  owner-auth/OAuth suites pass (11 tests); see ADR 0268 and A248 progress.

- **A247 — Separate Gateway owner authentication from OAuth protocol:**
  `LocalOwnerAuth` now owns bootstrap, password login limits and browser
  sessions; `LocalOAuth` owns public client registration, consent, PKCE and
  token lifecycle. `Auth` is the explicit composition point and HTTP routes
  call the matching owner. Opaque-token hashing also has one shared owner.
  Existing URLs, cookies, token behavior, persistence and external OIDC
  contracts are unchanged. The Gateway suite passes (607 passed, 26 skipped);
  package-boundary checks pass (30); the implementation graph is acyclic at
  64 modules/184 edges. Source is `fa623e2c`. See ADR 0267 and A247 progress.

- **A246 — Package the canonical workload registry in Gateway images:** the
  shared Sites/Modal Orbitune runtime imports generated `workload_registry.py`
  as a sibling module. Both Gateway image definitions now copy that file, and
  a container-layout import test protects the API and worker images. This
  fixes a reproduced import-time failure without duplicating registry data.
  Gateway suite passes 607 tests with 26 skips; package-boundary checks pass
  (29). See ADR 0266 and A246 progress.

- **A245 — Give run-intent and provider-lease matching one owner:** repeated
  identity, attempt, phase, token, and challenge-digest checks in lease read,
  transition, cleanup-finish, and pre-submission-abort operations now use the
  pure `provider_account_lease_binding.py` verifier. SQL locks and each
  lifecycle operation retain their distinct transaction semantics. Gateway
  suite passes 606 tests with 26 skips, and package-boundary checks pass (29).
  See ADR 0265 and A245 progress.

- **A244 — Give provider challenge binding one owner:** the bounded canonical
  JSON, secret-key rejection, and SHA-256 binding for adapter-supplied
  allocation challenges now live in `gateway/gpu_gateway/provider_challenge.py`
  instead of inside the lease persistence class. Lease writes and recovery
  still verify the same payload and digest. Gateway suite passes 605 tests with
  26 skips; package-boundary and acyclic-import checks pass (29 tests). See ADR
  0127 and A244 progress.

- **A242 — Give Gateway OAuth scope IDs one owner:** source `edfd4cf9` now
  centralizes Gateway scope names and consent labels; OIDC, local OAuth, MCP,
  API authorization, and Sites delegation consume the same constants. CI guards
  against duplicate scope literals. Gateway suite: 605 passed, 26 skipped;
  package-boundary tests: 29 passed; graph acyclic at 60 modules/176 edges.
  Exact-head CI, Gateway contracts, and Project bridge pass (runs
  `46504946763`, `46504946841`, `46504947450`). See ADR 0125 and A242
  progress.

- **A241 — Carry required OAuth scope as structured error data:** source
  `60ce031f` replaces HTTP policy parsing of the `GatewayError.message` prefix
  with a dedicated error attribute, preserving public message/body behavior.
  Gateway suite: 604 passed, 26 skipped; package-boundary tests: 29 passed;
  graph acyclic at 59 modules/169 edges. Exact-head CI, Gateway contracts, and
  Project bridge all pass (runs `46503326581`, `46503326625`, `46503326660`).
  See ADR 0124 and A241 progress.

- **Delivery topology — Stacked review in progress:** PR #72 originally
  contained 457 commits and changed 548 files (34,663 additions / 15,679
  deletions) against `main`, exceeding GitHub's 300-file PR diff limit. The
  linear history is now exposed as seven ordered Draft PRs (#74–#80), each
  based on the immediately preceding stack branch; PR #72 is stage 8, based on
  #80. The stage diffs range from 57 to 143 files. Exact-head checks passed for
  #74 and #75 when checked; #76–#80 checks were still running. The stack has not
  been independently reviewed or merged, so it remains `REVIEW_REQUIRED`.
  Continue by verifying every stage's checks and reviewability, then merge the
  stack in dependency order or revise any stage that fails review.

- **A240 — Give shared Gateway HTTP policies one owner:** completed at source
  `ce5cfddf`. Security headers, no-store rules, database exception projection,
  and OAuth challenges now have one installer in `http_policy.py`; app
  composition delegates to it. Gateway suite: 603 passed, 26 skipped;
  package-boundary tests: 29 passed; graph acyclic at 59 modules/169 edges.
  Exact-head CI, Gateway contracts, and Project bridge all pass at source head
  `ce5cfddf` (runs `46502053802`, `46502053358`, `46502053786`). See ADR 0123
  and A240 progress.

- **A239 — Give the authenticated browser tool HTTP routes one owner:**
  completed at source `1efc4070`. The routes remain available to the current
  static browser UI and now delegate auth, parsing, tool registry and service
  behavior to their existing owners. Gateway suite: 601 passed, 26 skipped;
  package-boundary tests: 29 passed; graph acyclic at 58 modules/166 edges.
  All three exact-head workflows pass. See ADR 0122 and A239 progress.

- **A238 — Give Gateway Sites delegation HTTP its own route owner:** completed
  at source `ad07e5c1`. The signed Sites endpoint now has a dedicated router;
  HMAC verification, replay claims, owner mapping and submit authorization
  remain in their domain owner. The Gateway suite (600 passed, 26 skipped), all
  29 package-boundary tests, compilation and whitespace checks pass; the graph
  is acyclic at 57 modules/163 edges. All three exact-head workflows pass. See
  ADR 0121 and A238 progress.

- **A237 — Give Gateway authentication HTTP routes one owner:** completed at
  source `f7433e15`. Moved the OAuth, login/setup, session and logout HTTP
  adapters into `auth_http.py`, preserving paths and behavior while delegating
  authentication protocol and request parsing to their existing owners. The
  full Gateway suite (599 passed, 26 skipped), package-boundary tests,
  compilation and whitespace checks pass; the Gateway graph is acyclic at 56
  modules/161 edges. All three exact-head workflows pass. See ADR 0120 and
  A237 progress.

- **A236 — Give Gateway request decoding one owner:** centralize bounded body
  reads, strict JSON/form decoding and content-type/error rules; use the same
  reader from app routes, MCP transport and signed Sites delegation. Completed
  at source `4ccadeca`; full Gateway tests, focused reader contracts,
  compilation, package-boundary checks, and whitespace validation pass. The
  Gateway graph is acyclic at 55 modules/158 edges. Exact-head CI
  `46497243939`, Project bridge `46497243934`, and Gateway contracts
  `46497243960` pass. See ADR 0119 and A236 progress.

- **A235 — Isolate Gateway MCP HTTP transport:** move HTTP negotiation,
  bearer authentication and ChatGPT linking challenges, protocol validation,
  JSON-RPC dispatch, and response projection out of `app.py` into one transport
  owner. Completed at source `bc03fd89`; the full Gateway suite, compilation,
  package-boundary checks, and whitespace validation pass. Gateway graph is
  acyclic at 54 modules/155 edges. Exact-head CI `46495952247`, Project bridge
  `46495952260`, and Gateway contracts `46495952291` pass. See ADR 0118 and
  A235 progress.

- **A234 — Isolate Gateway readiness policy:** move the readiness decision and
  stable response projection from the HTTP route into one policy owner while
  preserving the read-only contract and existing status/response behavior.
  Completed at source `035103ce`; full Gateway and focused readiness/ownership
  tests, compilation, package-boundary checks, and whitespace validation pass.
  Gateway graph is acyclic at 53 modules/150 edges. Exact-head CI
  `46494577484`, Project bridge `46494577341`, and Gateway contracts
  `46494577561` pass. See ADR 0117 and A234 progress.

- **A233 — Give Gateway workload configuration one owner:** move the operator
  workload model, registry-source selection and loading out of general
  `Settings`; migrate callers and remove the old definitions without a
  compatibility facade. Completed at source `8d80869d`; full Gateway tests,
  package-boundary tests, compileall and whitespace checks pass. Gateway graph
  is acyclic at 52 modules/148 edges. Exact-head CI `46492692625`, Project
  bridge `46492692634`, and Gateway contracts `46492692787` pass. See ADR 0116
  and A233 progress.

- **A232 — Give provider account lease persistence a dedicated owner:** move
  lease identity/challenge validation, atomic submission-intent binding,
  claim-bound transitions, and cleanup/abort finalization out of generic
  `Store`. Inject `ProviderAccountLeaseStore` into the RunPod coordinator and
  preserve cross-table transaction and lock semantics. Completed at source
  `99629020`; local focused and full Gateway suites, the acyclic graph guard,
  and exact-head Gateway `46490159641`, Project bridge `46490159771`, and CI
  `46490159836` pass. See ADR 0115 and A232 progress.

- **A231 — Give paid authorization persistence a dedicated owner:** remove
  verified envelope serialization, binding checks, and approval-locked
  persistence/readback from the generic Gateway `Store`. The coordinator now
  depends on `PaidAuthorizationStore`'s narrow contract; the shared run-row
  lock and database privileges remain unchanged. Completed at source
  `5c2ebb10`; full Gateway suite and package-boundary graph checks pass. All
  exact-head CI workflows pass. See ADR 0114 and A231 progress.

- **A230 — Separate Gateway owner-scoped read tests:** move the run-owned
  status/result/list/cancel isolation cases, bounded status logs, cursor binding,
  and observation projection tests into a focused test owner; keep it in the
  explicit Gateway API CI invocation. Assertions and runtime behavior are
  unchanged. Completed at source `3139cdad`; full Gateway suite passes and all
  exact-head CI checks pass. See ADR 0113. Continue decomposition only where a
  distinct contract owner improves failure isolation.

- **A229 — Separate Gateway capability and artifact-readiness test owners:**
  move CPU artifact-capacity and control-store failure cases into a focused
  test module and keep it in the explicit Gateway API CI invocation. Test
  behavior and runtime code are unchanged. Completed at source `9fac6c4e`;
  Gateway suite 588 passed, 26 skipped; source exact-head CI, Gateway, and
  Project bridge all pass. See ADR 0112. Continue with remaining Gateway test
  decomposition under A8 only where distinct setup or failure ownership makes
  focused execution clearer.

- **A228 — Give Gateway provider-observation persistence one owner:** move
  signed snapshot storage, monotonic replacement, stored-row integrity checks,
  and verified reads out of the general `Store` into
  `ProviderObservationStore`. Keep shared transaction semantics in `Store`;
  migrate collector/selection callers and guard the boundary. Completed at
  source `ca1332c9`; Gateway suite 588 passed, 26 skipped; package-boundary
  tests pass (29); graph is acyclic at 49 modules/139 edges; exact-head checks
  pass (Gateway `46482093858`, Project bridge `46482093893`, CI
  `46482094285`). See ADR 0111.

- **A227 — Give Gateway experiment contracts and readiness a boundary:**
  completed at source `8b077789`; Gateway input schemas and the response
  envelope have one contract module, and current capability projection has a
  dedicated read-model owner. `invoke` and the MCP response contract remain
  unchanged. Gateway suite passes (587 passed, 26 skipped); package-boundary
  checks pass (29 passed); source exact-head checks pass (9/9). The
  documentation-head checks were 0/9 and running at the last refreshed GitHub
  view. See ADR 0110.

- **A226 — Give GitHub installation access one verifier:** use one bounded,
  complete and identity-validated user-token repository listing for both
  installation binding and later repository discovery. Completed at
  `eed41d87`; 303 Sites tests and all nine exact-head checks pass. See ADR 0109.

- **A225 — Separate Sites MCP OAuth client registration:** give public client
  metadata validation, redirect/client identity rules, registration quotas,
  persistence, and discovery metadata one owner apart from authorization and
  token operations. Completed at `3090049d`; 296 Sites tests and all nine
  exact-head checks pass. See ADR 0108.

- **A224 — Give Sites experiment routing a feature boundary:** move experiment
  tool membership and provider lifecycle selection out of MCP transport
  composition while keeping authenticated source-token creation at one owner.
  Completed at `92847ac4`; 296 Sites tests and all nine exact-head checks pass.
  See ADR 0107.

- **A223 — Separate Sites delegated operation routing and Modal lease writes:**
  move delegated status/cancel/artifact handling out of prepare/submit and
  give the Modal active-lease table one guarded mutation owner. Completed at
  `f32dbbf5`; 296 Sites tests and all nine exact-head checks pass. See ADR 0106.

- **A222 — Give Gateway Worker artifacts one lifecycle owner:** centralize
  result payload validation, private persistence, TTL, and periodic prune
  behind `WorkerArtifactLifecycle`, with `ArtifactStore` remaining the storage
  authority. Full Python suite passed (730 passed, 1 skipped); focused artifact,
  recovery, and boundary suite passed (47 passed, 1 skipped); graph is acyclic
  at 46 modules and 128 edges. Source `fa43faba` is pushed to PR #72; CI
  `46472618723`, Gateway `46472618823`, and Project bridge `46472618839` all
  pass. See ADR 0105.
- **A221 — Give Gateway RunPod account leases one coordinator:** reservation,
  claim-bound load, lease transitions, provider-resource activation, and
  cleanup-context validation now have one provider-specific orchestration
  owner. Store remains the durable state authority. Full Python suite passed
  (729 passed, 1 skipped); the focused lease/recovery/package suite passed (62
  passed); graph is acyclic at 45 modules and 124 edges. Source `bab6278b` is
  pushed to PR #72; CI `46471352183`, Gateway `46471352164`, and Project bridge
  `46471352178` all pass. See ADR 0104.
- **A220 — Give Gateway provider observations a collector owner:** move idle
  RunPod, Kaggle, and Hugging Face evidence polling, signing, and persistence
  behind `ProviderEvidenceCollector`; keep adapters out of `worker.py` and
  supervisor publishing denied. Full Python suite passed (728 passed, 1
  skipped); graph is acyclic at 44 modules and 120 edges. Source `9e13003e` is
  pushed to PR #72; CI `46469775759`, Gateway `46469775622`, and Project bridge
  `46469775567` all pass. See ADR 0103.
- **A219 — Give Gateway worker lifecycle stages named owners:** `Worker.tick()`
  now composes distinct queued submission and claimed-run recovery modules;
  persistence-specific SQL NULL/JSON-null matching lives in `store.py`.
  Full Python suite passed (727 tests, 1 skipped); focused Gateway suite passed
  (76 passed, 1 skipped); graph is acyclic at 43 modules and 117 edges. Source
  `9c306bc3` is pushed to PR #72; CI `46468362656`, Gateway `46468362708`, and
  Project bridge `46468362706` all pass. See ADR 0102.
- **A218 — Share RunPod object-shape validation:** REST v1/v2, account
  inventory, and reconciliation use `object_contracts.require_mapping` rather
  than local mapping checks; each boundary retains its `RunPodError` and
  message contract. Full Python suite 726 passed, 1 skipped, 5 subtests passed;
  core graph is acyclic at 53 modules and 203 edges. Source `9a4d191d` and
  follow-up `134150b4` are pushed to PR #72. The initial source and follow-up
  exact-head CI, Provider/Gateway, and Project bridge checks pass. See ADR 0101.
- **A217 — Give RunPod catalog offer normalization one owner:** catalog and
  current-price lanes share profile, offer, VRAM, price, capacity and catalog
  shape validation, while retaining different global versus exact-datacenter
  availability policies. Full Python suite 725 passed, 1 skipped; graph is
  acyclic at 53 modules and 199 edges. Source `65cc8c44` passes CI
  `46462120917`, provider/Gateway `46462120845`, and Project bridge
  `46462120855`. See ADR 0100.
- **A216 — Keep MCP client setup and Sites README release facts current:**
  PR #70 is merged, but client/setup docs still described it as an unmerged
  source-only candidate and named an outdated migration boundary. They now
  distinguish merged source from deployed readiness and link to `docs/STATUS.md`
  as the single authority for changing hosted facts. Source `522eaa6a` passes
  exact-head CI `46460776947`, provider/Gateway `46460776864`, and Project
  bridge `46460776834`. Local link/text review and `git diff --check` pass. No
  hosted Site or provider state was read or changed.
- **A215 — Give normalized RunPod inventory probes one owner:** consolidate
  duplicated v1/v2 occupancy and reconciliation probe implementations behind
  the shared normalized `{"pods": [...]}` client contract. Preserve all four
  versioned import names as identity aliases and reject malformed inventory
  consistently. Full Python suite 724 passed, 1 skipped; core graph acyclic at
  52 modules and 195 explicit edges. Source `88702050` passes CI
  `46458861873`, provider/Gateway `46458861416`, and Project bridge
  `46458861756`; documentation `598bbf3b` passes CI `46458880336`,
  provider/Gateway `46458880499`, and Project bridge `46458880321`. See ADR
  0099.
- **A214 — Validate RunPod Pods at the versioned adapter boundary:** use one
  shared lifecycle hook so REST v1 validates its normalized network-volume
  identity while v2 retains its `mounts.network` wire contract. Submit,
  ambiguous-create recovery, and status observation all pass through the
  active adapter's validator. Full Python suite 722 passed, 1 skipped; exact
  source plus compatibility follow-up `087cce4c` is pushed; the initial A214
  source `c56cfdd3` checks pass (CI `46457281083`, provider/Gateway
  `46457280554`, Project bridge `46457280535`); documentation `deeecf77`
  checks pass (CI `46457298351`, provider/Gateway `46457298488`, Project
  bridge `46457298475`). See ADR 0098.
- **A213 — Separate RunPod price evidence from REST v2 operations:** keep
  normalized catalog evidence in `runpod_pricing.py`; compose its validated
  cloud with v2 create/response contracts in `runpod_v2_pricing.py`. Preserve
  the current compatibility imports and add a boundary check. The full Python
  suite passes (720 passed, 1 skipped); the core graph is acyclic at 51 modules
  and 193 explicit import edges. Source `2df9edb5` passes exact-head CI
  `46456169776`, provider/Gateway `46456169747`, Project bridge `46456169708`;
  documentation `40bbc6b6` passes CI `46456309258`, provider/Gateway
  `46456309025`, and Project bridge `46456309348`. See ADR 0097.
- **A212 — Move shared RunPod evidence and status out of REST v2:** make
  `runpod_contracts.py` own image-publication and completion-launch evidence,
  and `runpod_status.py` own translation of normalized Pod status. Preserve
  v2 import names as identity aliases and test the dependency boundary. The
  full Python suite passes (718 passed, 1 skipped); all exact-head checks pass
  for source `1e41e0f7bb5a1235e2af406e7f4143ca7c97de46` (CI `46453253479`,
  provider/Gateway `46453253492`, Project bridge `46453253440`). Documentation
  `871e6f85ca56c3b5d05fe593db7279168fe88d32` also passes all three exact-head
  checks. Follow-up `285d6777a4235cdf293312ab910bebe8728650c3` preserves the
  prior validation error text, adds a regression, and passes the full suite
  (719 passed, 1 skipped); exact-head CI `46454228181`, provider/Gateway
  `46454228290`, and Project bridge `46454228315` pass. See ADR 0096.
- **A211 — Type the shared RunPod lifecycle against a normalized client:**
  define the minimal create/get/terminate `RunPodClient` protocol and make the
  shared base depend on it. Keep concrete REST client types on each versioned
  adapter. The full Python suite passes (716 passed, 1 skipped); source
  `be69342be778fae6aebc385cb0a9cde1d193a860` passes CI `46452251615`,
  provider/Gateway `46452251549`, Project bridge `46452251489`; documentation
  `1a64f4113b8044c119a5e28a32bc33432a9560da` passes CI `46452617792`,
  provider/Gateway `46452619142`, Project bridge `46452617648`. See ADR 0095.
- **A210 — Give shared RunPod errors a provider-neutral owner:** move the
  canonical exception type into `runpod_errors.py`, switch shared modules to
  `RunPodError`, and retain `RunPodV2Error` as an identity-preserving alias.
  Add a boundary guard against importing the versioned exception symbol.
  The full Python suite passes (714 passed, 1 skipped); all exact-head checks
  pass for source `5b9541e12113edda1bfb21ee9149ae33416c7c63` (CI
  `46450906694`, provider/Gateway `46450905865`, Project bridge `46450905916`).
  Documentation commit `381738a528e66b8a1eee859eeeb0ba8f00108c37` also passes
  CI `46451587710`, provider/Gateway `46451587702`, and Project bridge
  `46451587653`. See ADR 0094.
- **A209 — Give the shared RunPod lifecycle a version-neutral owner:** name
  the common adapter base and error `RunPodAdapter`/`RunPodAdapterError`, make
  V1 and V2-current classes inherit it, and preserve the existing exported V2
  names and type identity. Keep REST clients, payloads, and current-price
  evidence version-specific. The full repository Python suite passes
  (712 passed, 1 skipped); targeted RunPod and package-boundary tests pass.
  Source `975b44c462dfdac5e551567738e3ee8185f7e6a6` is pushed to PR #72; its
  source and documentation exact-head checks pass. See ADR 0093.
- **A208 — Give Colab run-owned resource naming one authority:** put the
  deterministic runtime/session IDs and complete names beside the provider
  resource contract validators, use those builders in create/recovery/cleanup,
  and guard lifecycle against restoring local formatting. Keep the exact
  externally persisted names unchanged. Focused Colab lifecycle and contract
  tests pass (11/11); all Sites tests pass (296/296), the Worker graph remains
  acyclic across 105 modules, build and artifact validation pass. Source
  `e2621304` is pushed to PR #72; all three exact-head checks pass (CI
  `46445184082`, provider/Gateway `46445184132`, Project bridge `46445184401`).
  See ADR 0092.
- **A207 — Check Modal commit syntax against shared vectors:** extend the
  existing `lowercase-hex-vectors.json` conformance set to the Modal commit
  validator, including invalid lengths, uppercase, non-hex characters, and
  trailing newlines. Focused Modal tests and all 295 Sites tests pass locally;
  all exact-head checks pass at `77a728ce` (CI `46443938828`, provider/Gateway
  `46443938865`, Project bridge `46443938833`). No runtime behavior changes.
- **A206 — Give Modal Git commit syntax one owner:** moved repeated lowercase
  40-hex commit checks into `provider_runtime.git_commit.is_git_commit_sha`;
  retained provider-specific errors, generated cross-runtime artifact syntax,
  and the standalone ZeroGPU validator. The MAP function image explicitly
  packages the helper. Local Modal-targeted tests, all 295 Sites tests, Worker
  build and artifact validation pass. The repository-defined Modal and
  provider/Gateway test selections pass; all exact-head checks pass at
  `2a32f348` (CI `46441489773`, provider/Gateway `46441489705`, Project bridge
  `46441489647`). No independent review is claimed. See ADR 0091.
- **A205 — Give registered source SHA validation one owner:** Kaggle staging,
  ZeroGPU staging, and source marker rendering now call the same
  `orbitune_workload` validator for the registered commit. Checkout integrity
  checks remain in their staging workflow. Focused Modal and Gateway tests pass;
  all three exact-head checks pass at `caf67468`, and exact-head Codex review
  found no major issues. See ADR 0090.
- **A204 — Normalize shared workload source identity:** one source record now
  owns the shared Orbitune repository and immutable commit used by Kaggle and
  Hugging Face workloads. The generator expands that record into the existing
  Worker/Modal runtime shape; the adapter and staged provider payloads consume
  the generated authority, while exact registered-SHA and checkout checks
  remain fail-closed. Provider-specific manifests and runtime policies remain
  distinct. Local Sites, Modal and Gateway tests pass; all three exact-head CI
  checks pass at `09e400d0`; exact-head Codex review found no major issues.
  See ADR 0089.
- **A203 — Remove the duplicate Modal lifecycle-state module:** the generator
  emitted identical Python copies at the Modal root and in `provider_runtime`.
  The adapter core already packages and imports the `provider_runtime` package;
  it now uses that single generated module, and a packaging contract prevents
  the unused root copy from returning. Focused Modal tests and the full Sites
  suite pass locally. Exact-head CI passes and Codex review found no issues for
  source `d40207d5f9fd80f3613d4fa69f60d35ab5fecf78`. See ADR 0088.
- **A202 — Remove identical Colab operation reread branches:** a lifecycle
  compare-and-set result selected between identical reads. The redundant
  branch is removed while the journal reread remains unconditional, preserving
  race recovery. Full Sites tests, migration replay, Worker build, and artifact
  validation pass locally; all three exact-head checks pass and exact-source
  Codex review found no issues.
- **A201 — Start the Colab execution lease at dispatch:** a review found that
  the lease could expire during a legitimate run because it was anchored before
  runtime/session provisioning. The lifecycle now samples its injected or live
  clock at each transition, starts the lease immediately before `execute_code`,
  and checks it again against a fresh time after the provider response. A
  500-second startup plus 131-second execution regression passes locally. The
  source is pushed to PR #72; the exact-source Codex review found no further
  issues, and all three exact-head CI checks pass. See ADR 0087.
- **A200 — Remove RunPod timestamp forwarding facades:** pricing, occupancy,
  and reconciliation kept fixed-argument wrappers/aliases around the shared
  timestamp codec. Their call sites now use `format_utc`, `parse_utc`, and
  `require_utc` directly; provider-specific parse errors remain local. The
  full Python suite passes locally. Its exact-head review found the Colab lease
  defect, fixed and re-reviewed in A201. Exact-head checks pass (CI
  `46428047580`, provider/Gateway `46428047594`, Project bridge `46428047559`).
  See ADR 0086.
- **A199 — Give RunPod's default clock one owner:** five RunPod boundaries
  duplicated `datetime.now(timezone.utc)`. They now use the dependency-free
  `providers.runpod_clock.utc_now`; injected clocks remain supported. Focused
  RunPod and package-boundary tests pass, the independent review found no major
  issues, and all nine exact-head checks pass at source `1cf71d6d`. See ADR 0085.
- **A198 — Give RunPod Pod ID validation one owner:** REST v1/v2 duplicated
  blank/whitespace rejection and URL-path encoding. Both clients now use
  `providers.runpod_pod_id.encode_runpod_pod_id`, while retaining their existing
  `RunPodV2Error` contract. A focused AST test guards against restoring local
  validators; local RunPod and package-boundary tests pass. Source
  `0f99ca9c` passes all nine exact-head CI checks, and independent Codex review
  found no major issues. See ADR 0084.
- **A197 — Keep Modal dispatch claims inside the public lifecycle contract:**
  an independent review found that an in-flight private `claimed` record was
  leaked as a public run state and rejected by Sites. Modal now projects that
  internal state to public `queued` for status and cancel, while retaining
  `claimed` in its durable journal. Focused producer and consumer tests pass;
  all nine exact-head checks pass at `e457987e`, and the follow-up Codex review
  reports no findings.
- **A196 — Give owner-selected Sandbox handles one parser:** centralize the
  fixed custom-training handle syntax in `custom_training_handles.py`, migrate
  backend and lifecycle callers, and guard against local copies. The focused
  Modal boundary and packaging set passes 50/50; all nine exact-head checks
  pass at `9815931b`. The initial review found the A197 public-state issue,
  which was fixed in the follow-up batch. See ADR 0083.
- **A195 — Give Gateway signed authorization mechanics one owner:** extract
  bounded flat-envelope canonicalization and Ed25519 PEM/signature verification
  from the Paid and Credit authorization bridges into
  `gpu_gateway.signed_authorization`. Keep their distinct claims, cost/quota
  evidence, revocation rules, and public error types local. Existing auth and
  new shared-boundary tests pass locally (69/69); all nine exact-head PR checks
  pass at `fe8ec819`. The Gateway implementation graph remains acyclic at 41
  modules and 103 edges. See ADR 0082.
- **A194 — Verify signed execution evidence in Gateway CI:** select the
  candidate-receipt signature verifier, persisted-result integrity check,
  provider-evidence signer, and free-provider inventory tests in the Gateway
  API contract job. These establish whether agent-visible run results and free
  provider choices are cryptographically and economically trustworthy. The
  focused set passes locally at 36/36; all nine exact-head checks pass at
  `791268da`.
- **A193 — Cover core Gateway boundary contracts in CI:** add the dedicated
  heartbeat, trusted-client-IP, provider-registry, and extension-composition
  test modules to the Gateway API contract job. These safety and extension
  points were present in the repository but outside its explicit CI test list.
  The focused set passes locally at 26/26; all nine exact-head PR checks pass
  at `b962a115`. No runtime behavior changed.
- **A192 — Give Gateway readiness its own test owner:** separate health/readiness
  and local CPU admission checks from MCP HTTP/OAuth request authentication.
  Include both modules in provider/Gateway CI so those contracts cannot silently
  fall out of automated coverage. The split passes locally at 34/34; all nine
  exact-head PR checks pass at `c2a8207e`. Runtime behavior and routes do not
  change.
- **A191 — Prove RunPod lease-loss behavior is fail-closed:** when an
  unfinished run still exists but its account lease journal row is gone,
  status returns the stable `RUNPOD_ACCOUNT_LEASE_MISSING` error without
  querying, cancelling, or reallocating provider work. The D1 run remains
  unchanged because missing lease evidence cannot safely be reconstructed.
  SQLite-backed regression coverage and all nine exact-head PR checks pass at
  `2c73ee8`.
- **A190 — Isolate Gateway artifact-capacity test contracts:** split filesystem
  capacity probing, CLI event, and schema tests out of the systemd deployment
  unit module. CI invokes the new domain-focused module explicitly; the existing
  duplicate-test-name guard covers it. The focused suite passes 18/18 and all
  nine exact-head PR checks pass. No runtime behavior changed.
- **A189 — Journal Colab execution claims and terminal receipts:** close a
  duplicate-execution hazard at the provider boundary. A D1 lease serializes
  concurrent `execute_code` calls and fences stale responses. If Google returns
  an untrusted receipt or a response is lost past the lease, preserve an
  uncertain outcome, clean up the exact run-owned runtime, and never replay
  user code. Focused tests, all 293 Sites tests, migration replay, build, and
  packaged artifact validation pass locally. All nine exact-head CI checks
  pass at PR #72 head `cfd25bc`; see ADR 0081. No live Colab request or compute
  was used. The PR remains open and requires review.
- **A188 — Preserve Colab cancel intent while fencing a foreign runtime:**
  implemented in the same migrated-SQLite lifecycle fixture. When a corrupted
  runtime identity is cancelled, the test verifies that cancel intent is saved,
  the operation remains `cleanup_pending`, and no foreign runtime deletion is
  attempted. Focused tests pass 4/4 and the full Sites suite passes 290/290.
  Source commit `0c04dc75`; all nine exact-head CI checks pass on PR head
  `4341dfa8`. Independent review is not claimed.
- **A187 — Verify Colab rejects cross-run runtime and session identities:**
  implemented in `worker/google_colab_lifecycle.integration.test.js`. The
  migrated-SQLite lifecycle test corrupts each persisted identity in turn and
  verifies status stays uncertain, provider calls remain zero, and the
  operation journal does not advance. Sites suite passes 290/290 and the
  105-module Worker graph remains acyclic. Existing fail-closed behavior is
  unchanged; this is deterministic source evidence, not live Google behavior.
  Source commit `fe45d2d1`; all nine checks pass on exact PR head
  `666faa6f`. Independent review is not claimed.
- **A186 — Cover RunPod terminal evidence and cross-run job mismatch:**
  implemented in `worker/runpod_lifecycle.test.js`. SQLite-backed lifecycle
  tests prove that a matching provider `FAILED` status stores its cleanup
  receipt before lease release, while a mismatched job ID leaves the run
  unfinished and lease fenced without allocating another job. All nine PR #72
  checks pass at candidate `0aacfb71`; independent review is not claimed.
  Deterministic source evidence only; live RunPod behavior remains outside
  this batch.
- **A185 — Enforce one writer per provider D1 journal:** implemented in the
  Worker architecture guard. RunPod account leases, Modal GPU active leases,
  and Colab operation journals can be mutated only through their existing
  lifecycle owners; tests/build verify all 105 modules remain reachable and
  the graph acyclic. The guard preserves route-specific state machines and
  does not claim cross-provider behavior equivalence. All nine PR #72 checks
  pass at candidate `d0179e7e`; no independent review is claimed.
- **A184 — Enforce one Colab operation-journal writer:** implemented in
  `scripts/check-worker-architecture.mjs`. Mutating SQL for
  `google_colab_run_operations` may appear only in
  `worker/google_colab_operation_store.js`, whose APIs validate owner/run/
  fingerprint identity and compare-and-set transitions. Full Sites tests,
  migrations, build and artifact verification pass locally; all nine PR #72
  checks pass at documentation candidate `7acfa202`. This source guard does not
  prove hosted Colab behavior or restore a deleted operation record. No
  independent review is claimed.
- **A183 — Give RunPod terminal lease cleanup one owner:** implemented in
  `worker/runpod_terminal_lease.js`. All provider-observed terminal cleanup
  paths persist the receipt before moving the account lease through
  `cleanup_pending` to `released`; interrupted terminal transitions resume from
  the same receipt. Early failures with evidence that provider creation never
  began retain their direct-release path. Existing lifecycle fault-injection
  tests verify recovery without repeating provider calls. Broader A3 route and
  durable-record-loss coverage remains open. Source commit
  `0323731f313e5d2d55642c2d0cbf12ebb8be23e5` is acyclic with 105 reachable
  Worker modules and 392 static import edges. All nine PR #72 checks pass at
  candidate `86210dbe`; independent review remains outstanding.
- **A161 — Make the private artifact reference one contract:** implemented
  for Sites Worker, Modal adapter, and the reusable provider runtime. One
  versioned fixture generates runtime bindings for the MCP schema and
  validation, Kaggle publication, immutable Hub artifact reads, and
  ZeroGPU request routing. Exact-head CI passes at source `c74616fb`. The
  Gateway manifests now receive their schema from the same generator, and the
  separately pinned Space is guarded by conformance tests; see A162.
- **A162 — Bind separately deployed artifact-contract copies:** implemented.
  The generator updates only the ZeroGPU `parameter_schema` in both Gateway
  workload manifests, preserving unrelated settings. A freshness check and
  conformance test cover those schemas and the pinned Hugging Face Space source.
  The Space remains a self-contained deployment boundary at its immutable
  revision; builds verify it without silently modifying or redeploying it.
- **A158 — Bind cleanup evidence and provider results to lifecycle contracts:**
  implemented at the adapter boundary. One generated public cleanup vocabulary
  is checked by Modal and Sites; nested result run IDs must match the requested
  owner run. D1's persisted `pending`/`confirmed` constraint remains a distinct
  storage contract. All nine exact-head CI jobs pass; no independent review is
  claimed for this batch.
- **A156 — Make JSON Schema the only result-envelope definition:** implemented.
  The MCP result fixture is the JSON Schema itself. The generator derives
  Worker/Python version and status bindings plus the published output schema
  from this single document, with tests reading those same fields.
- **A157 — Normalize provider lifecycle state vocabularies:** implemented as a
  partial A10 contract. One versioned fixture defines public run states and the
  narrower provider observation states; Worker/Modal bindings are generated,
  and observation persistence rejects unknown states or mismatched run IDs.
  Cleanup, artifact, capability, typed-error and provider-plan contracts remain
  open. A439 additionally enforces the shared observation result container
  shape (object or null) before either runtime persists or projects it. A440
  separates adapter run responses from provider observations: `queued` and
  `uncertain` are legitimate adapter lifecycle responses, while `prepared` and
  `expired` belong to separate public/plan projections.
- **A155 — Share provider-prepare conformance cases:** implemented a single
  JSON test-vector set for Worker and Modal Python's duplicate Kaggle/Hugging
  Face prepare validators. Both runtime checks remain independent; the vectors
  guard their shared adapter-boundary acceptance behavior without collapsing
  distinct provider evidence policies.
- **A168 — Remove the unused Modal provider artifact payload abstraction:**
  implemented after confirming the exported type and observation field had no
  producers or consumers in that package. The separate Gateway byte-payload
  type remains because its storage lifecycle uses it.
- **A169 — Co-locate Kaggle child-environment tests with their implementation:**
  implemented by moving the existing environment projection and token rejection
  cases from the Gateway compatibility suite to the canonical Modal provider
  runtime suite already selected by the same CI job.
- **A170 — Give RunPod cleanup receipt construction one owner:** implemented
  for the RunPod-specific no-job, known-job termination, and terminal-status
  variants. Other provider cleanup receipts remain semantically distinct.
- **A171 — Give MCP tool-surface tests a protocol owner:** implemented by
  moving canonical tool listing, scope visibility, legacy-name compatibility,
  and protocol-version output negotiation out of the provider capability
  behavior suite. The same CI job selects the new protocol-focused module;
  runtime behavior and assertions are unchanged.
- **A172 — Keep Gateway consumers on the canonical Sites provider runtime:**
  implemented for the Gateway registry, worker, and quota inventory. Those
  internal modules now import `gpu_gateway._provider_runtime` directly. At the
  time, five historical module paths remained identity-preserving shims. ADR
  0313 later removed those unreferenced aliases after repository-wide caller
  and contract inventory; current tests reject their reintroduction.
- **A173 — Enforce the control-plane/workload import boundary:** implemented
  in the Python package-boundary suite. Both registered workload payload trees
  reject imports rooted at `gpu_control`, `gpu_gateway`, or
  `gpu_control_sites`; a synthetic regression case proves absolute and relative
  import violations are detected.
- **A174 — Use the lifecycle contract in provider-runtime validation:**
  implemented. The generated observation-state vocabulary is now emitted inside
  the packaged provider runtime and `Observation` consumes it, removing its
  separate hard-coded state set. Contract freshness and every accepted state
  are covered in CI.
- **A175 — Validate cleanup claims at the provider observation boundary:**
  implemented. `Observation` now checks optional `cleanup_state` values against
  the same generated lifecycle contract and rejects malformed result containers
  and unknown or null cleanup claims. Provider-specific evidence construction
  remains with each adapter.
- **A176 — Keep the architecture map tied to measured source:** implemented.
  Re-measured the reusable Python core, Gateway and Sites Worker graphs at the
  current PR head and updated the map's source attribution. The counts remain
  44/166, 40/101 and 99/374 modules/edges; all graphs are acyclic and all Worker
  modules are reachable.
- **A177 — Close literal dynamic-import gaps in workload boundary checks:**
  implemented. The AST guard now detects constant-name imports through
  `importlib.import_module`, aliased imports, and `__import__`, including the
  `name=` form. This is a source-architecture regression check, not a sandbox
  or a claim that arbitrary dynamic code can be statically understood.
- **A178 — Follow one level of local aliases in workload import checks:**
  implemented. The same guard now recognizes a simple assignment from an
  imported loader or module alias before its call. It deliberately does not
  attempt interprocedural or general Python data-flow analysis.
- **A179 — Give GitHub user-token encryption one owner:** implemented. AES-GCM
  key handling, owner/subject/type associated data, envelope validation and
  token storage configuration now live in `github_user_token_vault.js`.
  GitHub connection lifecycle code consumes its narrow seal/open interface;
  the architecture guard assigns the encryption-key binding to the vault.
  Ciphertext format and D1 columns are unchanged.
- **A180 — Give GitHub App JWT signing one owner:** implemented. RSA PEM parsing,
  PKCS#1 key wrapping and bounded RS256 signing now live in `github_app_jwt.js`.
  The connection module preserves `createGithubAppJwt` as its app-configuration
  boundary and passes the app ID and private key explicitly; the signing module
  does not read environment settings.
- **A181 — Give GitHub user OAuth protocol one owner:** implemented. OAuth client
  settings, authorization-code exchange, token refresh and authenticated user
  identity reads now live in `github_user_oauth.js`. Bounded GitHub JSON response
  decoding is shared through `github_json.js`. The connection module retains
  owner/installation lifecycle orchestration and its existing exports; the
  architecture guard assigns client ID, secret and callback settings to the
  OAuth module.
- **A182 — Give GitHub App installation API one owner:** implemented. Installation
  verification, contents-read token minting and bounded repository pagination
  now live in `github_app_installation_api.js`. App identity/JWT configuration
  belongs to `github_app_jwt.js`; the connection module retains installation
  state, owner binding and repository-selection orchestration.
- **A154 — Publish the generated result envelope schema:** implemented. The
  shared fixture now defines the full MCP output JSON Schema; the generator
  validates its version, status set, required fields and extension policy.
  Tool publication consumes the generated schema directly instead of a second
  hand-written definition.
- **A153 — Generate MCP result contract bindings from one fixture:** implemented
  `generate_mcp_result_contract.mjs` from the Modal-packaged JSON contract. It
  generates Worker constants and the public output JSON Schema plus Modal
  Python constants; runtime consumers use generated values, and CI checks
  generated-file freshness. This removes Worker runtime duplication while
  preserving distinct provider lifecycle payloads.
- **A151 — Keep one compact current release snapshot:** refreshed
  `docs/STATUS.md` from the current PR head, exact-head CI and review state.
  Historical batch evidence stays in the architecture progress ledger; live
  Site/provider facts remain explicitly dated and were not inferred from GitHub
  source access.
- **A152 — Share the MCP result envelope contract across runtimes:** implemented
  a shared conformance fixture for envelope version, status set, required
  fields and extension-field policy. Worker schema tests and Modal Python
  envelope emission validate against it; Python rejects unknown statuses. The
  fixture is included in the Modal image packaging boundary.
  Focused and full Sites tests pass. Broader lifecycle/plan/artifact schemas
  remain open under A10.
- **A150 — Derive public result statuses from the envelope owner:** implemented
  at source. The immutable status list in `mcp_result_envelope.js` now feeds
  both runtime validation and the advertised MCP output JSON Schema; a contract
  test guards that relationship. Modal now consumes the shared envelope
  version/status contract; broader plan and lifecycle parity remains open under
  A10.
- **A149 — Give the Worker result envelope one owner:** implemented in
  `worker/mcp_result_envelope.js`. Local result normalization and delegated
  `experiment_*` response validation now share one status/type contract.
  Partial local defaults remain supported; remote success responses remain
  strict. Cross-runtime parity with the Python adapter is still open under A10.
- **A148 — Validate delegated experiment response envelopes:** implemented
  at `0238b76`. The authenticated adapter client now fails closed on malformed
  `experiment_*` success envelopes before MCP normalization. RunPod relay and
  training responses retain their distinct domain contracts. Sites tests,
  architecture checks, exact-head CI, and read-only Security Review pass; this
  is partial A10 work, while cross-runtime schema conformance remains open.
- **A147 — Refresh the measured architecture map:** documented from current
  source at `5f75f0e`. Python core, Gateway and Sites Worker graph counts are
  refreshed; the map now includes A146's fifth Gateway contract suite and
  current high-complexity file sizes. Runtime source is unchanged.
- **A146 — Separate RunPod candidate authorization tests:** implemented.
  The candidate lease and persisted-authorization tests now have a dedicated
  module and Gateway CI selection; both original test ASTs are unchanged.
  ADR 0069 records the test ownership boundary.
- **A145 — Clarify provider capability authorities:** documentation decision
  recorded in ADR 0068. The catalog, mutable D1 budget, runtime readiness and
  Python price/quota evidence have separate owners and feed distinct contracts.
  Focused read-model boundary tests remain open under A5; no cross-runtime
  schema consolidation is assumed.
- **A144 — Fix the owner-selected wheel-download environment:** implemented.
  `download_locked_wheels()` now passes a fixed `PATH` and exact PIP/runtime
  environment instead of inheriting the Modal process PATH. The test asserts
  the full child environment while hostile ambient PATH and a dummy credential
  are set; the focused contract runs in both Python provider CI workflows.
  This closes one dynamic environment projection; the broader Modal/Gateway/
  deployment-resource A11 inventory remains open.
- **A143 — Give asynchronous provider submission one lifecycle owner:**
  implemented in source. `provider_adapter_submission.py` owns the durable
  claim, Modal worker outcome, ambiguous-submit recovery and provider
  observation transitions. The Modal/FastAPI module supplies the store,
  service factory, worker and mounted volume. Its offline contracts run in both
  provider CI workflows.
- **A142 — Isolate delegated adapter authentication:** implemented in source.
  `provider_adapter_auth.py` owns key parsing, canonical envelope checks,
  HMAC verification and nonce claims; the Modal API composition root delegates
  to it. Unit contracts now cover success, malformed configuration, replay,
  invalid fields, and integer/bool version distinction.
- **A141 — Derive the owner-training adapter App from its resource ID (superseded by A309):** implemented. `modal_resource_identity.py` now owns the provider resource ID and derived App name; `custom_training_plan.py` re-exports the ID for in-package callers, and the adapter consumes the canonical App name. See ADR 0175.
- **A140 — Derive the Modal canary route from workload registration:**
  implemented. The adapter backend now derives its App and function lookup from
  the registry's `provider_resource_id`. A regression contract verifies that
  this route still matches the function declaration in the isolated Modal
  deployment source.
- **A139 — Give MAP Modal provider identity one source (superseded by A302):** implemented. `contracts/map-training-identity.json` is now the cross-runtime authority; generated Worker/Modal bindings feed `map_training_configuration.py` and its app/backend consumers. Generator and contract tests enforce freshness and declared function identity.
- **A138 — Give the MAP checkpoint Volume identity one source (superseded by A302):** implemented. The checkpoint Volume name now comes from the generated `map_training_identity.py` binding backed by `contracts/map-training-identity.json`; app attachment and backend reads use that identity through the configuration module. Other Modal named resources and hosted resource state remain separate inventory.

- **A97 — Give Sites Worker settings one owner:** implemented for the Worker
  runtime. One owner map covers all 57 statically named bindings; the two
  computed account-evidence names share one allowlisted reader. Architecture
  checks reject unowned names, duplicate readers and other computed reads.
  Modal Python, legacy Gateway, local CLI, and run-scoped environment data
  remain A11 work; A11 is not complete.
- **A98 — Normalize MAP Modal security-setting ownership:** implemented for
  the admission gate and control-plane SHA. `map_training_configuration.py`
  owns both reads, consumers receive parsed values, and a Python AST contract
  prevents duplicate direct reads. Other MAP profile fields and the wider
  Modal Python/Gateway/CLI inventory remain open under A11.
- **A99 — Remove duplicate owner-training image configuration reads:**
  implemented. The backend factory consumes `owner_training_profile_settings`
  instead of rereading the image ID, and the AST ownership test now enforces
  its single parser. The remaining owner-training profile settings still need
  their full A11 inventory and normalization.
- **A100 — Guard the full Modal owner-training profile setting set:**
  implemented. The AST contract assigns each owner-training profile field and
  its admission gate to `custom_training_plan.py`, including numeric fields
  parsed through its shared integer helper. It keeps the MAP fixed-workload
  admission rule distinct from the owner-selected route.
- **A101 — Record Modal provider credential stages:** implemented as a
  source-based inventory. It distinguishes adapter-envelope authentication,
  provider credentials, RunPod relay use, and run-scoped sandbox inputs. The
  repeated Kaggle-token read is documented as separate readiness and
  subprocess-projection responsibilities; account Secret state is not inferred.
- **A102 — Give the Legacy Gateway workload source one owner:** implemented.
  `WorkloadRegistrySource` captures operator JSON/file configuration once, and
  worker readiness passes that same snapshot to registry loading. The public
  no-argument `load_workloads()` call remains compatible. An AST contract
  prevents direct reads of these settings in other Gateway modules.
- **A103 — Give Modal Python configuration ownership one registry:**
  implemented. MAP fixed-profile/security fields and owner-selected profile
  fields now appear in one declared owner map consumed by both Modal
  configuration completeness and adapter read-boundary checks. The image-baked
  MAP source revision remains an explicitly separate build-time input.
- **A104 — Verify owner-training sandbox environment boundaries:**
  implemented. The stage and user-code GPU sandbox projections each have an
  explicit allowlist, their entrypoint reads must exactly match the projected
  keys, and the repository token is asserted absent from the network-isolated
  GPU sandbox. The contract is included in Python 3.12 CI. Other Modal
  workloads remain separate inventory work.
- **A105 — Remove an unused fixed-CPU Sandbox environment value:**
  implemented. The child workload receives exactly the environment keys it
  reads; the Modal image fingerprint remains checked at the authenticated
  adapter boundary and is no longer projected into the process. CI enforces
  producer/consumer key equality.
- **A106 — Separate provider-workload environment ownership:** implemented as
  a source-only inventory. Kaggle's subprocess token/output path and the
  Hugging Face ZeroGPU Space's repository/read token have distinct owners and
  audiences; the record does not claim that hosted settings are configured.
- **A107 — Make Legacy Gateway deployment-setting ownership executable:**
  implemented. The AST guard derives the names parsed by `Settings.from_env()`
  and rejects direct reads of those settings elsewhere in Gateway production
  modules. It also covers `os.getenv`, `os.environ.get`, aliases, and literal
  subscripts while retaining the independent workload-registry source guard.
  Local CPU policy-file and child-process environment controls remain separate
  runtime inputs with different owners.
- **A108 — Keep the local CPU policy path behind admission:** implemented. The
  same environment-read scanner requires `GATEWAY_LOCAL_CPU_POLICY_FILE` to be
  read only by `admission.py`, preserving a single owner for policy path
  resolution and the default policy file.
- **A109 — Inventory platform resource references without claiming account
  state:** implemented as a source-only map of Modal Secret/Volume/Dict
  references, GitHub Actions image-publish token scope, and Sites `DB`/`BUCKET`
  bindings. The checkout has no Wrangler deployment manifest; hosted resource
  existence, values, and environment revisions remain unverified.
- **A110 — Give RunPod direct REST calls one bounded transport owner:**
  implemented in `runpod_provider.js`. Queue and management REST calls now use
  one timeout, redirect, response-status, `Retry-After`, body parsing and error
  normalization boundary. Call sites retain their path, method, body and
  expected status; the signed relay remains separate. A direct-origin parity
  test guards both routes.
- **A111 — Make Worker dependency discovery enforce graph integrity:**
  implemented in the shared graph scanner. The architecture check and package
  builder now receive the same cycle-checked static ESM graph; dynamic imports,
  CommonJS/classic loaders, external imports, unresolved imports and cycles are
  rejected with focused regression coverage.
- **A112 — Give the baked MAP image source identity one parser:** implemented.
  `map_training_configuration.py` now owns canonical validation of
  `MAP_IMAGE_SOURCE_SHA`, including the build-baked value. The app compares that
  checked identity with its source-bound plan, and the Modal AST contract guards
  against a duplicate direct reader.
- **A113 — Guard Modal provider credential reader locations:** implemented for
  the declared adapter credentials. The shared AST owner registry now covers
  adapter signing, Kaggle, Hugging Face, and RunPod secrets with exact module
  paths; the Kaggle token's route-readiness and subprocess-projection readers
  remain an explicit two-reader contract. Single-reader keys retain the
  registry's compatible string form; A114 covers its existing consumers.
- **A114 — Preserve owner-map consumers when declaring multiple readers:**
  implemented. The adapter-package owner guard accepts one string reader or a
  declared reader tuple, and a focused regression checks that only the two
  documented Kaggle token paths are permitted.
- **A115 — Cover common Modal environment access syntax:** implemented. The
  configuration-owner scanner now captures direct/imported/aliased `getenv`,
  aliases of `os.environ`, environment `.get()` calls and literal subscripts so
  credential owner checks cannot be bypassed by changing access syntax.
- **A116 — Give the optional local CLI GitHub token one reader:** implemented.
  The CLI inventory records `source.py` as the sole reader, documents that the
  token only improves public GitHub API rate limits, and adds an AST guard for
  literal environment access forms. CI's narrow token injection remains
  covered by the workflow-security contract.
- **A117 — Lock the RunPod completion-key environment boundary:** implemented.
  Tests now require the serverless wrapper's exact signer environment and the
  unprivileged GPU process's exact minimal environment, including the absence
  of inherited GitHub/AWS credentials. The ownership inventory records the two
  handoff stages and distinguishes argv-bound fingerprint/nonce values.
- **A118 — Give the legacy local CPU container one explicit environment contract:**
  implemented. The container-creation arguments and its deadline supervisor
  are tested against the same exact five-key run environment; unrelated
  inherited GitHub/database credentials are excluded from the smoke process.
  The configuration inventory links both stages to the separate local policy
  path owner.
- **A119 — Generate installable policy resources from normative policy files:**
  implemented. The repository policies are the edit authority; one deterministic
  copier updates the three package resources, and a test fails on stale bytes
  while confirming synchronization behavior. GPU limits, result handling, and
  paid authorization remain distinct policies.
- **A120 — Use current SPDX project license metadata:** implemented. The package
  declares the `MIT` SPDX expression and includes `LICENSE` through the current
  project metadata field, removing the setuptools deprecation path.
- **A121 — Give host Docker commands one environment builder:** implemented.
  `_bounded_output()` now requires its caller's explicit environment instead of
  duplicating a fallback allowlist, and `_docker_env()` is tested for exact
  host-variable projection and exclusion of ambient credentials.
- **A122 — Remove the unreferenced legacy Tiny-LM workload copy:** implemented.
  The active source tree contains the canonical `workloads/tiny-lm/`; the old
  three-file `gateway/workloads/tiny-lm/` copy had no active callers and only an
  archived workflow reference.
- **A123 — Give repository-owned CPU containers one hardening policy:**
  implemented. Gateway and Project CI now import the immutable Docker isolation
  flags from `gpu_control.container_runtime`; duplicate host-package copies
  were removed. An architecture test guards the single owner and both callers.
- **A124 — Give result payload shape/text validation one owner:** implemented.
  Provider result captures and result manifests share bounded-text validation
  in `gpu_control.results`; provider finalization's parallel implementation
  was removed. Exact-key validation was later generalized in A126.
- **A125 — Give RunPod positive-decimal parsing one owner:** implemented.
  REST v1/v2 costs and catalog/current pricing now use
  `gpu_control.pricing.parse_positive_decimal`, preserving RunPod-specific error
  types and messages while removing four duplicate parsers.
- **A126 — Give versioned objects one exact-key validator:** implemented.
  Execution plans, lifecycle receipts/observations, and result payloads now use
  `gpu_control.object_contracts.require_exact_keys`, while each caller retains
  its own error type and schema label.
- **A127 — Give plan and receipt decimal-string parsing one owner:**
  implemented. Serialized execution plans and lifecycle receipts now use the
  strict positive-decimal string parser in `gpu_control.pricing`, preserving
  their domain errors and rejecting non-string inputs.
- **A128 — Give provider timestamp formatting one error mapper:** implemented.
  Controller and result finalization now use the shared formatter in
  `gpu_control.providers.base`, preserving the provider contract error mapping.
- **A129 — Partition capacity-event tests by contract:** implemented. The former
  mixed state test module now separates persistence, journal polling, delivery,
  and CLI contracts; shared event/fake builders live in one helper, and all
  four suites are added to Gateway CI.
- **A130 — Partition provider-account lease tests by lifecycle contract:**
  implemented. Lease/migration, submission intent, recovery fencing, and cleanup
  cases now have separate modules; a shared persisted-run builder has one owner,
  and every suite is added to Gateway CI.
- **A131 — Partition PostgreSQL runtime-role tests by contract:** implemented.
  Database ACL/ownership, effective Store paths, and read-only schema checks now
  have separate suites with one shared role helper; all three run in PostgreSQL
  CI.
- **A132 — Partition local OAuth tests by lifecycle contract:** implemented.
  Authorization/PKCE, refresh/revocation, DCR lifecycle, and abuse limits now
  have separate suites with one challenge builder; all four run in Gateway CI.
- **A133 — Partition local-admission tests by execution contract:** implemented.
  Policy, plan identity, worker revalidation, and result binding now have
  separate suites with shared plan/policy builders; all four run in Gateway CI.
- **A134 — Partition worker recovery tests by lifecycle contract:** implemented.
  Result/cleanup, worker fencing, and timeout/cancellation now have separate
  suites; the shared plan builder is imported directly, and all suites run in CI.
- **A135 — Give every literal Modal runtime environment read an owner:**
  implemented in the Modal configuration test contract. The owner map covers
  deployment profile, credential, run-scoped, and provider-workload reads; the
  scanner reports previously unregistered literal keys across `get`, `getenv`,
  `pop`, `setdefault`, subscripts, membership checks, and imported/assigned OS
  aliases. Dynamic projections remain separately documented rather than folded
  into the literal-reader contract.
- **A136 — Make profile owners supply their adapter environment projections:**
  implemented. MAP and owner-selected settings now define separate projection
  functions in their existing domain owners; `provider_adapter.py` composes
  those outputs and no longer repeats both key lists. The ownership test checks
  the exact projection sets against its reader inventory and verifies adapter
  composition.
- **A137 — Treat the Kaggle child environment as a complete contract:**
  implemented. The explicit process-variable allowlist has one named runtime
  constant, the Modal AST ownership guard includes its statically enumerated
  keys, and Gateway's subprocess test asserts the full inherited-key set plus
  the dedicated Kaggle token and temporary HOME.
- **A96 — Keep the architecture map aligned with CI coverage:** implemented.
  The Gateway CI ownership row now includes provider-runtime, in-process API,
  and PostgreSQL integration jobs; the documented runtime graph snapshot
  remains at A90 because A94/A95 did not change runtime modules.
- **A94 — Partition the legacy Gateway experiment API contract suite:**
  implemented in this test-only batch. The former 1,625-line mixed module now
  has focused capability, admission, lifecycle, and provider-cleanup suites;
  shared evidence builders have one test-support owner. A dedicated offline
  Gateway API contract CI job runs these suites with the test-module guard.
- **A95 — Separate PostgreSQL contracts and run them against a disposable DB:**
  implemented in this test-only batch. Concurrency/admission, forward
  migrations, and OAuth rotation now have separate suites. Gateway CI runs the
  suites against a digest-pinned PostgreSQL 16 service rather than skipping
  them when no database URL is set.
- **A93 — Prevent duplicate Gateway test definitions from silently shadowing
  coverage:** implemented. Three byte-identical duplicate definitions in
  `test_postgresql.py` were removed, and the Gateway CI suite now runs an AST
  guard that rejects duplicate top-level test names.
- **A92 — Separate owner-connection contracts from capability/read-only status
  tests:** implemented in this test-only batch. Two connection cases and five
  public/read-only projection cases now have focused suite owners; all seven
  original test bodies remain unchanged.
- **A91 — Give prepare and execution MCP integration scenarios separate test
  owners:** implemented in this test-only batch. The 12 scenarios formerly in
  `experiment_tools.integration.test.js` now live in a prepare suite (8) and
  an execution/authorization suite (4); all assertion blocks were preserved.
- **A90 — Refresh the structural map from the current candidate:** implemented
  in this documentation batch. The map now distinguishes current graph
  measurements from dated historical evidence, lists the live source/test
  hotspots, and provides commands that reproduce the acyclic/reachable checks.
  The full source/review/deployment distinction remains in `docs/STATUS.md`.
- **A89 — Refresh the release snapshot after source/test batches:** implemented
  in the current documentation batch. `docs/STATUS.md` now identifies A87 as
  the latest runtime source, A88 as test-only, and records PR review/check
  state from GitHub separately from the last observed live Sites state.
- **A88 — Give owner-selected training integration tests contract owners:**
  implemented in the current test batch. Registration, GitHub source selection,
  and MAP plan authorization now live in separate integration files; their
  shared D1 fixture and assertions are preserved.
- **A87 — Give experiment preparation routing a domain owner:** implemented
  in the current source batch. `experiment_prepare_dispatch.js` owns source
  resolution, registered defaults and provider-specific prepare routing behind
  an owner-bound interface. The MCP transport dispatcher now composes this
  operation; validation and exact-head evidence are in `refactoring-progress.md`.
- **A86 — Complete the backlog/history separation:** completed in the current
  documentation follow-up. All 67 historical progress notes from the source
  backlog are preserved verbatim in the progress log, and no inline progress
  notes remain in the task pool.
- **A85 — Keep the task pool separate from completed-batch evidence:**
  initial migration moved the 37 standalone progress paragraphs; a subsequent
  audit found 30 list-form progress notes still in the task pool. A86 completes
  the migration and records the corrected inventory.
- **A84 — Keep current release status separate from architecture history:**
  implemented in the current documentation batch. The opening `STATUS.md`
  section now contains only the current PR/source, validated architecture
  evidence, review gates, last checked live-state date, and release work. Per-
  batch architecture evidence remains in `refactoring-progress.md`; dated
  product snapshots remain explicitly historical.
- **A83 — Give HTTP JSON syntax and UTF-8 decoding one owner:** implementation
  is in the current source batch. Request and response body readers share
  `json_codec.js` for strict UTF-8 decoding and JSON syntax parsing. Their
  byte limits, cancellation behavior, object-shape checks, and public errors
  remain at their transport/domain boundaries. A source guard protects this
  ownership.
- **A82 — Give bounded Sites provider JSON responses one decoder:** implemented
  in the current source batch. Modal, RunPod, and authenticated provider-adapter
  clients share strict UTF-8 decoding and top-level object checks after the
  common byte-limited response reader. Each caller retains its size, timeout,
  cancellation and stable error-code contract; a source guard prevents the
  three call sites from reintroducing local decoders.
- **A81 — Share bounded JSON decoding across RunPod API versions:** implemented
  in the current source batch. The v1 array-response and v2 object-response
  contracts use the common byte decoder for UTF-8, JSON syntax, and duplicate
  keys; version-specific response shapes, error detail handling, and secret
  redaction remain local.
- **A80 — Share bounded JSON object decoding for authenticated result bytes:**
  implemented in the current source batch. RunPod log results and Orbitune
  acceptance now use `gpu_control.json_object` for UTF-8 decoding, duplicate
  key rejection, and object-shape validation. Existing marker bounds,
  signatures, schemas and domain errors remain unchanged; the architecture
  guard now covers these byte-oriented contracts too.
- **A79 — Give Python UTC timestamp syntax one owner:** implemented in the
  current source batch. `gpu_control.utc_timestamp` now owns ISO parsing, UTC
  validation/normalization, and canonical `Z` formatting for core and RunPod
  callers. Gateway uses the same formatter and generic ISO parser for Docker
  epoch conversion. Domain error messages and whitespace rules remain at their
  existing boundaries; an AST guard prevents duplicate codec implementations.
- **A78 — Bound approved execution-plan JSON input:** completed in the current
  source follow-up. The shared JSON object decoder now enforces a 64 KiB ceiling
  for approved plans; exact keys and field-length limits keep valid plans well
  below the cap. A regression test rejects oversized input before parsing.
- **A77 — Give persisted control-plane JSON decoding one owner:** completed in
  the current source batch. `gpu_control.json_object` owns duplicate-key
  rejection and bounded object decoding for plans, lifecycle records, result
  manifests, and provider captures. Each domain retains its error type and
  payload ceiling. ADR 0030 records the boundary and AST guard.
- **A76 — Give RunPod evidence timestamps one owner:** completed in the current
  source batch. `providers/runpod_time.py` owns UTC validation, ISO parsing and
  `Z` formatting for RunPod evidence while each contract retains its error
  wording. ADR 0029 records the owner and guard scope.
- **A75 — Give Gateway errors and OAuth schema explicit owners; enforce a
  complete implementation graph:** source completed in the current batch.
  `errors.py` owns `GatewayError`, `oauth_schema.py` owns OAuth tables, and
  Gateway modules are acyclic under the package-boundary graph. A75 validation
  and review state are in `refactoring-progress.md`; ADR 0028 records the
  compatibility and migration constraints.
- **A74 — Separate provider contracts, adapters, and worker composition:**
  completed in the current source batch. Shared provider data/protocols now
  live in `backend_contracts.py`; `backend_factory.py` composes registry
  implementations. Local container execution no longer imports through the
  adapter implementation module, and the Gateway worker depends on the narrow
  contracts plus factory. Static package-boundary assertions protect these
  dependency directions. ADR 0027 records the boundary.
- **A73 — Put provider contract errors in the contract owner and guard core
  import cycles:** completed in the current source batch. `providers/base.py`
  owns `ProviderContractError`; `controller.py` re-exports the same object for
  compatibility, and `finalization.py` imports from the contract owner. A
  package-boundary test guards explicit runtime imports among reusable core
  implementation modules. Its scope excludes `__init__.py` aggregators and
  `TYPE_CHECKING` imports; Gateway is not yet covered by this Python graph
  check.
- **A72 — Reuse provider configuration snapshots in Capabilities:** completed
  in the current source batch. Modal CPU and RunPod configuration are parsed
  once per response and shared between route readiness and workload details.
- **A71 — Remove the unused RunPod readiness facade:** completed in the
  current source batch. After capability projection and provider construction
  moved to `inspectRunpodConfiguration`, no production caller used
  `runpodConfigured`; its tests now assert the owning configuration result
  directly.
- **A70 — Configuration ownership checks cover common access syntax:**
  completed in the current source batch. The Worker architecture guard now
  rejects protected bindings read through dot access, optional chaining,
  string-literal bracket access, or direct destructuring from `env`.
- **A69 — RunPod selected transport is authoritative:** completed in the
  current source batch. One configuration inspection now determines the
  selected direct/relay path, adapter readiness, and provider profile. An
  explicitly selected but unavailable relay no longer appears configured
  merely because a direct API key is also present.
- **A13 — RunPod profile has one parser:** completed in the current PR batch.
  `runpod_configuration.js` validates and normalizes the immutable image,
  endpoint, GPU, maximum price, pool, source SHA and transport availability.
  Provider readiness, planning, capability projection and pre-submit offer
  construction consume that profile. Direct API-key access remains confined
  to the provider transport boundary, and a static architecture check prevents
  consumers from reading profile bindings independently.
- **A14 — Colab connection tools pass the entrypoint contract:** completed in
  the current batch. The four advertised zero-argument Colab account tools
  were absent from the common runtime argument validator, so MCP calls failed
  with `INVALID_ARGUMENTS` before reaching their handlers. The contract test
  now checks advertisement, accepted empty input, and rejected extra input;
  an authenticated Worker-level test verifies the routes remain owner-scoped
  and fail closed when OAuth is not configured.
- **A15 — Separate training argument ownership:** completed in this batch.
  The central
  MCP argument router owns provider/workload dispatch; the training module
  owns MAP defaults, registration validation and training-specific bounds.
  Existing imports remain compatible while the training contract moves behind
  that boundary.
- **A16 — One Colab execution-bounds authority:** completed in this batch.
  `google_colab_execution_limits.js` owns the maximum runtime, per-file and
  aggregate artifact sizes, receipt size, and artifact count. Plan validation,
  generated runtime code, artifact retrieval, and receipt validation consume
  the same values. The separate 24 KiB MCP artifact response chunk limit is
  owned by `artifact_transfer_policy.js` and shared with artifact schemas and
  validators. Provider API request/response limits remain separate because
  they bound different trust and transport surfaces.
- **A17 — One Modal GPU admission interpretation:** completed in this batch.
  Capability projection and delegated submit both consume
  `modal_gpu_policy.js`; the Worker architecture check rejects direct reads of
  the admission binding elsewhere.
- **A18 — One delegated-list state projection:** completed in this batch.
  Delegated run state is computed once in the list query, then the projected
  value drives both state filtering and the public list row. Filtering remains
  before limit/cursor pagination.
- **A19 — Keep Modal GPU account constraints out of tool dispatch:** completed
  in this batch. The fixed T4 and $30.00 account evidence constraints now live
  beside Modal GPU admission policy; the MCP composition layer only forwards
  the provider evidence operation.
- **A20 — Give Colab artifacts one lifecycle owner:** completed in this batch.
  Artifact download, D1 index persistence, owner-scoped retrieval and chunk
  encoding now live outside Colab run-state transitions. Raw R2 reads/writes
  remain in the established artifact storage boundary; the public artifact
  chunk limit has one owner across MCP schema and validators.
- **A21 — Make RunPod's cost semantics honest:** source contract completed in
  this batch. Its estimate
  includes the documented default initialization window, submitted job TTL,
  and configured idle timeout. The plan explicitly says this is not a hard
  provider billing cap because endpoint overrides and automatic retries are
  not yet bound. Do not describe the Sites reservation as a RunPod charge
  limit. A provider-enforced all-attempt bound remains a release requirement
  before advertising a maximum RunPod spend.
- **A22 — One RunPod runtime and estimate policy:** completed in this batch.
  `runpod_execution_policy.js` is the authority for workload execution time,
  per-request execution timeout, job TTL, worker idle timeout, initialization
  assumption, and the estimated billable window. Plan validation/pricing and
  provider request construction now share it.
- **A23 — Intersect GitHub App and user repository permissions:** completed
  in this batch. OAuth setup stores the authenticated user's bounded
  installation repository set; listing and read-token creation require the
  exact repository to also be in that set. OAuth pages are bounded to 25
  repositories so metadata fits the shared response limit. Migration 0041 clears older
  connections lacking this proof. Scope snapshot limitations are recorded in
  [ADR 0014](decisions/0014-github-user-repository-scope.md).
- **A24 — Persist Colab cancellation through cleanup recovery:** completed in
  this batch. Cancellation is recorded before provider deletion; status and
  repeated submit honor the tombstone, retry cleanup, and do not resume code
  execution. Missing operation journals remain uncertain and do not falsely
  claim that no runtime exists.
- **A25 — Route owner-training recovery from the approved plan:** completed
  in this batch. The Modal adapter uses the signed owner-selected execution
  kind when recovering a run without its local submission journal.
- **A26 — Enforce one provider-spending owner:** completed in this batch.
  `mcp_request_auth.js` now fails closed if the deployment allowlist names more
  than one distinct identity, for both ChatGPT Sites and OAuth clients. This
  reflects shared provider credentials and budgets; multiple clients for the
  same owner remain supported. ADR 0015 records the invariant and the separate
  unresolved live Sites-header provenance check.
- **A27 — Finish cancellation and Colab terminal cleanup recovery:** completed
  in the current local batch. Modal cleanup reconciliation verifies both
  deterministic Sandbox names are absent before deleting run data, including
  recovery when the journal has no handle. Colab turns missing or invalid
  metrics after an exit-zero workload into a failed receipt so runtime cleanup
  proceeds. Focused and full local validation passed; code is pushed at
  `487ad1b`, with exact-head CI and review pending. No live provider action
  occurred.
- **A28 — Bound unauthenticated OAuth authorization state:** its initial
  daily-counter implementation was superseded. See A29 and A32 for the current
  reservation-ledger design and outstanding-request limits.
- **A29 — Make OAuth quota rollback exact and reject invalid Colab metrics:**
  completed in this source candidate. Each accepted authorization has its own
  reversible reservation, preserving prior quota use on failed consent
  creation; generated metrics reject non-finite and unsafe numeric values
  before receipt emission.
- **A30 — Keep empty Colab outputs from stranding cleanup:** completed in this
  source candidate. The generated runner excludes zero-byte artifacts and
  verifies the receipt with the production parser.
- **A31 — Verify the public Site owner identity boundary:** an anonymous POST
  forging the configured owner ID returned 401. This is useful boundary
  evidence, but a denial from a genuinely separate signed-in ChatGPT account
  and revocation behavior remain unverified.
- **A32 — Bound outstanding public OAuth consent work:** completed in this
  source candidate. Migration `0045` replaces persistent daily counters with
  atomic limits on unconsumed, unexpired consent requests; completed requests
  release capacity and abandoned requests expire after ten minutes. Migrations
  `0043` and `0044` are superseded in this candidate; verify the forward path
  before production.
- **A33 — Give owner OAuth protocols one Base64URL byte codec:** completed in
  this source candidate. GitHub App OAuth, MCP OAuth and Colab connection use
  `worker/base64url.js` for the shared alphabet/padding contract. Domain
  modules keep their protocol validation and public errors; an architecture
  guard prevents inline alphabet-conversion copies from returning.
- **A34 — Keep MCP OAuth presentation in the shared route boundary:**
  completed in this source candidate. OAuth state/domain code returns consent
  data; `mcp_oauth_routes.js` renders it with the Worker's shared HTML renderer
  so CSP, frame, cache and content-type policy have one owner. Escaping and the
  one-time CSRF cookie remain explicit at the HTTP boundary.
- **A35 — Keep source, live client contract, and release evidence distinct:**
  completed in this documentation batch. The current ChatGPT tool inputs,
  public anonymous response, paid-route status, PR head, and remaining
  cross-account uncertainty are recorded separately; the repository map's
  measured line counts and graph size now identify the same source checkpoint.
- **A36 — Expose unverified OAuth code destinations before owner consent:**
  source fix completed in this batch. Dynamic client names are not trusted
  identity; consent now displays the registered redirect origin as unverified
  and warns that it receives the authorization code. Exact-head Security
  Review must confirm the finding is closed before protected merge.
- **A37 — Keep training cleanup state authoritative:** completed in this batch.
  Provider execution terminality no longer projects as a completed training run
  before cleanup is confirmed. The same run remains `cleanup_pending`, only
  status reconciliation is offered, and result metadata is not persisted.
- **A38 — Verify the owner-only live identity boundary:** partially verified.
  The live Sites record is `public`, has one explicitly allowed account and
  zero external visitors. Authenticated ChatGPT capabilities reports one
  allowed owner and the current owner authorized. A direct unauthenticated
  `tools/list` POST carrying the actual owner account ID in
  `oai-authenticated-user-id` returned HTTP 403 before MCP data was returned.
  This demonstrates that copying the owner ID into an anonymous request does
  not authenticate it. Denial from a genuinely separate signed-in ChatGPT
  account and post-revocation behavior remain unverified; do not claim full
  cross-account acceptance until those checks pass.
- **A39 — Cancel owner-held prepared plans:** completed in this batch.
  `experiment_cancel` now atomically reserves a terminal cancellation row and
  expires only a still-prepared plan. It re-reads the owner-bound run after the
  D1 batch so a submit that won the race follows the existing provider
  cancellation path. Prepared-plan cancellation does not call a provider or
  allocate compute. SQLite-backed tests verify same-owner idempotency and
  cross-owner denial. Validation evidence is recorded in the dated progress
  log and the current source/release checkpoint.
- **A40 — Linearize RunPod cancel against provider creation:** completed in
  this batch. A RunPod run cancelled while queued becomes terminal before
  account-lease reservation. Submission rechecks that tombstone after its D1
  batch, and uses a compare-and-set cancellation checkpoint after pre-submit
  checks. Cancellation observed before the submit claim releases the unused
  per-run reservation and never calls RunPod. If the submit claim wins first,
  cancellation is reported as in-flight and same-run reconciliation must
  confirm whether a provider resource was created and cleaned up. A terminal
  `not_submitted` receipt lets status release an account lease after interruption
  between queue cancellation and submit recovery. SQLite-backed races cover cancellation after budget reservation,
  after queued-run creation, and during pre-submit checks.
- **A41 — Hide provider result references until cleanup is confirmed:** fixed
  in source. A recorded 2026-11-29 live `training_status` read for four MAP runs
  showed cleanup `unknown`; the older deployed response still included
  checkpoint metadata/provider download location and suggested checkpoint
  retrieval for successful runs. The source now returns only execution and
  cleanup state while cleanup is uncertain, and returns the bounded persisted
  result only after cleanup confirmation. A regression asserts checkpoint,
  artifact, and output fields are absent in this state. This is not a new run
  and does not resolve provider cleanup for the four existing records.
- **A42 — Keep provider budget truth in one capability projection:** fixed in
  source. A recorded 2026-11-29 live capability response nested adapter-owned
  budget fields beside the authoritative Sites budget, allowing contradictory limits and admission
  values to appear together. The Sites response now exposes its own provider
  budget once, labels adapter readiness separately, reports provider budget
  availability independently from a missing/incompatible owner runtime
  profile, and adds `plan_budget_admissible`. Regression coverage injects
  conflicting adapter budget values and verifies they are not surfaced.
- **A43 — Stop repeating GitHub setup checks when Site configuration is absent:**
  implemented in source. `GITHUB_APP_NOT_CONFIGURED`
  returns an empty next-action list and one setup-guide URL; connection
  status,
  start, and repository-list tools report the same actionable setup blocker.
  MCP descriptions, the operator Skill, and the setup guide tell agents not to
  repeat read-only status/start calls that cannot configure server-side
  credentials. Tests cover both a missing App and a partially configured App
  missing its OAuth/encryption settings. Deployment and GitHub App configuration
  remain separate release checks in [Project status](../STATUS.md).
- **A44 — Give Worker reachability one contract owner:** implemented in this
  batch. Packaging and architecture checks now use the same
  `assertWorkerRuntimeReachable` rule, and a synthetic orphan fixture verifies
  its failure message. The current 88-module graph contains no unreachable
  modules.
- **A49 — Use the migrated D1 adapter in Colab lifecycle tests:** completed in
  this batch. The lifecycle integration suite now shares the ordered full
  migration schema and transactional SQLite D1 adapter used by adjacent
  provider/store tests; its provider recovery behavior and domain assertions
  remain local.
- **A50 — Use one migrated D1 adapter in GitHub and MCP OAuth tests:** completed
  in this batch. The suites now exercise the ordered current schema through
  the shared adapter, retaining OAuth-specific setup and security assertions.
- **A51 — Use the shared D1 adapter in Colab connection and submit authorization
  tests:** completed in this batch. Their focused OAuth and one-use plan
  authorization contracts now run against the current migrated schema.
- **A52 — Remove the last Colab MCP client test database wrapper:** completed
  in this batch. The OAuth-backed client contract now uses the same migrated
  D1 fixture.
- **A53 — Complete Sites test database fixture normalization:** completed in
  this batch. The remaining read-model and Worker route tests now use the same
  migrated DB adapter; scripted query-result fakes remain for tests that
  intentionally isolate projection behavior.
- **A54 — Guard the shared SQLite fixture boundary:** completed in this batch.
  The architecture check now rejects direct `node:sqlite` imports from Worker
  tests and additional test-support modules.
- **A55 — Split the broad Worker integration suite by contract:** completed in
  this batch. The former 1,873-line `index.test.js` is now five focused suites
  for authentication/capabilities, Modal GPU policy, Modal CPU lifecycle,
  experiment tools, and delegated lifecycle. Shared plan/environment setup has
  one test-support owner; all 38 scenarios remain present. See the progress log
  for exact-head validation. No runtime behavior changed.
- **A56 — Give Modal CPU source and image identity one configuration owner:**
  completed in source. `modal_cpu_configuration.js` validates and normalizes
  the pinned repository, source SHA, registered image digest, and workload
  fingerprint. Planning, capability projection, provider health, submission,
  and result verification consume that profile; a static architecture check
  prevents direct environment reads from returning. Existing external plan and
  result contracts are unchanged. Exact-head CI, Project bridge, and Sites
  provider runtime workflows pass on the current PR head.
- **A57 — Share canonical bytes for signed Gateway authorizations:** completed
  in source. Paid-execution and provider-credit envelopes now use
  `gpu_control.canonical_json` after retaining each domain's strict scalar and
  size checks. The Gateway CI suite now executes both signed-envelope test
  modules, and the root architecture test guards the shared implementation.
  Existing signature bytes passed their contract tests. Codex Security's diff
  scanner could not resolve this linked worktree, so independent security
  review remains outstanding; see the progress log.
- **A58 — Centralize raw Gateway plan and request digests:** completed in
  source. `gpu_control.canonical_json.sha256_digest` now owns the canonical
  JSON-to-hex digest; namespaced core fingerprints derive from the same helper.
  Gateway plan fingerprints and service request hashes consume the raw-hex
  form, preserving persisted formats. A static guard prevents duplicate JSON
  or SHA-256 logic from returning.
- **A59 — Make canonical object-key ordering consistent across runtimes:**
  completed in source. JavaScript's default UTF-16 key sort disagreed with
  Python's Unicode code-point order for supplementary-plane property names.
  The Worker now uses code-point ordering, and the shared Worker/Modal byte
  vectors cover the U+E000/U+10000 boundary. Python core verifies the same
  ordering while retaining its existing ASCII-escaped fingerprint bytes.
  Local Worker, Modal, Python-core, and full Sites checks pass. Exact-head CI
  1191, Project bridge 987, and Sites provider runtime 730 pass.
- **A60 — Keep GitHub App bindings behind one configuration owner:** completed
  in source. MCP OAuth and the shared GitHub callback now consume a checked,
  secret-free OAuth client projection; GitHub tools consume a checked public
  app slug. A Worker architecture rule rejects direct GitHub App binding reads
  outside `github_app_connection.js`. The full Sites suite passes 256/256; the
  89-module Worker graph, build, artifact validation, and `git diff --check`
  pass. Exact-head CI 1193, Project bridge 989, and Sites provider runtime 732
  pass.
- **A61 — Keep provider-adapter bindings behind one configuration owner:**
  completed locally. RunPod consumes a safe adapter status projection from
  `provider_adapter_client.js`, preserving the existing missing-versus-invalid
  error contract. A static architecture rule rejects raw adapter binding reads
  outside that module. The full Sites suite passes 256/256 and the 89-module
  Worker graph remains acyclic. Exact source commit
  `64183011c14203808a0346437ce1252e04185ed3` passes all seven required jobs:
  CI run `46253032189`, Project bridge `46253032085`, and Sites provider
  runtime `46253032072`.
- **A62 — Give authenticated Sites owner IDs one syntax rule:** completed in
  source. GitHub connection, Colab connection and operation storage, training
  authorization, RunPod relay and the adapter client now consume
  `owner_identity.js`; the previous identical predicate existed in six
  implementations. Two focused tests lock accepted and rejected boundaries,
  and the architecture guard prevents copies. The full Sites suite passes
  258/258 and the acyclic/reachable Worker graph has 90 modules. Exact source
  `4785030e0fcbfeb906160cad932b21e478af3f70` passes CI run `46253745341`,
  Project bridge `46253745338`, and Sites provider runtime `46253745339`. ADR
  0017 distinguishes syntax checking from authentication and other identifier
  domains.
- **A63 — Give lowercase hexadecimal syntax one authority:** completed in
  source commit `a73d8ce0a9e8373996de01569272d0e6635a16e0`. `hex.js` now owns
  lowercase-hex validation, fixed byte-length fragments, and anchored schema
  patterns. Runtime validators, composite-format regexes, and MCP schemas use
  those helpers while retaining distinct meanings for run IDs, commits,
  fingerprints, nonces, and digests. The architecture guard rejects copied
  hex character classes. Full Sites tests pass 260/260, the reachable Worker
  graph remains acyclic at 90 modules, and migration, build, artifact, and diff
  checks pass. ADR 0018 records the boundary; exact-head remote checks are
  CI run `46255736318`, Project bridge run `46255736470`, and Sites provider
  runtime run `46255736324` pass.
- **A64 — Make schema hexadecimal length exact at end of input:** completed in
  source commit `c2059985f76330484f288b17b48b43c0fa6baf24`. JavaScript's `$`
  anchor also matches before a final line terminator, so an MCP schema could
  accept a value the runtime byte-length validator rejected. `hex.js` now
  emits an absolute-end assertion and tests reject final LF and CRLF. The full
  260-test Sites suite, 90-module graph check, build, artifact validation, and
  `git diff --check` pass. Exact-head CI run `46256156831`, Project bridge run
  `46256156818`, and Sites provider runtime run `46256156899` pass.
- **A65 — Give R2 artifact binding capability one authority:** completed in
  source commit `9c7e01eb8b2a451fb8dd4971d0d78cfe6d19dd1a`.
  `run_artifacts.js` now owns the `BUCKET` read/write readiness check
  as well as artifact object access. Colab requires that owner to verify both
  read and write operations; Modal CPU configuration checks only write
  capability. The architecture guard rejects direct `BUCKET` references from
  other runtime modules. The full Sites suite passes 261/261, the Worker graph
  remains acyclic and reachable across 90 modules, migration replay, build,
  artifact validation, and `git diff --check` pass. The batch's read-only
  independent review found no concrete regression. The next PR head containing
  this source and its documentation passes exact-head CI run `46257381087`,
  Project bridge run `46257381113`, and Sites provider runtime run `46257381094`.
- **A66 — Give Python control-plane lowercase-hex syntax one authority:**
  completed in source commit `26051b4`. `src/gpu_control/hex.py` owns fixed
  12/32/40/64-digit fragments and patterns, inclusive 12–64 and 32–64 ranges,
  and prefixed SHA-256 patterns used by the reusable core and Gateway.
  Existing validation, Pydantic schemas, and composite image/container formats
  consume those definitions. Public request normalization that intentionally
  accepts uppercase commit SHAs remains separate. A static architecture test
  rejects duplicate lowercase-hex character syntax across both runtime
  packages. Root tests pass 644 with one skipped and five subtests; Gateway
  tests pass 575 with 26 skipped. Exact-head CI run `46258415719`, Project
  bridge run `46258415731`, and Sites provider runtime run `46258415725` all
  pass.
- **A67 — Keep fixed-width hex contracts aligned across runtimes:** completed
  in source commit `85a0f67`. A shared JSON corpus contains valid and invalid
  fixed-width run IDs, commit SHAs, and SHA-256 values, including uppercase,
  non-hex, wrong-length, LF, and CRLF cases. Sites tests check its production
  MCP schemas and Worker validator; Gateway tests check its production
  `ResultV2` Pydantic fields; core tests check the shared Python helper. The
  corpus supplements, rather than replaces, language-specific contract tests.
  Root tests pass 645 with one skipped and five subtests; Gateway tests pass
  576 with 26 skipped; Sites tests pass 262/262. The Worker graph is acyclic
  and reachable across 90 modules; migration replay, build, and artifact
  validation pass. Read-only independent review found no concrete regression.
  PR head `ca4f5cc72f5f5384b69e7ff22716e2344be91b15` passed exact-head CI run
  `46259617755`, Project bridge run `46259617753`, and Sites provider runtime
  run `46259617737`.
- **A68 — Give Google Colab encryption readiness one owner:** completed in
  source commit `56bdbc6`. Both OAuth setup and callback routes now use
  `googleColabConnectionConfigured`, which validates the OAuth callback and
  exact 256-bit token-encryption key. Neither route reads the key directly.
  The Worker architecture guard prevents future raw reads outside
  `google_colab_connection.js`; a route test verifies malformed key settings
  fail before D1 access. The full Sites suite passes 263/263; its 90-module
  graph, D1 migration replay, build, artifact validation, and diff check pass.
  Independent read-only review found no concrete regression. Exact-head checks
  pass: CI run `46260340394`, Project bridge run `46260340401`, and Sites
  provider runtime run `46260340478`. The Codex Security scanner could not start
  because the linked worktree was unresolved.
- **Next:** close the P0 owner-only ChatGPT release path in A0–A2: validate the
  identity boundary with a genuinely separate account, complete required
  exact-head independent security review and protected merge, apply migrations
  and deploy, verify the connected ChatGPT tool schemas use repository/default
  inputs without asking the owner for commit, retry key or internal IDs, then
  prove an owner-selected run and cleanup end to end. Continue provider-boundary
  cleanup only when it does not obscure or postpone those usability and access
  guarantees. Keep authorization, budget, admission, pricing, and
  provider-lifecycle concepts distinct.

## P0 — release truth and runnable ChatGPT path

### A0. Reconcile branch, review, deployment and provider acceptance

- **Evidence:** owner-selected Modal source paths are present
  in the repository. Source, merge, review, CI, migration, deployment,
  configuration and end-to-end acceptance are separate facts. Their changing
  current values belong only in [Project status](../STATUS.md); the activation
  gate belongs to `policies/repository-state.yaml`.
- **Work:** keep one compact release record in Project status and refresh its
  external facts from GitHub, Sites and provider accounts before release
  decisions. Do not copy transient PR heads, check results or live settings
  into architecture task descriptions.
- **Current agent-first invariant:** a user describes the experiment in a
  compatible MCP client; the agent resolves authorized source and compatible
  external GPU, carries IDs/provider details internally, and returns verified
  result and cleanup. ChatGPT chat/Work is an important client, not a product
  boundary. The selected external providers are Modal, Kaggle, Hugging Face
  Hub/ZeroGPU, and RunPod. Colab is retired and must not be offered or receive
  new execution requests; owner-scoped reads of historical runs/artifacts
  remain available. Neither source status nor local tests prove deployed
  readiness or a live run. Fixed-workload support does not imply arbitrary
  repository execution.
- **Done when:** no current-state document promotes PR source or old canaries
  into present-day deployed capability; the first-run ChatGPT prompt names
  actual available actions and blockers.

### A1. Make the owner-selected experiment a complete conversational journey

- **Evidence:** source modules exist for GitHub App selection, registration,
  default-branch pinning, manifest/lock inspection, plan, staging, isolated
  custom Modal Sandbox, outputs and cleanup. `experiment_capabilities`
  exposes owner-selected readiness separately from fixed workloads.
  `OWNER_TRAINING_ADMISSION_ENABLED` is independently gated; policy is parked.
- **Security correction merged via PR #70:** the GitHub Setup URL installation ID no
  longer binds directly to a Sites owner. A one-time GitHub user OAuth+PKCE
  flow proves access to the exact installation before binding. Forward
  migration 0033 invalidates older, unverified bindings. Modal CPU/memory hard
  limits, workload-readable staged wheels, manifest-Python wheel resolution,
  and the delegated artifact route are also enforced in source.
- **Account-budget boundary:** MAP L4 plans require a
  short-lived operator-observed Modal Workspace usage/price record for the
  `$1.00` account limit. The record is bound into the approved plan, displayed
  on its confirmation page, checked before dispatch, and constrained by a
  hard `$1.00` Sites monthly maximum. It is not a signed live billing API
  attestation. Account-side limit evidence and current release readiness are
  tracked in [Project status](../STATUS.md).
- **Remaining:** verify current release blockers in
  [Project status](../STATUS.md) before acting; this task pool does not assert
  that account settings, provider admission, deployment, or cross-account
  isolation are currently ready. Product acceptance still requires an actual
  compatible-client lifecycle through result retrieval and cleanup. Current PR
  heads, CI, deployment and live account state remain only in Project status.
  Source/tests do not close product acceptance.
- **Work:** from a request such as “try training this repository,” resolve the
  named repository from the coverage of the owner's connected GitHub App
  installations and current linked-user access. An **All repositories**
  installation makes every current and future repository in that account or
  organization eligible for this source check without selecting each
  repository during installation; GitHub's **Only select repositories** option
  remains narrower. Then pin the current default commit, inspect the contract,
  and select only a currently compatible and admitted external GPU route. The
  agent generates and carries internal registration/run IDs; it never asks
  the user to find or provide them. It previews bounded defaults, presents
  the exact destructive MCP confirmation once, submits idempotently, polls
  the same run, retrieves bounded metrics/artifacts, and verifies cleanup.
  Ask only for a missing product choice such as repository when the request is
  ambiguous. Keep missing capability explicit; never silently fall back to a
  different or paid provider.
- **Product requirement:** the user can make an ordinary-language request in
  ChatGPT/Work or another authenticated compatible MCP client, such as “try
  this experiment.” The agent discovers the owner-selected repository and
  current executable routes, carries all internal IDs, and chooses a
  compatible external GPU without requiring a separate CLI or a pre-registered
  workload. Every client uses the same owner, plan, budget, run, artifact, and
  cleanup contract. A local/container-only result does not satisfy this
  requirement.
- **Client quickstart (2026-11-29):**
  [`MCP_CLIENTS.md`](../../sites/gpu-control-sites/MCP_CLIENTS.md) now includes
  a copyable owner-selected repository prompt and a read-only capability
  prompt. It directs the agent to keep IDs internal, prefer an actually
  available free route, avoid paid fallback, verify result/artifact/cleanup,
  and stop for missing owner decisions. It explicitly defers to the current
  MCP release rather than presenting PR source as deployed capability.
- **Provider sequence:** Modal GPU is the first owner-selected implementation.
  Colab is retired from the GPU Control product route. Do not restore its
  hosted MCP adapter, CLI adapter, OAuth connection, or provider sequence.
  Preserve historical run/artifact reads without contacting Google. The
  selected four-provider scope and live release facts are tracked separately
  in [Project status](../STATUS.md). Kaggle and Hugging Face fixed-workload
  routes do not imply arbitrary-repository support.
- **RunPod implementation constraint (2026-11-28):** its fixed Serverless
  endpoint executes a deployed custom worker image; queue endpoints document
  retry-on-failure behavior. The per-job policy exposes execution timeout and
  TTL, but available documentation does not establish that arbitrary source
  can run with Modal's separate staging/GPU-Sandbox boundary, no-egress rule,
  or one-attempt billing bound. Do not retrofit the fixed canary. First prove
  per-job isolation, worker-reuse cleanup, retry accounting, durable artifact
  capture, and current endpoint semantics under [ADR 0008](decisions/0008-runpod-owner-selected-execution.md).
  If those guarantees cannot be shown, RunPod must not advertise the
  owner-selected route.
- **Done when:** ChatGPT/Work and compatible remote MCP clients expose the same
  owner-selected path through the common MCP contract; the agent resolves
  repository and commit without asking
  for internal IDs; compatible, authorized external GPU routes are selected
  from current capability evidence; and current acceptance proves plan through
  result retrieval and cleanup for each advertised owner-selected provider.
  No release claim based solely on unit tests, a plan, a staging sandbox, or an
  old run.

### A2. Resolve release gates without confusing them with user approval loops

- **Evidence:** user intent should survive prepare/status calls; native MCP
  confirmation of a destructive write is a client boundary. Repository policy
  separately requires exact-head CI, independent security review, and live
  activation gates.
- **Work:** document the distinct actors and each gate. Remove duplicate
  conversational questions for an already explicit run request; retain native
  write confirmation and hard review/security requirements.
- **Done when:** agent never asks the user to repeat the same run request, and
  never presents repository approval, security review, provider admission, or
  client write confirmation as interchangeable.

## P1 — authority, state and provider boundaries

### A3. Enforce lifecycle authority across D1, adapter journal and provider

- **Evidence:** Sites D1 stores owner-visible plans and cleanup evidence;
  route-specific recovery records exist for RunPod account leases, Colab
  runtime operations, and Modal GPU admission; the Modal custom-training
  adapter also stores dispatch recovery in Modal Dict. Volumes stage source,
  checkpoints and artifacts.
- **Current ownership:** ADR 0002 defines D1 as product authority for owner,
  immutable plan, one-time reservation, authorization, budget and verified
  cleanup; provider-specific records as bounded operation/recovery state; and
  provider inspection as execution evidence. RunPod and Modal use different
  recovery identities and transitions; legacy Colab records are read-only and
  never contact Google. Missing or conflicting
  observations stay uncertain and never authorize a replacement allocation.
- **Work:** verify this rule across fixed Modal, RunPod, Kaggle, Hugging Face and
  owner-selected routes; define journal retention and recovery after adapter
  data loss. Keep secrets and raw large artifacts out of D1. The current
  `experiment_reconcile` is an explicit owner-authenticated MCP call, not a
  scheduled background worker; do not promise recovery after a chat closes.
  Owner-selected `training_*` runs also have no background reconciler. Decide
  and verify a durable background execution host before making unattended
  cleanup an advertised property.
- **Done when:** each route has one transition authority, cross-layer tests
  cover response loss, duplicate delivery, provider terminal mismatch and
  cleanup pending without duplicate allocation, and journal retention cannot
  strand a run or erase the only recovery evidence.
- **Historical source inventory (2026-11-28):** `provider_account_leases` and its
  event table fence RunPod account-scoped dispatch; `google_colab_run_operations`
  binds the Sites run to Colab runtime/session/execution recovery; the D1
  `modal_gpu_active_lease` coordinates the fixed Modal GPU lane; and Modal Dict
  fences custom-training Sandbox creation. This inventory documents distinct
  responsibilities; it does not yet prove every route's response-loss,
  terminal-state, cleanup, or durable-record-loss behavior.
- **Modal journal retention gap and mitigation (2026-11-28):** the custom-
  training `submission_store` is a Modal Dict. [Modal's current security
  guide](https://modal.com/docs/guide/security#data-privacy) says Dict entries
  expire after seven days without a read or write. The candidate now stores a
  bounded terminal result projection in D1 and passes the exact owner-bound D1
  plan on status, cancellation, checkpoint and artifact calls. If the Dict is
  absent, the adapter recovers only the deterministic Sandbox or the run-scoped
  Modal Volume's validated `result.json`; it never starts a replacement. A
  missing/contradictory plan, resource or receipt remains uncertain. This
  closes the sole-journal gap for this source path, but does not add a
  background reconciler. Modal Volumes persist until deleted and may incur
  storage charges ([Volumes guide](https://modal.com/docs/guide/volumes)); an
  explicit artifact retention/deletion policy remains open. This source change
  is not deployed or live-provider evidence.
- **Colab lifecycle evidence (2026-11-28):**
  `worker/google_colab_lifecycle.integration.test.js` exercises the real Sites
  lifecycle and migration with a SQLite-backed D1 adapter and a deterministic
  fake Colab MCP endpoint. It covers a lost `create_runtime` response,
  same-request-ID recovery, execution failure, and run-owned runtime deletion.
  A negative case rejects a non-empty delete response, preserves
  `cleanup_pending`, then recovers from an exact empty success response without
  replaying execution. Both normal status recovery and explicit cancellation
  use the same exact-empty deletion validator. Google's documented
  `delete_runtime` response is an empty protobuf message. This is source-level
  evidence only; it does not prove Google's live behavior, provider terminal
  mismatch, or live GPU execution. A submitted D1 plan whose Colab operation
  journal is missing now reports `uncertain` with provider allocation and
  cleanup unknown. Status, cancellation, and repeated submit fail closed
  without calling Colab or creating a replacement runtime. This prevents a
  false `prepared` result and duplicate allocation; it cannot reconstruct lost
  provider evidence, so manual reconciliation remains necessary.
- **Modal journal-loss audit (2026-11-28):** the fixed delegated Modal path
  retains `submit_attempted_at` in Sites D1, reconstructs only its deterministic
  provider handle, and never retries submit during status/cancel. If Modal Dict
  has lost the matching claim, the adapter rejects the handle; Sites returns
  `SUBMISSION_OUTCOME_UNCONFIRMED`. The existing integration test covers this
  missing-claim path. Owner-selected custom training has a separate D1
  dispatch claim: a repeated submit returns the saved local plan state, while
  status/cancel maps an adapter `not_found` to `uncertain`, so the route also
  fails closed. A new integration test verifies that missing custom-training
  adapter state reports provider allocation and cleanup as unknown, does not
  claim cancellation, and does not repeat submit.
- **RunPod cancellation evidence (2026-11-28):** a cancel request during an
  ambiguous submit is now persisted on the owner-bound D1 run. If the same
  provider receipt later becomes available, status synchronization cancels
  that job and confirms cleanup. Until then, `experiment_cancel` reports
  `pending`/`uncertain` instead of claiming completion. Missing account lease
  and provider-job recovery now surface as stable bounded MCP errors. This does
  not resolve lost account-lease records or prove the live relay contract.
- **RunPod terminal/lease recovery (2026-11-28):** terminal run state and
  cleanup receipt are written before the account lease's final transition. If
  that D1 write fails, status previously returned the confirmed terminal run
  while leaving some lease states unreleased. `resumeTerminalAccountLease`
  now resumes only the D1 lease transitions allowed by the exact saved cleanup
  receipt. SQLite-backed lifecycle tests inject failures after cancellation
  and ambiguous-submit TTL terminalization, then prove recovery releases the
  same lease without repeating provider cancellation or creating another job.
  Missing lease records and live provider behavior remain separate open cases.
- **Adapter operation error boundary (2026-12-01):** authenticated provider
  operations no longer map downstream `ValueError`, `PermissionError`, or
  `FileExistsError` to invalid delegation/replay responses. Those codes apply
  only while validating the signed request. Artifact and checkpoint failures
  use a bounded retrieval error, while logs retain the verified tool, a
  contract-allowlisted error code, and exception type. Provider-specific
  credential-expiry classification and live adapter behavior remain
  unverified. See ADR 0153 and the progress record.
- **A191:** a SQLite-backed lifecycle test now deletes the RunPod account lease
  while preserving the active D1 run and job ID. It verifies that status
  returns `RUNPOD_ACCOUNT_LEASE_MISSING`, makes no provider read or cleanup call,
  allocates no replacement job, and does not rewrite the run. Manual
  reconciliation after actual journal loss remains necessary.

### A4. Retire or isolate the legacy Gateway service without losing its real callers

- **Evidence:** the user-facing product boundary is Sites; `gateway/app.py`
  labels its FastAPI app a local compatibility entrypoint. The repository still
  contains the FastAPI/OAuth/SQLAlchemy/PostgreSQL API, worker, Compose and
  systemd deployment templates, plus their historical service tests. Current
  `gateway-ci.yml` selects separate Sites-owned provider-runtime, in-process
  Gateway API, and PostgreSQL contract groups; it does not run all Gateway
  integration, deployment, local-provider, or packaging modules. The exact
  routine/opt-in module ownership is recorded in the dated inventory below and
  should be reviewed by contract.
  `.github/workflows/project-checks-ci.yml` uses only `project_control/`.
  The retired comment-to-Gateway bridge had no active workflow and its disabled
  CLI, FastAPI routes, policy and tests have now been removed. These source
  facts do not prove that nobody outside this repository uses the legacy
  package or deployment files.
- **CI module inventory refreshed (2026-12-05):** the three routine manifests
  select 105 of 110 top-level `test_*.py` modules (14 provider-runtime, 83 API,
  and 8 PostgreSQL modules); the remaining five are explicitly opt-in in
  `gateway/tests/ci/opt-in.txt`. The test-module contract verifies that every
  top-level test module is assigned exactly once to routine CI or to an
  opt-in reason. This replaces the stale 57-of-82 snapshot. Nested helper
  modules are not test modules and are not included in this count.
- **Caller inventory refreshed (2026-12-05):** in-repository consumers are
  concrete, even though no production Gateway dependency is intended:
  `gateway-ci.yml` installs and runs provider-runtime compatibility, in-process
  Gateway API, packaging, deployment-unit, and PostgreSQL contract suites;
  `gateway/Dockerfile` and `gateway/Dockerfile.worker` build API/worker images;
  `gateway/docker-compose.yml` and `gateway/deploy/*.service` expose local or
  host-level launch contracts; `gateway/modal_worker.py` defines an optional
  scheduled Modal worker; and Python package-boundary/provider tests import
  `gpu_gateway` and enforce its namespace. These are source-level callers and
  contracts, not proof of currently deployed resources. Modal workspace state,
  external clones, and operators outside this repository were not inspected.
  Therefore removing the Gateway package, deployment files, or Modal worker
  would be a breaking product/operations decision, not a dead-code cleanup.
- **Decision:** do not treat Gateway as a production deployment. Keep its two
  remaining concerns separate: provider-runtime compatibility imports and
  legacy Gateway service code. The Sites transport is named
  `provider_adapter_client.js` because it calls the authenticated Modal provider
  adapter. Historical D1 table names and `GATEWAY_DELEGATION_*` error codes are
  retained for compatibility; they do not imply a runtime dependency on the
  legacy Gateway service.
 each retained module has a
  caller or an explicit archival reason.

### A5. Keep provider metadata, runtime capability and budget separate in one read model — implemented at source

- **Status:** architecture boundary and existing enforcement audited at A145;
  runtime code was already in place before this documentation batch.

- **Evidence:** `workloads/provider-catalog.json` is the authority for the
  Sites product's stable provider/route metadata and generates
  `worker/provider_catalog.js`. `scripts/generate_workload_registry.mjs`
  validates provider references, billing classifications, and workload-to-route
  consistency. Mutable budget policies and reservations are owned by Sites D1
  and projected by `worker/provider_budget_policy.js`; current configuration,
  admission and provider readiness are combined by
  `worker/provider_capabilities.js`. These values have different lifetimes and
  cannot be collapsed into a static catalog. The Python
  `src/gpu_control/capabilities.py` models time-bounded hardware, pricing and
  quota evidence for the Python control library; it is not the Sites execution
  capability contract. Modal's compute provider, per-route execution support,
  and adapter-host role are also distinct facts. ADR 0004 is superseded by
  ADR 0005 for Modal reservation authority.
- **Decision:** expose one agent-facing capability read model assembled from
  these separate authoritative inputs. Keep stable provider/route identity and
  billing classification in the generated catalog; keep mutable budgets in
  their owning D1 policy and reservation ledgers; keep readiness derived from
  current configuration, admission and provider evidence. Never infer an
  executable route from a configured adapter host, and never treat a Sites
  reservation as a provider billing cap. Preserve Python's evidence model as a
  separate contract unless a real cross-runtime consumer demonstrates shared
  semantics.
- **Work:** audited the generated provider catalog, D1 budget projection,
  capability read model and existing contract tests. No duplicate test or
  runtime refactor was needed for these boundaries. Keep the Python evidence
  model separate; revisit only when a real cross-runtime consumer requires
  shared semantics.
- **Completion evidence:** the generator validates provider IDs, route
  references, billing classifications and workload-to-route consistency;
  `provider_budget_policy.test.js` checks D1 budget authority, scope and
  fail-closed behavior; `capabilities_and_public_status.integration.test.js`
  checks the composed route projection, admission blocker, adapter-configured
  but disabled Modal GPU, and unconfigured free route. The complete Sites
  suite passes 269/269, its Worker graph is acyclic across 92 modules, and the
  generated registry is current (`npm test` in `sites/gpu-control-sites`).

### A6. Retire the hosted Colab route (supersedes the earlier integration goal)

**Superseding product decision (2026-12-01):** Colab is not one of the
supported compute providers. Do not create new Colab jobs or surface Colab as
an execution candidate. PR #81 removes Colab provider selection, MCP discovery,
capabilities, prepare/submit/recovery, and OAuth routes while preserving
owner-scoped reads of historical run/artifact records and already-applied
migrations. PR #81 remains open and Draft; no production code, Google OAuth
credential, runtime, or session was changed by that source candidate. External
Google runtime/session state was not independently inventoried. Keep the
historical rationale and prior implementation record below for provenance;
this retired integration plan must not be resumed.

- **Historical evidence (2026-11-28):** Google's official hosted Colab MCP exposes
  runtime discovery/allocation, code execution, session/runtime deletion, and
  subscription lookup. It supports Google OAuth/ADC but no dynamic client
  registration. The current official CLI supports headless Linux/macOS
  automation, ephemeral `colab run`, and `colab usage` account CU/balance
  display. Current CLI OAuth tokens use the OS-native keyring, while session
  metadata/history live under `~/.config/colab-cli/`; both are separate from
  Sites D1. Direct CLI jobs do not create Sites run records. A Worker cannot
  launch the CLI. The former macOS Runner, Keychain bearer and `/runner/*`
  path are explicitly retired and must not be restored. Colab's documented
  hosted API does not provide a per-run dollar quote or CU balance.
  **Policy evidence (2026-11-28):** the documented `get_subscription` schema
  returns only the tier, not CU balance. Google's usage policy restricts remote
  control, notebook-UI bypass, and distributed workers on managed runtimes
  when the account is free or has no positive CU balance. A future exact plan
  therefore needs a fresh GPU eligibility check and an explicit owner
  attestation of positive CU in the same native submit confirmation; there is
  no API-backed balance proof or USD ceiling. Free-tier execution without
  positive CU is disallowed. Sites must never purchase a Pay-As-You-Go top-up.
- **Superseded decision:** GPU Control's owner-bound API/MCP is the one product
  control plane; ChatGPT chat/Work is the primary client, not the only client. ChatGPT,
  Codex, and future local/CI clients should use the same plan authorization,
  provider adapters, run ledger, results, and cleanup contract. Implement the
  hosted Colab MCP as a provider adapter with a one-time, owner-scoped Google
  OAuth connection. Encrypt refresh credentials in the Sites trust boundary
  and keep Google tokens away from the agent/workload. The official Colab CLI
  can run standalone CI jobs, but direct CLI jobs are not GPU Control runs. A
  CI execution host can join the product route only through the same
  owner-bound job, lifecycle, artifact, and cleanup contract; it must not
  create a second control plane or silently fork the ledger. Add another
  client only when it can call the shared control-plane contract under the
  same owner identity and authorization.
- **Historical implementation (2026-11-28):** owner-bound Google OAuth and
  encrypted refresh credentials; fixed hosted-MCP client; public immutable
  source prepare; shared exact-plan submit; stable runtime/session/execution
  journal; status-driven recovery; owner-scoped cancellation; bounded checksum
  verified R2 artifacts; shared status/result/list/reconcile routes; provider
  catalog and budget semantics. The same MCP contract is available to ChatGPT/
  Work and any authenticated compatible MCP client. Exact submit requires a
  positive-CU attestation; migration `0039` persists the exact-call value in
  the plan authorization row and treats prior records as false.
- **Historical release gates (no longer an active provider plan):**
  independent security review, production configuration and migrations
  `0034`–`0039`, and one
  owner-authorized bounded GPU run that independently verifies GPU, output
  digests, terminal state, and cleanup.
  No live provider runtime was used by this local validation. The plan
  discloses `network_egress: unrestricted`, unknown account CU/USD cost, no
  automatic top-up or paid fallback, and deletion of only the run-owned
  runtime after artifact collection. No live provider runtime was used in
  source validation. Keep live admission closed until release gates pass.
- **Historical CLI boundary:** `google-colab-cli` can be used directly by an
  authenticated local/CI agent, and its documented `colab run` command is designed for
  ephemeral automation. Such jobs are outside the GPU Control run ledger. A
  client that needs shared history should call the same GPU Control MCP
  lifecycle; do not add a parallel CLI adapter or second run ledger. A Colab
  GPU workflow in GitHub Actions is not authorized by the current `parked`
  policy, which forbids provider-secret references and GPU workflows. Before
  reconsidering it, establish a supported non-interactive identity, ensure the
  exact job is represented in the shared owner/run/budget/cleanup ledger, and
  add an explicit policy exception. Ordinary PR CI must remain offline.
- **Retirement acceptance:** Colab does not appear in provider catalog,
  capabilities, MCP tools, or new-run routing; stale execution calls fail with
  `PROVIDER_RETIRED`; historical run and artifact reads remain owner-scoped;
  existing migrations are preserved; other four-provider contracts pass.
  PR #81's exact-head source checks pass, but merge, deployment, external Google
  runtime/session inventory, and live release verification remain separate
  facts in [Project status](../STATUS.md).

### A13. Release and verify owner-bound OAuth for non-ChatGPT MCP clients

- **Evidence:** source implementation merged via PR #70: DCR, protected resource
  and authorization-server metadata, consent, GitHub subject linking, PKCE,
  audience-bound access tokens, refresh rotation/replay revocation, scopes,
  migration `0036_mcp_oauth_clients.sql`, and a common MCP dispatcher. See
  [`MCP_CLIENTS.md`](../../sites/gpu-control-sites/MCP_CLIENTS.md). This is
  not yet a deployed or live-verified client connection.
- **Decision:** follow
  [ADR 0012](decisions/0012-mcp-oauth-multi-client.md). Add a standards-based
  OAuth authorization flow for external MCP clients, bound to an owner through
  the immutable GitHub subject already verified during account linking. Do not
  expose long-lived personal API keys or create a separate execution ledger.
- **Work:** apply migration 0036, deploy the metadata and callback routes, then
  connect an independent OAuth-capable MCP client to a non-production Site
  without submitting an experiment. Do not enable providers or change budgets
  as part of this handshake.
- **Done when:** two separately configured MCP clients for one linked owner
  see the same plans and runs; a second owner cannot observe or cancel them;
  wrong-audience, expired, revoked, replayed-refresh, and insufficient-scope
  requests fail at the HTTP boundary; and existing ChatGPT auth/schema remains
  compatible. No provider execution is enabled by OAuth itself.

## P2 — reduce module entropy without moving complexity to callers

### A7. Decompose the Sites Worker by domain and narrow tool dispatch — implemented at candidate `1e58f48`

- **Evidence:** `worker/index.js` is the HTTP/MCP composition root and
  `worker/mcp_tool_dispatch.js` routes normalized calls to domain operations.
  Tool schemas, validation, OAuth, owner identity, provider lifecycles, budgets,
  artifact access, and capability projection have dedicated owners. Current
  module-size measurements are dated in the progress log; CI checks the Worker
  import graph for cycles.
- **Work completed:** A87 moved prepare-specific provider and source resolution
  behind `experiment_prepare_dispatch.js`. The remaining 91-line dispatcher
  validates the authenticated owner and routes normalized, exact-plan calls to
  existing domain lifecycle interfaces. Its provider branches select from the
  persisted approved plan; they do not construct resource policy, budgets,
  transitions, or provider requests. Extracting those branches again would
  relocate routing without creating a deeper owner. The HTTP/MCP entrypoint,
  OAuth and domain operations remain separate.
- **Done when:** each domain owns its validation and transitions; routes call a
  small public interface; no circular imports; tools and response contracts stay
  backward compatible; cross-domain regression suite remains green.
- **Evidence:** the current Worker graph is acyclic and fully reachable across
  92 modules; all 267 Sites tests and exact-head CI checks passed at A89. The
  A90 branch audit and current graph measurements are recorded in
  [`refactoring-progress.md`](refactoring-progress.md). Further domain changes
  return to remaining A8/A9 and P1/P3 tasks rather than adding a routing facade.

### A8. Split test fixtures by contract and reuse domain builders

- **Evidence:** the former monolithic Sites `index.test.js` has been retired;
  A88 separated owner-selected source selection and training authorization,
  A91 split registered-plan preparation from submit/authorization coverage,
  and A92 split owner connections from read-only capability/status tests. The
  Sites integration cases now have domain-oriented files and a shared fixture
  owner. A93 removed a concrete test-shadowing defect in the Gateway database
  suite and added a CI guard against recurrence. A94 separated Gateway
  experiment capability, admission, lifecycle and provider-cleanup contracts;
  A95 separated PostgreSQL lifecycle contracts and added a dedicated DB job.
  A146 split RunPod candidate lease/authorization checks from the provider
  cleanup integration module and kept the new module in Gateway CI. Other
  Gateway store/worker test decomposition remains open; A229 split Gateway
  capability selection from artifact-storage readiness and A230 isolated
  owner-scoped read contracts without changing assertions. A438 separated
  Gateway artifact-read authorization/chunking/expiry from filesystem storage,
  readiness and pruning. Preserve runtime contracts and split only along a
  useful test owner.
- **A193:** added `test_health.py`, `test_client_ip.py`, `test_registry.py`, and
  `test_extensions.py` to the in-process Gateway contract invocation. Their
  heartbeat freshness, proxy trust, provider admission, and provider-agnostic
  lifecycle-extension assertions now run on every matching Gateway CI change.
- **A194:** added `test_candidate_receipts.py`,
  `test_candidate_result_read.py`, `test_provider_evidence.py`, and
  `test_free_provider_inventory.py` to the same job. Signature verification,
  tamper detection, evidence freshness, and fail-closed free-quota inventory
  selection are now explicit CI contracts.
- **A195:** `gpu_gateway.signed_authorization` now owns the identical
  flat-envelope canonicalization, PEM loading, signature decoding, and
  Ed25519 verification previously implemented in both authorization bridges.
  Domain authorization policies and error classes remain distinct. ADR 0082
  records the boundary.
- **A192:** moved liveness/readiness, local CPU admission, and artifact-storage
  readiness checks from `test_http_auth.py` into `test_readiness.py`. Both
  focused modules are now explicit inputs to provider/Gateway CI.
- **A190:** split `test_capacity_monitor.py` from `test_deploy_units.py` so
  probe filesystem behavior, machine-readable CLI events, and the event schema
  have an independently runnable test owner. The systemd timer remains in the
  deployment module because it verifies installation and service wiring.
- **Work:** partition tests by domain and lifecycle; extract only stable test
  builders. Preserve explicit failure cases and avoid generic fixture engines.
- **Done when:** a contributor can run one domain's tests and understand its
  setup; full CI still covers public schemas, migrations, replay and cleanup.

### A9. Consolidate Python/Gateway provider runtime duplication by consumer

- **Status:** canonical provider implementation and import boundary are
  complete in the PR #82 source candidate; exact-head CI passes and independent
  Security Review found no actionable issues.
- **Evidence:** Kaggle and Hugging Face provider implementation has one
  canonical owner under `sites/gpu-control-sites/modal/provider_runtime/`.
  Gateway registry, worker, and free-provider inventory import the private
  `gpu_gateway._provider_runtime` namespace, and Docker images package the
  shared implementation. The five unreferenced top-level Gateway aliases were
  removed after source, workflow, packaging, and documentation searches found
  no repository caller or published import contract (ADR 0313). An architecture
  test rejects their return. Root `src/gpu_control` remains a separate reusable
  control library; it has no reverse imports from Gateway or the Sites provider
  runtime, while Gateway consumes its capability, selection, pricing, and
  execution contracts.
- **A364:** Gateway's provider identifier grammar now has one owner in
  `gpu_gateway.provider_identity`; persisted-state checks, Pydantic contracts,
  workload configuration, and provider-scoped key IDs consume that rule. The
  reusable Python core's distinct grammar remains separate. See ADR 0203.
- **A250:** migrated provider behavior tests to the canonical Sites runtime
  namespace. The later caller inventory in ADR 0313 removed the obsolete
  compatibility paths and identity-only tests.
- **Work:** keep one provider implementation for Kaggle/HF semantics and use
  the canonical private runtime namespace. Reintroduce an old path only for a
  verified external caller or an explicit public import contract.
- **Done when:** one implementation owns each provider protocol, with
  compatibility facades only where a real external caller needs them. The
  service-level Gateway retirement decision remains open under A4.

## P3 — standards that prevent regression

### A10. Normalize error, lifecycle and plan schemas across runtimes

- **Work:** define stable versioned schemas for plan, provider observation,
  cleanup, artifacts, capabilities and typed errors. Generate validators/docs
  or run cross-language conformance fixtures; do not hand-duplicate semantic
  rules.
- **Done when:** Worker, adapter and any retained Gateway pass identical
  contract fixtures and fail closed on unknown versions/fields.
- **Current partial:** the Sites authenticated adapter boundary validates the
  delegated experiment versioned outer success envelope and preserves
  provider-specific state. RunPod relay and training routes retain distinct
  result contracts. Public run and cleanup state vocabularies are generated
  across Worker and Modal; provider observation states, cleanup claims, and
  nested result run IDs fail closed at their adapter boundaries. D1's stored
  cleanup values remain separately owned by SQL constraints. Cross-runtime
    stable provider-adapter HTTP error code/status pairs are now also generated
    across Worker and Modal; unknown remote codes and disallowed status pairs
    fail closed. The provider/workload catalog now generates bindings for both
    Worker and Modal, and Modal capabilities derive provider/workload entries
    from that authority. A161-A162 generate and conformance-test the private
    ZeroGPU artifact reference across Sites, Modal, Gateway config and the
  pinned Space boundary. A164 now owns the version-2 provider-adapter plan's
  top-level field set in one generated Worker/Modal contract and rejects
  unknown or missing fields on both sides. A165 runs shared exact-shape,
  missing-field, unknown-field and version conformance cases through both
  adapters. A166 extends the same cases to registered provider/workload,
  source, manifest, image, owner-digest shape, budget classification, fallback,
  runtime and parameter invariants; Worker reuses its prepare validator for
  fixed provider parameters. A167 adds shared provider observation acceptance
  cases across Modal translation and Worker persistence boundaries while
  preserving each layer's validation responsibility. A170 centralizes RunPod
  receipt variants without merging provider-specific cleanup evidence; live
  Modal account evidence remains adapter-owned. A174 binds provider-runtime
  observation validation to the generated state authority. Full observation schemas,
  cross-provider cleanup-receipt, and richer capability conformance remain
  open.

### A11. Inventory and normalize configuration

- **Work:** enumerate env vars by owner, secret/config type, provider, stage,
  default, validation, and current consumers. Centralize parse/validation by
  domain; reject contradictory or orphaned settings. Never print secret values.
- **Done when:** every runtime setting has one owner and test; no undocumented
  magic fallback or stale configuration can advertise an unavailable route;
  architecture checks reject raw callback-setting reads in route modules.
- **Current partial:** A251 gives the four Ed25519 public-key maps one bounded
  parser while preserving their purpose-specific key-ID grammars. A252
  centralizes Gateway signing-key PEM/algorithm parsing, and A253 centralizes
  HMAC secret decoding and bounds. A255 guards the set of modules allowed to
  read the process environment, including imported aliases. A257 removes
  dormant paid/credit runtime settings and rejects their stale environment
  variables while retaining the pure verifier utilities. A258 gives all eight
  Gateway boolean settings one strict parser and a coverage contract. Broader
  setting inventory and per-setting metadata remain open. Workflow-source
  values and scopes are inventoried under A313;
  this does not establish effective hosted grants. Modal's declared dynamic
  profile projections and Kaggle subprocess allowlist are source-owned and
  guarded (A330 / ADR 0060), while arbitrary computed-key dataflow remains
  outside the AST check. A259 removes retired Colab credentials from the active
  setting inventory and guards against their reintroduction in Worker modules.
  Gateway deployment templates now have an exact file/key-set regression
  contract (A351); this verifies checked-in examples and source owners only,
  not hosted settings, grants, or deployed revisions. A354 removes the
  duplicated artifact root/headroom assignments and makes `capacity.env` the
  only template owner loaded by all Gateway Settings units and the monitor.
  A355 centralizes read-only artifact mount identity/free-byte probes while
  preserving the Gateway write probe and monitor's read-only boundary. These
  batches add source contracts; installed host files and mount behavior remain
  external verification. A356 gives the shared artifact-capacity environment
  pair one parser consumed by both Gateway Settings and the capacity monitor;
  malformed-value alert compatibility is tested. A358 makes the general
  `Settings` parser accept an explicit environment snapshot, and A359 pins the
  process-environment read to its wrapper while covering direct, imported,
  aliased, function-local, and wildcard import forms. Reflection/dynamic import
  behavior remains outside that static guard.

### A12. Add architecture checks only after rules have an owner

- **Work:** enforce generated registry freshness, forbidden dependency
  directions, no control imports from workload payloads, migration append-only
  policy, schema parity, source/deployment status labels, and unique
  top-level Gateway test names in CI where each rule has a concrete regression.
- **Done when:** checks reject an actual known regression and give a local,
  actionable message; avoid broad lint rules with no established invariant.
- **Current coverage:** append-only migration history, generated contract and
  registry freshness, Worker dependency/configuration ownership, Python core and
  Gateway package boundaries, duplicate Gateway test names, and the workload
  import boundary have focused checks in CI. This list records only source-level
  invariants; it does not establish release or deployment readiness.

## Decision queue

1. Can the legacy Gateway package and Compose/systemd deployment contract be
   retired without breaking an external operator? Repository CI and current
   Sites flow do not use that service, but external consumers are not observable
   from this checkout.
2. What strict execution profile, cancellation guarantee and cost evidence are
   required before RunPod can execute arbitrary owner-selected repository
   code? The implemented owner-selected route currently covers Modal; fixed
   Kaggle/HF/RunPod workloads do not imply this capability.

**Resolved:** Colab is retired from product execution; preserve only owner-bound
historical reads and already-applied migrations. See A6 and PR #81. Modal CPU,
fixed GPU, and training reservations share the Sites
compute budget in ADR 0005; the implementation merged via PR #70. Deployment
availability is recorded in [Project status](../STATUS.md). While the
remaining decisions are open, continue
documentation truth repair, module inventory, source-only tests and
non-production refactoring. Do not enable provider admission or remove a
potentially live contract.

## Batch record template

For each implementation round record: goal and observed baseline; files and
public contracts touched; old callers migrated; deleted/retained compatibility
and why; local validation and exact-head CI; review result; source SHA; merge,
deployment and live acceptance as separate fields; remaining backlog IDs.

Detailed completed-batch evidence belongs in
[`refactoring-progress.md`](refactoring-progress.md), not in this task pool.
### A450 — Bind RunPod reservation release to the owning plan provider

- **Status:** completed in PR #84 candidate.
- **Finding:** reservation rows are provider-labelled, but malformed or legacy state could pair a RunPod reservation with a non-RunPod plan. Release must validate both the reservation provider and the owner-bound plan provider.
- **Change:** the atomic pre-submit cancellation release statement now joins the run's plan and requires `plans.provider='runpod_gpu'`; a regression case preserves a mismatched reservation.
- **Evidence:** `npm test` in `sites/gpu-control-sites` passed (19 script/architecture tests and 322 Worker tests).
- **Scope:** no provider calls, experiment submissions, or billing state changes.

### A469 — Reconcile parallel architecture work with current provider contracts

- **Status:** integrated in PR #82; current exact-head CI passes and independent Security Review found no actionable issues. Merge and deployment remain separate release actions.
- **Change:** kept current provider behavior, repaired cleanup and RunPod lease integration defects, consolidated canonical encoders and prepared-run persistence, synchronized architecture inventories, and removed five unreferenced Gateway provider import aliases per ADR 0313.
- **Evidence:** Sites 339 passed; Gateway suite passed with configured skips; root suite passed; `git diff --check` passed.
- **Boundary:** no experiment, provider allocation, credential, production setting, or deployment changed. See [ADR 0322](decisions/0322-integrate-refactor-stack-with-current-provider-contracts.md).

### A470 — Complete canonical provider-artifact validation integration

- **Status:** implemented in PR #82; exact-head CI and independent Security Review pass.
- **Finding:** exact-head CI exposed stale packaging assertions after resource identity and RunPod endpoint ownership moved, and the Modal adapter plan plus ZeroGPU backend had not adopted the shared artifact-parameter validator recorded in ADR 0298.
- **Change:** routed both boundaries through the single provider-runtime validator, shared the SHA-256 lexical predicate, aligned packaging guards and configuration inventory with canonical identity owners, and refreshed the guarded module graph count.
- **Evidence:** exact Gateway provider-runtime CI command, full Gateway and root suites, focused adapter/runtime suite, and Sites `npm test` pass locally.
- **Boundary:** no provider call, experiment, credential, deployment, production setting, or budget change. See A470 in [refactoring progress](refactoring-progress.md).

### A471 — Reconcile historical provider-alias decisions

- **Status:** complete in the PR #82 candidate.
- **Change:** corrected the older A172/A250 backlog and progress descriptions and superseded ADR 0312 with ADR 0313, so current architecture records consistently show the unreferenced aliases as removed while preserving historical context.
- **Evidence:** architecture decision-link tests pass (2/2); `git diff --check` passes.
- **Boundary:** documentation only; no runtime or provider state changed.
