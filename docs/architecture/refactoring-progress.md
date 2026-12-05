# 2026-12-06 — A677: remove stale imports from split local-OAuth tests

The local Gateway OAuth test files retained imports from before their
registration and refresh cases were split into focused modules. Removed only
names with no references from `test_local_oauth.py`,
`test_local_oauth_registration.py`, and `test_local_oauth_refresh.py`; an AST
read-use scan now finds no unused imports in those three files. No tests,
fixtures, application code, or runtime behavior changed.

Validation: the three local-OAuth modules pass together (10 tests). The existing
Starlette `BlockingPortal` deprecation warning remains. No provider or hosted
resource was used.

# 2026-12-06 — A676: align Kaggle result-capture test ownership

`test_kaggle_backend.py` covered provider preparation, quota-checked submission,
ambiguous-submit reconciliation, lifecycle observation, and output/artifact
capture. Moved the capture contracts to `test_kaggle_result_capture.py` to
mirror `KaggleResultCapture`. Shared only the scripted runner, command result,
registered-run, settings, and immutable handle builders used by both tests.
Both focused modules remain assigned exactly once to provider-runtime CI;
AST contracts keep capture tests in the result-capture module and shared
builders in one fixture owner. Runtime source and provider behavior are
unchanged. ADR 0443 records the boundary.

Validation: the Gateway provider-runtime CI manifest passes (179 passed, 1
skipped). The focused Kaggle modules plus the CI ownership contract pass (34);
the Gateway API-contract CI manifest passes (637 passed, 1 skipped); the
updated focused Kaggle and ownership tests pass (35); architecture decision-link
and backlog contracts pass (5). `git diff --check` is clean. The only test
warning is the repository's existing Starlette `BlockingPortal` deprecation
notice. Independent read-only Security Review found no security or
behavior-regression findings on the split or the added fixture-ownership
guard. No provider or hosted resource was used.

# 2026-12-06 — A668: derive the packaged provider runtime boundary

The Modal and Gateway compatibility packaging paths copy the full
`provider_runtime/` directory, while a packaging test separately listed only
some module names. Removed the partial list and now apply the forbidden legacy
service/database import guard to every Python module discovered in that copied
directory. New runtime modules are covered automatically.

Validation: provider adapter packaging and architecture tests pass (14).
No runtime source, package file set, or external behavior changed.

# 2026-12-06 — A669: make the Sites test sequence readable

Kept `npm test` as the package and CI entry point, and moved its ordered
validation commands into `scripts/test.sh`, one command per line. Preserved
the previous command order and fail-fast behavior so the package manifest no
longer hides the full test procedure in a single line. ADR 0438 records the
boundary.

Validation: full Sites tests pass (22 script tests and 383 Worker tests;
Worker graph acyclic across 126 runtime modules). `git diff --check` passes.
No provider or hosted resources were accessed.

# 2026-12-06 — A670: separate Kaggle output capture from lifecycle

`KaggleBackend` mixed submission/reconciliation/lifecycle with output download,
file bounds, checkpoint checksum and result validation, fixed result projection,
and optional Hugging Face publication. Moved output ownership into
`KaggleResultCapture`; the existing `KaggleBackend.capture(handle)` remains the
stable entry point and delegates to the dedicated module. Added an architecture
contract for the boundary and an integration test for the deterministic,
run-scoped private artifact bundle. No provider command semantics changed.

Validation: Kaggle Gateway integration and provider architecture tests pass
(32); full Sites tests pass (22 script and 383 Worker tests). The Modal runtime
graph is now 60 modules / 132 edges and remains acyclic. No live provider or
hosted resource was accessed. Full root Python suite: 913 passed, 1 skipped,
5 subtests passed. Source commit: `694a556e8b4183988dc289768a6ac747873ab8ed`.

# 2026-12-06 — A675: keep architecture reproduction guidance current

The repository map's structural reproduction block still invoked the removed
`tests/test_package_boundaries.py`, and its graph description named that file
as the AST builder owner. Replaced the command targets and current guard
references with the import-graph, Gateway architecture, and runtime graph-count
suites, and identified the shared builder in `tests/_architecture_support.py`.
The documentation contract parses the listed pytest targets and requires each
file to exist; it also verifies the graph-builder reference resolves, so stale
instructions fail locally instead of being discovered during setup.

Validation: the command-contract test and all three documented architecture
suites pass together (22 tests). Independent read-only review found no
actionable issues on the original batch. No runtime source, release setting,
or provider was changed.
Source commit: `f5cb417c727d0c6c1bae006127088e5b3b8e1688`.

# 2026-12-06 — A674: isolate Kaggle Kernel staging

The Kaggle lifecycle backend also interpreted registered provider manifests,
resolved run-scoped staging paths, optionally staged a trusted cached checkout,
verified source provenance and the exact image digest, and produced the
private GPU-only/no-internet Kernel metadata. Moved this boundary into
`KaggleKernelStaging`. `KaggleBackend.prepare()` remains the stable lifecycle
entry point, and candidate selection/observation read the same manifest owner.
Existing integration tests continue to exercise preparation through the
backend; the architecture contract prevents the old manifest/stage methods
from returning.

Validation: all Sites-owned provider-runtime CI tests pass (345 collected, one
skipped); architecture-map graph tests pass. The Modal provider runtime is 63
modules / 137 static import edges and acyclic. Independent read-only review of
the A674 source diff found no actionable issues. Source commit:
`cdaf88e04cd0384f6630862874121470b4dff9ee`. Exact-head GitHub CI at PR #74
head `7e982b0d25fbfc415ce787e24339074db6497fe6` passed all required checks.
No live provider was used.

# 2026-12-06 — A673: isolate Kaggle source reconciliation

An ambiguous Kaggle Kernel push must be reconciled without another submission.
Moved provider-version pull, temporary-tree validation, staged `train.py`
comparison, and security-sensitive Kernel metadata projection out of
`KaggleBackend` into `kaggle_source_reconciliation.py`. The backend still owns
prepare/submit/reconcile lifecycle ordering and delegates through its existing
validated command method. `TemporaryDirectory` guarantees scoped cleanup on
success and failure. Tests cover exact-version binding, source/metadata drift,
symlinks, failed downloads, and cleanup; an architecture assertion prevents
the old methods from returning.

Validation: all Sites-owned provider-runtime CI tests pass (340 collected, one
skipped); architecture-map graph tests pass. The Modal provider runtime is 62
modules / 135 static import edges and acyclic. Independent read-only review of
the A673 source diff found no actionable security findings. Source commit:
`804632c58b5e9aa48b1813db5a86f6f972ef2e6b`. No live provider was used.

# 2026-12-06 — A672: isolate ZeroGPU completion receipt delivery

The Hugging Face Space lifecycle backend also owned the Sites completion
callback protocol: owner/run/capability validation, fixed endpoint selection,
canonical receipt encoding, transient retry, and redirect rejection. Moved
that protocol to `zero_gpu_completion_receipt.py`; the lifecycle backend keeps
its existing entry points and delegates from the same lifecycle stages. The
fixed endpoint and redirect rejection prevent forwarding the short-lived
capability to a caller-controlled destination.

Validation: all Sites-owned provider-runtime CI tests pass (286 tests, one
skipped); focused Hugging Face lifecycle, receipt, packaging, and
architecture tests pass. Full runtime graph count is 61 modules / 134 edges
and remains acyclic. Source commit: `0a1a1ccae48d33235ec8fa88af0bb4fa3524d54e`.
Independent read-only Security Review of `ff08655b..0a1a1cca` found no
actionable issues. Exact-head GitHub CI at PR #74 head
`7c269e2c22c4756b953c5b3991c312d4957ba6d2` passed all required checks. No live
provider or hosted resource was accessed.

# 2026-12-06 — A671: refresh vulnerable filelock lock

The exact `filelock` version in `uv.lock` was below the upstream fixed
release, and PR CI's dependency audit failed on newly published advisories.
Updated only `filelock` from 4.2.10 to 4.3.3. The exported, hash-locked root
and Modal requirement audit reports no known vulnerabilities. No production
provider dependency or runtime code changed.

# 2026-12-06 — A667: bind RunPod plans to one configuration snapshot

`prepareRunpodExperiment` previously normalized RunPod environment settings
for validation, plan creation, and operator-pinned offer construction. The
prepare use case now reads configuration once and passes the resulting
projection to a shared validation predicate and offer builder. The exported
environment-based validator remains for MCP input validation. Added a
regression test proving one image-setting read and a plan pinned to that value.

Validation: focused RunPod plan/provider tests pass (20); the complete Sites
suite passes (22 script tests and 383 Worker tests; 126 modules / 503 edges).
No provider or hosted resources were accessed.

# 2026-12-06 — A666: generate the cross-runtime artifact chunk limit

The 24 KiB MCP artifact range limit was shared by convention: Worker owned a
constant while four Modal Python readers repeated the value. Added
`contracts/artifact-transfer-limit.json` and a generator for Worker and Modal
constants; migrated the MCP schema, input validators, artifact route, Modal
checkpoint, custom-training, MAP, and Hugging Face readers. Added a Worker
architecture guard, a Python consumer-contract test, and the generated module
to the explicit adapter package inventory. Unrelated 24 KiB-like limits remain
owned by their own contracts.

Validation: 53 focused cross-runtime, package, and reader tests pass. The full
Sites suite passes (22 script tests and 382 Worker tests); the architecture
map now records 126 Worker modules / 503 edges and 59 Modal runtime modules /
129 edges for source commit `236745c46f73b991688212d1fc22d47bc756eb44`.

# 2026-12-06 — A665: share owner-training artifact range reads

Checkpoint and declared-artifact retrieval duplicated regular-file and exact
size checks, seek/read bounds, and chunk sizing. Added one private reader to
`CustomTrainingBackend` and routed both methods through it. Artifact path
validation and full SHA-256 verification remain artifact-specific; the
checkpoint and artifact response shapes remain unchanged. Added checkpoint
range/size regression coverage.

Validation: owner-training backend and output-contract suites pass (12 tests);
the full Sites test command passes (22 script tests, 382 Worker tests, and the
acyclic graph check across 125 runtime modules). No provider or hosted resource
was used.

# 2026-12-06 — A664: isolate Worker domain dependency guards

Moved provider journal mutation ownership and Worker domain dependency
direction checks from the composite architecture script into
`worker-domain-dependency-architecture-check.mjs`. The existing composite
command still discovers the runtime graph and invokes the focused checker;
the rules and accepted dependencies are unchanged. This reduces the composite
checker by 32 lines and gives the related constraints one discoverable owner.

Validation: the complete Sites test command passes (22 script tests, 382
Worker tests, and the acyclic graph check across 125 runtime modules). The
architecture-map, backlog-contract, and project-status Python checks pass (10).
No runtime code, provider resource, secret, or hosted setting changed.

# 2026-12-06 — A663: align lowercase-hex zero-length behavior

Modal's packaged lowercase-hex helper accepted length zero while Worker and
Python core reject zero-length encodings. No production caller uses that case.
Modal now requires at least one byte, with explicit empty-string and zero
length rejection tests. Focused Modal/core hex tests pass (20), all Sites tests
pass (22 script and 382 Worker), and the repository map/backlog/status plus core
hex contract tests pass (23). Full Modal suite collection is unavailable in
this checkout because the optional `modal` SDK package is not installed; the
focused contract modules do not require it.

Source commit: `16869d6de807a166b64213b3e31d8d8dfd10f850`.

# 2026-12-06 — A662: remove the unused MCP scope alias

Removed the unreferenced `parseMcpScopes` export, a forwarding wrapper around
the private `parseScopes` owner. Repository-wide search found no caller. The
focused MCP OAuth tests pass (9); the complete Sites suite passes (22 script
tests and 382 Worker tests). No OAuth behavior or public MCP schema changed.

Source commit: `692e7fa6db32746a05bd248dfa4bf050ab3e5b7f`.

# 2026-12-06 — A661: split GitHub multi-installation access tests

Moved four integration cases covering unavailable/renamed/removed
installations and multiple account/organization connections into
`github_app_multiple_installations.integration.test.js`. Exact repository
authorization and listing stay in `github_app_repository_access.integration.test.js`.
All 11 cases pass across both focused suites; the complete Sites suite passes
(22 script tests and 382 Worker tests). No production code changed.

Source commit: `a460389d057b411c4c2c4657ce3c7994ac68d1f0`.

# 2026-12-06 — A660: isolate Worker HTTP codec ownership checks

Moved assertions for bounded external response bodies and shared JSON decoding
into `worker-http-codec-architecture-check.mjs`. The composite architecture
entrypoint still executes the checks. The full Sites test command passes (22
script tests and 382 Worker tests); the Worker graph remains acyclic across 125
runtime modules.

Source commit: `e600577651ea830cf6a9c0a575e7b0ae062d43c2`.

# 2026-12-06 — A659: isolate Worker artifact ownership checks

Moved the R2 binding and operation ownership assertions and artifact chunk
limit ownership checks into `worker-artifact-architecture-check.mjs`. The main
architecture entrypoint still invokes them. The Sites test command passes (22
script tests and 382 Worker tests); the Worker graph remains acyclic across 125
runtime modules. No runtime code, provider calls, or hosted configuration
changed.

Source commit: `cf9fafcd8884e5b6d0d9ccb1d2835a214123b9c8`.

# 2026-12-06 — A658: isolate Worker cryptographic ownership checks

Moved the Base64/base64url, GitHub user-token syntax and encrypted-token
validation, PKCE, secure-random, and byte-to-hex ownership assertions into
`worker-crypto-architecture-check.mjs`. The composite architecture entrypoint
still invokes the same checks; no runtime modules or behavior changed.

Source commit: `f39f90e86cc461a632e0b66c22485518acffea26`. The complete Sites
test command passes (22 script tests and 382 Worker tests); the Worker graph
remains acyclic across 125 runtime modules. Architecture-map, backlog-contract,
and project-status contract tests pass (10). No provider calls or hosted
configuration changed.

# 2026-12-06 — A657: isolate Worker test-infrastructure checks

Moved the shared SQLite/D1-fixture and canonical-JSON fixture ownership rules
from `check-worker-architecture.mjs` into
`worker-test-infrastructure-check.mjs`. The existing architecture-check
entrypoint still runs both rules. The composite checker is now 463 lines; no
runtime source, test setup, or persisted schema changed.

Source commit: `eec64a780bfafa234482bd013a0cab365a997576`. The complete Sites
test command passes (22 script tests and 382 Worker tests); the Worker graph
remains acyclic at 125 modules / 502 static edges. No provider calls or hosted
configuration changed.

# 2026-12-06 — A656: isolate Worker GitHub architecture checks

Moved the GitHub App, OAuth persistence, exact-repository source access, and
repository-identity ownership assertions into
`worker-github-architecture-check.mjs`. The main Worker architecture entrypoint
still invokes the domain check using its current module inventory. This trims
the composite script from 575 to 480 lines without changing the assertion set
or runtime modules.

Source commit: `50a2b613ac02919902a47a97b526ce79dcbbbac8`. The complete Sites
test command passes (22 script tests and 382 Worker tests); the Worker graph
remains acyclic at 125 modules / 502 static edges. No provider calls or hosted
configuration changed.

# 2026-12-06 — A655: isolate Worker configuration architecture checks

Moved scalar-setting contract loading, static-read discovery, documentation
reconciliation, and computed-key checks out of the composite Worker
architecture script into `worker-environment-ownership-check.mjs`. The main
guard still invokes the check, and a focused test now owns the scanner syntax
cases. No runtime modules or configuration behavior changed.

Source commit: `1553a9a5db26c2f4613fe63e584946a06a8f6627`. The complete Sites
test command passes (22 script tests and 382 Worker tests); the Worker graph
remains acyclic at 125 modules / 502 static edges. No provider calls or hosted
configuration changed.

# 2026-12-06 — A654: centralize request media-type matching

`index.js` and MCP OAuth routes duplicated the same Content-Type parsing rule.
Moved it to `http_request_body.js`, added case/parameter coverage, and extended
the Worker architecture guard to reject local copies in those consumers. The
route status/error behavior and accepted media-type semantics are unchanged.

Source commit: `12aeab5d1c7d8e048153734ca6192710d3f593c9`. Focused HTTP/OAuth
tests pass (9); all Sites script and Worker tests pass (21 + 382). The Worker
graph remains acyclic at 125 modules / 502 static edges. No provider calls or
hosted configuration changed.

# 2026-12-06 — A653: centralize the Sites HTML response shell

Moved the shared HTML document shell, escaping helper, and fixed security
headers from the Worker composition root into `worker/html_response.js`.
OAuth and training-authorization route modules now import the common leaf
directly instead of receiving rendering helpers as factory arguments. Added a
guard for the exact runtime consumers and recorded the boundary in ADR 0422.
HTTP markup, status, headers, route behavior, and persisted state are unchanged.

Source commit: `267da4cf4ef3589107b0af5ad9a16b07ae63fc55`. The Sites Worker
graph is 125 modules / 502 static edges. The complete Sites package test command
passes (21 script tests and 381 Worker tests); the focused response/OAuth and
authorization tests pass (7 tests). The architecture guard reports an acyclic
125-module runtime graph. No provider calls or hosted settings changed.

# 2026-12-06 — A652: establish current architecture document authority

The original user-provided specification and October CPU-vertical roadmap,
handoff, and worktree snapshots still read like actionable plans and include
provider/hosting assumptions superseded by later decisions. Added clear
historical-context notices without rewriting or deleting their evidence. The
architecture index now establishes policy, release status, backlog, and source
map as the respective authorities, and lists ADRs 0418–0421. A documentation
contract prevents the identified inputs from losing their current-authority
links.

The PR #74 checkpoint in `docs/STATUS.md` was refreshed from a live GitHub read
at 02:24 JST before this documentation batch. This batch is source-only; it
does not change provider or deployment behavior.

# 2026-12-06 — A651: give Gateway service and Worker tests separate owners

`gateway/tests/test_service.py` mixed direct `ExperimentService` behavior with
Worker execution, timeout recovery, lease fencing, cancellation, and cleanup.
Moved the Worker lifecycle cases to `test_service_worker_lifecycle.py` and
placed only the shared prepare/queue/slot helpers in
`service_test_support.py`. Both test owners are listed in Gateway API-contract
CI. The test fixture and runtime contracts did not change; ADR 0421 records the
module boundary.

Validation: the two focused suites and the Gateway test-module ownership guard
pass (27 tests total). The full Gateway API-contract CI manifest passes with its
existing single skip, and `git diff --check` passes.

# 2026-12-06 — A650: refresh the consolidated PR release snapshot

The compact project status still pointed at an older PR #74 head after the
latest architecture batch had been pushed. Re-read the live PR metadata,
submitted reviews, and exact-head checks, then refreshed the current candidate
and review snapshot in `docs/STATUS.md`. GitHub remains authoritative for
mutable review/check state; this entry records only the observed checkpoint.

Validation: PR #74 head `f583ecee` is open and unmerged; GitHub had not yet
reported checks for this new head at 02:10 JST. Its preceding `f799b9b1` head
had all required checks pass, with `publish-image` skipped by the PR condition.
No review has been submitted (`REVIEW_REQUIRED`). Project status and
architecture backlog contract tests plus `git diff --check` passed for the
status update.

# 2026-12-06 — A649: give the local Gateway stack one shared environment map

`gateway/docker-compose.yml` repeated the same five Gateway runtime settings
across API, migration, worker, and supervisor services. Moved those identical
values into one Compose extension anchor. Kept `GATEWAY_ARTIFACT_DIR` specific
to the API/worker/supervisor processes that mount the artifact volume; the
migration process still receives no artifact path. Added a Compose contract
test to verify the expanded settings remain identical and the artifact boundary
stays intact. Runtime values and service dependencies do not change.

Validation: Compose and deployment-environment ownership suites pass
(12 tests), `docker compose -f gateway/docker-compose.yml config --quiet`
accepts the file, and `git diff --check` passes.

# 2026-12-06 — A648: scope cross-runtime schema convergence to shared meaning

A10 required identical whole-contract fixtures across Worker, Modal and the
retained Gateway, while ADRs 0074, 0415, 0416 and 0419 explicitly preserve
boundary-specific observation, artifact, cleanup-evidence and capability
semantics. Rewrote A10 to require one authority and shared fixtures only for
invariants with the same meaning; distinct payload contracts keep their
respective owners, versions and unknown-field rules. This prevents the task
pool from treating intentional domain differences as unfinished duplication.

Validation: architecture-backlog and Project Status contracts pass (7 tests);
`git diff --check` passes. Existing source and cross-runtime tests remain the
evidence for the specific shared contracts listed under A10.

# 2026-12-06 — A647: isolate Gateway public run integrity projection

`ExperimentService` combined owner-scoped run orchestration with response
redaction and verification of persisted candidate GPU success evidence. Added
`run_public_view.py` as the single owner of the public field allowlist, candidate
plan/result binding, GPU-success validation, receipt verification, and the
bounded integrity-failure projection. The service retains a narrow call point
and continues to own queries, authorization, and operation flow. An architecture
test prevents candidate-integrity checks from drifting back into the service.
ADR 0420 records the boundary.

Validation: Gateway result-read, service, owner-read, and architecture-boundary
tests pass (30 tests); the full Gateway API-contract suite also passes with one
skip. The repository-map graph test detected the expected Gateway graph change
from 80/242 to 81/245; the architecture-map checkpoint is being refreshed as
a follow-up documentation commit. No provider calls or hosted settings changed.

# 2026-12-06 — A646: reject duplicate repository-map rows

The architecture map contained two identical rows for the Modal adapter
capabilities contract. Removed the duplicate and extended the existing map
contract test to reject exact duplicate data rows within a table. The check
keeps graph-count verification and now catches this copy/paste drift before it
reaches the published architecture map.

Validation: architecture-map graph/duplicate-row tests and backlog contract pass
(4 tests); `git diff --check` passes.

# 2026-12-06 — A645: remove duplicate candidate cleanup assertion

The candidate-result read test repeated the exact same persisted cleanup-state
tampering and fail-closed assertion twice in one test. Removed the duplicate
block; the remaining mutation still verifies that untrusted persisted cleanup
evidence prevents successful result disclosure. No coverage case or runtime
behavior changed.

Validation: `test_candidate_result_read.py` and the architecture-backlog
contract pass (4 tests); `git diff --check` passes.

# 2026-12-06 — A644: give Gateway Worker result tests focused owners

The Gateway API-contract suite had six Worker recovery tests in one module.
Three exercised rejection of invalid or absent terminal provider results before
slot release; three exercised durable result persistence, artifact-storage
failure, and cleanup retry. Split the tests by those contracts and replaced
the old CI manifest entry with both new module paths. No assertion, fixture,
production behavior, or CI job changed.

Validation: the two new suites and Gateway test-module/CI-manifest contracts pass
(15 tests). The exact Gateway API-contract CI invocation passes with one skip;
no run cases were removed or weakened.

# 2026-12-06 — A643: separate RunPod submission and recovery test owners

The 18 Sites RunPod integration tests were grouped in one file despite covering
both pre-submit cancellation races and existing-run lifecycle reconciliation.
Split the five submit-time cancellation cases from 13 state, cleanup, lease and
ambiguous-submit recovery cases. A small test-only module owns the migrated D1
environment and RunPod fake; each suite imports production modules directly so
the fixture does not become a forwarding layer. The existing `worker/*.test.js`
command discovers both suites. No runtime implementation or provider settings
changed.

Validation: both focused suites pass all 18 tests; full Sites `npm test` passes
all 21 script tests and 379 Worker tests, and confirms the runtime graph is
acyclic across 124 modules. `git diff --check` passes. No provider calls,
credentials, live resources, or hosted settings were accessed.

# 2026-12-06 — A642: validate adapter capability arrays against registries

Source commit: `d39d2677`.

The Sites owner-readiness boundary now validates the complete Modal adapter
capabilities projection. Its machine-state and provider-entry field sets come
from a generated contract; supported provider and workload IDs, ordering, and
paid-fallback values are checked against the existing shared catalog and
workload registry. Modal emits the same exact shape and checks the generated
field contract. Unknown fields or stale catalog projections now make adapter
capabilities unavailable without returning partial provider data. Gateway's
local worker/readiness model remains separate (ADR 0419).

Validation: Sites `npm test` passes (21 script tests and 379 Worker tests), the
focused Modal provider-core and custom-training-plan suites pass (20 tests),
and the Python architecture-map, backlog, and ADR-link checks pass (5 tests).
`npm run build` copies all 124 reachable Worker modules; graph checks report
124/498 for Sites and 58/125 for Modal. No provider calls, credentials, live
resources, or hosted settings were accessed.

# 2026-12-06 — A641: make owner-training readiness a strict cross-runtime contract

Source commit: `da3f9208`.

Sites previously treated any object returned at the adapter-owned
`machine_state.owner_selected_training` path as an available readiness result.
It then consumed a subset of booleans and a profile fingerprint. A malformed
adapter response could therefore contain unknown policy fields or contradictory
`ready`/`blocker` claims and still be projected as usable.

Added `contracts/owner-training-readiness.json` as the field and blocker
authority, with generated Worker and Modal bindings. The Modal readiness
producer checks its output shape and the adapter's default blocked projection
now uses that same producer. Sites validates exact fields, hash syntax, and
logical consistency before combining adapter profile state with its own owner,
GitHub, budget, and workspace admission decisions. Unknown or inconsistent
readiness data fails closed and is not returned. This contract intentionally
covers only adapter-owned profile readiness; provider inventories and Sites
policy remain separate read models (ADR 0418).

Validation: Sites `npm test` passes (21 script tests and 377 Worker tests), the
focused Modal provider-core and custom-training-plan suites pass (20 tests),
and the Python architecture-map, backlog, and ADR-link checks pass (5 tests).
Worker and Modal graph counts were refreshed to 122/493 and 57/123. No provider
calls, credentials, live resources, or hosted settings were accessed.

# 2026-12-06 — A640: share the canonical MCP output schema with Gateway

Source commit: `1c5652da`.

The canonical MCP result-envelope JSON now generates a Gateway Python module
in addition to the existing Worker and Modal bindings. `gateway.protocol`
imports the generated schema instead of maintaining the same output-shape
literal; the Gateway tool-surface contract asserts it advertises that value.
The public v2 schema and extension allowances are unchanged. ADR 0417 records
that Gateway remains a local-compatibility service and that unknown fields are
still permitted by this version; this batch does not claim strict validation.

Validation: Sites `npm test` passes (21 script tests and 372 Worker tests),
Gateway tool-surface and observation contract tests pass (25), and architecture
map, ADR-link, and backlog checks pass (5). The Gateway graph guard caught the
new generated module and edge; the map now records 80/242. `git diff --check`
passes. Independent review found no issues. No provider calls, credentials,
live resources, or settings were accessed.

# 2026-12-06 — A639: pin the Gateway shared-observation fixture version

The Gateway conformance test now asserts `schema_version == 1` for the shared
provider-observation cases. Worker and Modal already enforce this version; all
three consumers now require an explicit update when the fixture version
changes. This is a test-contract change only and does not alter provider
runtime or public response behavior.

Validation: the focused Gateway observation contract suite passes (19 tests),
the architecture backlog and ADR-link tests pass (4), and `git diff --check`
passes. No provider calls, credentials, live resources, or settings were
accessed. Independent review found no issues and confirmed that this guards the
shared test fixture version only; it does not claim runtime schema validation.

# 2026-12-06 — A638: keep provider cleanup evidence under its recovery owner

Source commit: `9dd2add2`.

Cleanup evidence has different meanings even though the D1 column is named
`cleanup_receipt_json`. RunPod receipts can authorize account-lease recovery;
Modal CPU's bounded-lifetime absence evidence and adapter observations follow
different verification paths; owner-training records a confirmation timestamp.
ADR 0416 records why these forms remain provider-owned and why the common
`cleanup_state` is only a lifecycle projection. The Sites architecture guard
now limits RunPod receipt imports to its lifecycle, submission, terminal-lease,
and pre-submit cancellation owners. No persisted values or runtime behavior
were changed.

Validation: Sites `npm test` passes (21 script tests and 372 Worker tests),
including the new exact RunPod receipt-consumer boundary; the Worker graph is
acyclic across 120 runtime modules. The focused Python architecture/backlog,
decision-link and map suite passes (9), and the Modal adapter architecture
graph tests pass (4). `git diff --check` passes. No provider calls,
credentials, live resources, or settings were accessed.

Independent review found that the inventory omitted the read-only legacy
Runner receipt used by `execution_origin.js` to label historical runs. The ADR
and state-owner map now distinguish that compatibility read from cleanup
validation and recovery; the RunPod boundary test remains unchanged. The
reviewer rechecked the update and reported no remaining findings.

# 2026-12-06 — A637: refresh architecture and release evidence checkpoints

Runtime graph counts and the named Sites/Python hotspot line counts were
rechecked against source commit `68dd064d`; the measured counts are unchanged.
The source-only Python exact-body scan found only three matches: generated
namespace-name copies, the two versioned RunPod clients' small identical pod
termination request, and SHA-256 helpers at the provider-runtime and separately
deployed ZeroGPU Space boundary. No additional abstraction was introduced for
these low-cost or deployment-boundary copies.

Refreshed the map date/source references and the compact Project Status PR
record. GitHub reported PR #74 at exact head `e1809043`, open and unmerged,
required checks passing, `publish-image` skipped by its workflow condition,
and `REVIEW_REQUIRED` with no submitted review. No hosted deployment state was
changed or inferred from source tests.

Validation: Modal architecture graph tests pass (4); Python import-boundary and
architecture-map graph tests pass (9); `git diff --check` passes. No provider
calls, credentials, live resources, or settings were accessed.

# 2026-12-06 — A636: bind Gateway observations to the shared provider contract

Source commit: `68dd064d`.

Gateway now validates provider cleanup claims at its Observation boundary and
requires `normalize_observation` to bind any nested result run ID to the active
job. Worker recovery supplies the persisted ID. Gateway tests now consume the
same provider-observation fixture as Sites Worker and the Modal adapter; the
Gateway-specific artifact/receipt fields and `complete` cleanup state remain
separate. A malformed terminal result is discarded, then cleanup is attempted
only for its canonical terminal state and persisted handle. A regression test
proves the worker slot stays reserved through a cleanup failure and is released
only after cleanup confirmation. ADR 0415 records the boundary.

Validation: the full Gateway API-contract suite passes (one existing skip),
the worker recovery suite passes, the architecture graph tests pass, and
`git diff --check` is clean. No provider calls, credentials, live resources,
or settings were accessed.
Architecture graph-count and ADR-link guards pass; the measured graph sizes
remain 59/242 Python core, 79/241 Gateway, 120/490 Sites Worker, and 56/121
Modal provider runtime. The map source checkpoint points to this runtime-source
commit.

At PR head `1908ab3d`, all required GitHub checks passed; `publish-image` was
skipped by its workflow condition. A read-only independent Security Review of
the recovery hardening found no issues. The follow-up documentation checkpoint
records these results without changing runtime code.

# 2026-12-06 — A635: require exact integer provider result fields

Source commit: `605353a9f6c7d24c6599cc5f7e22806ac09f18d5`.

Kaggle result parsing now rejects non-integer exit status and step count;
Hugging Face ZeroGPU result parsing rejects non-integer exit code. Reproduced
the Python bool/float equality issue with provider-shaped fixtures before the
fix, then verified all rejection cases and the valid integer-zero path. ADR
0414 records the untrusted result boundary.

Validation: the focused provider-runtime and Gateway backend tests pass. No
provider calls, credentials, live resources, or settings were accessed.
Architecture graph-count and ADR-link guards pass; the measured graph sizes
remain 59/242 Python core, 79/241 Gateway, 120/490 Sites Worker, and 56/121
Modal provider runtime. The map source checkpoint points to this runtime-source
commit.

# 2026-12-06 — A634: share staged Orbitune payload digest folding

Source commit: `986a4a5033012374892b0e957a70a0c28d9264de`.

Moved the duplicated path/size/content SHA-256 framing loop into one private
helper. Kaggle bundle and ZeroGPU Space validation, selected file sets, and
ordering remain separate. Added fixed digest vectors for both payload types.
ADR 0413 records the boundary.

Validation: the exact provider-runtime CI test selection passes with one
existing skip; provider runtime compilation and `git diff --check` pass. No
provider calls, credentials, live resources, or settings were accessed.
Architecture graph-count and ADR-link guards pass; the measured graph sizes
remain 59/242 Python core, 79/241 Gateway, 120/490 Sites Worker, and 56/121
Modal provider runtime. The map source checkpoint points to this runtime-source
commit.

# 2026-12-06 — A633: share exact candidate-success observation validation

Source commit: `c798aeac82e9f56d1ade2cdc7ea070500256420d`.

Moved the overlapping Kaggle and Hugging Face candidate-success checks into
`provider_runtime.contracts.is_successful_candidate_observation`. The shared
predicate now requires provider state exactly `succeeded`, matching provider
and source, `gpu_used is True`, and exact integer `exit_code == 0`; booleans do
not pass as exit codes. Kaggle's checksum requirement and Hugging Face's
allowlisted Space/revision/artifact validation remain provider-owned. Added
shared and backend-level regression cases for running, failed, cancelled,
provider/source mismatches, malformed success claims, and the retained Kaggle
checksum difference. ADR 0412 records the boundary.

Validation: the exact provider-runtime CI test selection passes with one
existing skip; the provider runtime compiles; root `uv run --locked pytest -q`
passes with its existing single skip; `git diff --check` passes. Independent
review found no concrete correctness or compatibility findings. No provider
calls, credentials, live resources, or settings were accessed.
The architecture-map graph-count, decision-link, and backlog contracts pass;
the measured graph sizes remain 59/242 Python core, 79/241 Gateway, 120/490
Sites Worker, and 56/121 Modal provider runtime. The map source checkpoint now
points to this runtime-source commit.

# 2026-12-05 — A632: share bounded UTF-8 output truncation

Source commit: `bde86d9b27bdac601844d02aa6c31920f0d387c7`.

Removed the duplicate `bounded_text` algorithm from Gateway's
`gpu_gateway.backends` and imported the existing canonical function from
`gpu_gateway._provider_runtime.contracts`. The Gateway import name remains
available for its existing local test consumer; runtime byte limits, split
UTF-8 replacement decoding, and the truncation result are unchanged. Added an
identity assertion to keep both provider paths on the same implementation.
ADR 0411 records that the already-packaged provider runtime is the shared
owner. No new service, dependency, provider call, or configuration was added.

Validation: Gateway CI API-contract selection passes with one existing skip;
focused `test_modal_backend.py` passes (7 passed, one existing skip), including
the shared-function identity check and byte-limit truncation of a split UTF-8
character. `git diff --check` passes. The first focused invocation used the root
environment, which lacks Gateway's optional test dependencies; rerunning in
the locked Gateway project environment passed. No provider calls, credentials,
live resources, or settings were used. The first architecture-map graph check
caught the expected added Gateway import edge (79/241 versus recorded 79/240);
the measured count and source checkpoint were refreshed, then the graph check
passed. Gateway provider-runtime namespace and image-packaging tests pass.

# 2026-12-05 — A627: share provider run identity claims

Source commit: `b9353e5c`.

Added `provider_runtime.contracts.provider_run_identity` as the authority for
the owner run ID, plan fingerprint, image digest, and exact integer start time
carried by Kaggle and Hugging Face Space handles. Both builders consume that
contract. Kaggle still validates its own bounded runtime; resource identifiers,
source revisions, request IDs, and provider lifecycle remain local. Added tests
for both complete handle shapes and an AST ownership guard that prevents either
builder from silently restoring a second implementation.

Validation: the provider-runtime CI test selection passes under a temporary
Python 3.12 environment, including Kaggle/Hugging Face backends, adapter
packaging and architecture, Gateway runtime compatibility, and plan/result
contracts (one existing skip). The focused architecture backlog, decision-link,
and source graph tests pass; `git diff --check` passes. No provider calls,
credentials, live resources, or settings were accessed. Exact-head PR CI is
pending after push.

Post-push update: required PR checks passed at exact head `41c6320a` across
Python 3.11–3.13, Sites Worker/D1, the trusted reference container, Gateway,
Gateway API/Postgres contracts, Project bridge, and publish validation.
`publish-image` was skipped by its workflow condition. PR #74 remains open and
`REVIEW_REQUIRED`; no merge or deployment occurred.

Independent review: a separate read-only reviewer examined A626 and A627,
including fixed-origin and error/response compatibility, provider-specific
identity boundaries, and test ownership. No actionable findings were
reported. The reviewer did not run tests; validation above is the recorded
test/CI evidence.

# 2026-12-05 — A626: centralize RunPod REST HTTP transport

Source commit: `842a877c`.

Moved fixed-origin request construction, Bearer authorization headers, bounded
response reads, HTTP/network failure mapping, 204 handling, and bounded JSON
decoding into `runpod_http_transport.py`. REST v1 and v2 retain their own
create/action authorization, response shape, error-detail policy, and Pod
normalization; v2 secret-bearing create requests continue to suppress reflected
provider details. The existing `_request` boundaries remain. ADR 0408 records
the ownership and compatibility contract. The Python core graph is now 59
modules and 242 acyclic static edges.

Validation: all Python tests pass (one existing skip); the focused RunPod
clients, HTTP security, architecture ownership, and graph-count tests pass.
`git diff --check` passes. Added explicit contract tests for v1 detail
precedence/trimming, v2 disclosure policy, and single transport ownership. No
provider requests, credentials, live resources, or settings were accessed.
Exact-head PR CI is pending after push.

Post-push update: required PR checks passed at exact head `1bc16134` across
Python 3.11–3.13, Sites Worker/D1, the trusted reference container, Gateway,
Gateway API/Postgres contracts, Project bridge, and publish validation.
`publish-image` was skipped by its workflow condition. PR #74 remains open and
`REVIEW_REQUIRED`; this batch does not merge or deploy the source.

# 2026-12-05 — A625: split owner-training lifecycle integration tests by state owner

Source commit: `0db6976c`.

Replaced the 467-line mixed training integration suite with
`training_lifecycle_projection.integration.test.js` and
`training_lifecycle_observations.integration.test.js`. All 14 test names,
bodies, and assertions were preserved; a comparison against the previous Git
version found no body changes other than surrounding whitespace. The existing
`worker/*.test.js` test command discovers both suites. ADR 0407 records how the
split follows `training_plan_state.js` and
`training_provider_observations.js` ownership. No runtime code or contract
changed.

Validation: both new suites pass all 14 cases; all 367 Worker tests and 21
Sites script/architecture tests pass; the Sites build succeeds; four root
architecture/status contract suites pass (6 tests); the Worker graph remains
acyclic at 120 runtime modules; `git diff --check` passes. Independent review
found no actionable issues and confirmed CI discovery and case preservation.
No provider, credential, account, or deployed setting was accessed.
Exact-head PR CI is pending after push.

Post-push update: exact-head checks passed at `74261601`; all required checks
completed successfully, while `publish-image` was skipped by its workflow
condition. PR #74 remains open with `REVIEW_REQUIRED`; no merge or deployment
occurred.

# 2026-12-05 — A624: centralize the Sites provider-adapter test environment

Source commit: `a0af6237`.

Moved the repeated provider-adapter URL and dummy credentials from eight Sites
integration test modules into the shared Worker integration fixture. Tests
select either the standard adapter profile or a named training-authorization
profile; the intentionally distinct training credentials remain available
without embedding adapter setting names in the test module. The Worker
architecture check rejects these setting names in all integration tests,
covering assignment, object-field, and `Object.assign` forms. ADR 0406 and A624
record the owner and regression guard.

Validation: all 367 Worker tests and 21 Sites script/architecture tests pass;
the focused training-authorization test passes, and the Sites build and Worker
architecture graph check pass (120 runtime modules, acyclic). Four root
architecture/status contract suites pass (6 tests); `git diff --check` passes.
Independent review found no remaining issues after the guard was strengthened
to require named fixture profiles. No production behavior, provider,
credential, account, or deployed setting changed. Exact-head PR CI is pending
after push.

Post-push update: exact-head checks passed at `a1f68370`; all required checks
completed successfully, while `publish-image` was skipped by its workflow
condition. PR #74 remains open with `REVIEW_REQUIRED`; no merge or deployment
occurred.

# 2026-12-05 — A623: align delegated integration tests with operation owners

Source commit: `75c6a44e`.

Split the former 531-line delegated lifecycle integration file into dedicated
existing-run operations, explicit reconciliation, and end-to-end
prepare/submit/recovery suites. All nine test bodies and their assertions were
preserved; the existing `worker/*.test.js` command discovers all three without
a new manifest or fixture engine. ADR 0405 records the test ownership boundary;
the repository map, README index, and A8 backlog now point to the new owners.
No runtime module, MCP contract, database, provider policy, or live setting
changed.

Validation: the focused suites pass (9 tests), the full Sites suite passes
(367 Worker tests and 21 script/architecture tests), all four selected root
architecture/status contract suites pass, the Worker graph remains acyclic at
120 runtime modules, `npm run build` succeeds, and `git diff --check` passes.
Independent read-only Security Review found no issues and verified that all
original test bodies/assertions remain present. No provider, credential, or
live resource was accessed. Exact PR CI for the pushed batch is recorded after
the remote run completes.

# 2026-12-05 — A622: separate delegated plan preparation from submission

Source commit: `e6f6ada4`.

Moved adapter-backed plan validation, source/run binding, canonical plan
persistence, idempotency validation and approval-preview shaping into
`delegated_experiment_prepare.js`. Renamed the remaining module to
`delegated_experiment_submission.js`; it owns exact-plan authorization,
free-provider policy validation, Modal budget/lease claims, and idempotent
provider submission. The prepare and submit dispatchers import their direct
owners. Existing-run status, cancellation and artifact routing remain in
`delegated_experiment_operations.js`. ADR 0404 records the boundary, and ADR
0106 now explicitly records that its combined-module description is historical.
The Worker graph now has 120 modules and 489 acyclic static edges. No MCP schema,
D1 schema, provider policy or live configuration changed.

Validation: all 367 Worker tests and 21 Sites script contract tests pass;
`npm run build`, the Worker architecture guard, and `git diff --check` pass.
The focused backlog and architecture-decision link tests pass. Independent
read-only review found no actionable issues. No provider calls, GPU jobs,
credentials, or live resources were used. Exact-head PR checks pass at
`14b690c27d00041a63957a3bde0ff95d03b1bb48`: Python 3.11–3.13, Sites Worker/D1,
trusted reference container, Gateway, Gateway API/PostgreSQL contracts,
Project bridge, and publish validation. `publish-image` is skipped by the PR
condition. PR #74 remains open and undeployed; GitHub reports
`REVIEW_REQUIRED` for one approval.

# 2026-12-05 — A621: separate RunPod submission from existing-run lifecycle

Source commit: `ae972ec7`.

Moved exact-plan validation, owner-bound authorization consumption, budget
reservation and one provider-create attempt from `runpod_lifecycle.js` into
`runpod_submission.js`. Existing-run status, cancellation, receipt recovery,
terminal reconciliation and cleanup remain in `runpod_lifecycle.js`; the
experiment dispatcher imports each operation from its owning module. Removed
the test-only lifecycle re-export of the plan validator. Centralized the
RunPod lease and completion-key environment reads in
`runpod_configuration.js`, and extended the environment-owner and module-boundary
guards. ADR 0403 records the boundary. The Worker graph now has 119 modules and
485 static edges; the two modules are 232 and 154 lines. No D1 schema, provider
behavior, admission setting, cost ceiling or public MCP contract changed.

Validation: all 367 Worker tests and 21 Sites script contract tests pass;
`npm run build`, the Worker architecture guard, and `git diff --check` pass.
Independent read-only review found no actionable issues. No provider calls,
GPU jobs, credentials, or live resources were used. Exact-head PR checks passed
at documentation head `5b3080bc4ddda6964aa0c6730369cb496800c26c`: Python
3.11–3.13, Sites Worker/D1, trusted reference container, Gateway, Gateway
API/PostgreSQL contracts, Project bridge, and publish validation. The
`publish-image` step was skipped by the PR condition. PR #74 remains open and
unmerged; GitHub reports `REVIEW_REQUIRED` for one required approval. Source
is undeployed.

# 2026-12-05 — A620: centralize canonical JSON byte encoding

Source commit: `078f738f`.

Added `gpu_control.canonical_json.canonical_json_bytes` as the sole Python
core/Gateway owner of converting canonical JSON text to ASCII bytes. Core
fingerprints, completion results, signed authorization, provider evidence,
candidate receipts, opaque API cursors, and persisted authorization envelopes
now call it. Signed authorization retains its bounded scalar validation;
receipt scope, cursor shape, signatures, and storage semantics remain with
their domain owners. Removed the test-only `canonical_payload_bytes` adapter
and migrated all four consumers to the production owner. ADR 0402 supersedes
the narrower ADR 0397 adapter design.

Validation: Python core full suite passes (907 passed, 1 skipped, 5 subtests);
Gateway API-contract suite passes with one existing opt-in skip; focused
receipt, candidate result, paid/credit authorization, test-module ownership,
canonical JSON, backlog, and graph contracts pass; compilation and
`git diff --check` pass. Refreshed and rechecked the architecture-map module
size snapshot against the same source commit (only `gateway/gpu_gateway/config.py`
changed, from 422 to 424 lines). The Gateway graph remains 79 modules / 240
edges. Independent Security Review found no issues. Exact source commit
`078f738f` passes PR #74 CI, Project bridge, Sites provider/Gateway and
PostgreSQL contracts; the canary image build passed with `push: false`, and
`publish-image` was skipped. PR #74 remains open and unmerged; source is
undeployed. No provider job, live resource, credential, account setting, or
production state changed.

# 2026-12-05 — A619: centralize Gateway signing-key label syntax

Provider-evidence envelopes and candidate receipts repeated the same bounded
Ed25519 signing-key label grammar, while Settings passed parallel copies into
their trusted-key maps. Added `signing_key_identity.py` as the owner and
migrated all three consumers. Candidate-receipt signer/provider scope and
provider-evidence's bare key ID remain separate; HMAC delegation and
authorization issuer identifiers were deliberately not merged. Updated the
Gateway graph from 78 modules/237 edges to 79/240 and refreshed the snapshot
source to code commit `dd8531d0`. ADR 0401 records the contract.

Validation: key-config, provider-evidence, and candidate-receipt suites pass
(48 tests); Gateway API-contract suite passes with one existing opt-in test
skipped; backlog and architecture-map graph contracts pass (3); affected
modules compile and `git diff --check` passes. Exact-head PR #74 CI at
`f01c4670` passes: Python 3.11–3.13, Sites Worker/D1, Project bridge, Gateway,
Gateway API/PostgreSQL contracts, trusted reference container, and publish.
`publish-image` is skipped by the PR condition. Independent Security Review
found no issues. PR #74 remains open and review-required; no merge or deployment
occurred. No credentials, database, provider, deployment, or experiment state
changed.

# 2026-12-05 — A618: use the generated namespace matcher in Gateway settings

Gateway validated the Hugging Face artifact repository and Space allowlists
with inline copies of the generated `owner/name` namespace regex. Both settings
now call `gpu_control.namespace_name.is_namespace_name`, while each field keeps
its existing required-list, duplicate, token, and error handling. Extended
the namespace ownership test to cover `config.py` and exercise valid and
newline-rejected values through both allowlists. ADR 0400 records the boundary;
accepted values and authorization policy are unchanged.

Validation: Gateway API-contract suite passes with one existing opt-in test
skipped; namespace, Settings, and configuration-ownership suites pass (23
tests); architecture backlog and map graph contracts pass (3); affected
modules compile and `git diff --check` passes. Exact-head PR #74 CI at
`6bc51514` passes: Python 3.11–3.13, Sites Worker/D1, Project bridge, Gateway,
Gateway API/PostgreSQL contracts, trusted reference container, and publish.
`publish-image` is skipped by the PR condition. Independent Security Review
found no issues. PR #74 remains open and review-required; no merge or deployment
occurred. No credentials, database, provider, deployment, or experiment state
changed.

# 2026-12-05 — A617: share Gateway architecture-test source loading

Two Gateway architecture test modules independently resolved and parsed source
files from `gpu_gateway`. Added the test-only
`gateway_architecture_test_support.gateway_module_tree` owner and migrated both
callers. The test-structure contract requires the single definition and both
imports and rejects local `_tree` copies. ADR 0399 records the test boundary;
runtime code and test behavior are unchanged.

Validation: both architecture suites and the Gateway test-structure suite pass
(11 tests); the exact Gateway API-contract suite passes with one existing
opt-in test skipped; backlog contract (2 tests), affected-module compilation,
and `git diff --check` pass. Exact-head CI at `afe0b30e` passes: Python
3.11–3.13, Sites Worker/D1, Project bridge, Gateway, Gateway API/PostgreSQL
contracts, trusted reference container, and publish. `publish-image` is
skipped by the PR condition. Independent Security Review found no issues in
A616/A617. PR #74 remains open and review-required; no merge or deployment
occurred. No credentials, database, provider, deployment, or experiment state
changed.

# 2026-12-05 — A616: centralize Docker integration-test readiness

Four opt-in Gateway integration modules had local Docker daemon checks. Three
allowed executable lookup or timeout errors to escape collection; the fourth
treated those failures as Docker unavailable. Added the test-only
`docker_test_support.docker_daemon_ready` owner and migrated all four callers.
The Gateway test-structure contract now enforces unique ownership, all four
imports, absent local copies, and behavior for missing Docker, success, failed
daemon response, and timeout. ADR 0398 records the boundary; production code,
test suite assignments, runtime behavior, and provider state are unchanged.

Validation: Gateway API-contract CI suite passes (one existing opt-in test
skipped); architecture backlog contract passes (2 tests); affected modules
compile; `git diff --check` passes. Exact-head PR #74 checks at code commit
`a3561e75` pass: Python 3.11–3.13, Sites Worker/D1, Project bridge, Gateway,
Gateway API/PostgreSQL contracts, trusted reference container, and publish.
`publish-image` is skipped by the PR condition. The four Docker integration
modules remain opt-in and were not run against Docker/PostgreSQL resources.
PR #74 remains open and review-required; no merge or deployment occurred. No
credentials, database, provider, deployment, or experiment state changed.

# 2026-12-05 — A608: centralize artifact filesystem entry names

`ArtifactStore`, `backup_generation.py`, and `migrate_artifact_permissions.py`
independently validated the same 64-hex scope and `.blob` filename patterns. Added
`is_artifact_scope_name` and `is_artifact_blob_name` to the existing
`gpu_gateway.artifact_identity` owner, based on the Python core's canonical
64-hex syntax, then migrated all three callers. Backup digest checks also use
the shared lowercase-hex fragment. Extended the artifact identity tests to cover
valid/invalid path names and reject inline duplicates in all three consumers.
Names and on-disk formats are unchanged.

Validation: artifact identity, permission migration, backup artifact/archive,
backup generation, artifact storage/filesystem ownership, and shared-hex tests
pass (57 tests); the exact Gateway API-contract CI invocation passes. Test
assignment, architecture-decision, backlog-link, and shared-hex checks pass
(22); module compilation and `git diff --check` pass. Exact-head CI at
`2734a2a0` passes: Python 3.11–3.13, Sites Worker/D1, Gateway/API/PostgreSQL
contracts, Project bridge, trusted reference container, and publish;
`publish-image` is skipped under the PR condition. PR #74 remains open and
review-required; no merge or deployment occurred. No filesystem, database,
provider, credential, deployment, or experiment state changed.

# 2026-12-05 — A609: centralize artifact digest validation

Artifact retrieval and the live-filesystem/archive backup verifiers separately
checked artifact SHA-256 values against the same lowercase 64-hex rule. Added
`is_artifact_sha256` to `gpu_gateway.artifact_identity` and migrated these
artifact-specific consumers. Other SHA-256 fields retain their domain-owned
contracts; wire formats and stored data remain unchanged. ADR 0393 records the
boundary.

Validation: artifact identity, artifact storage, backup artifact/archive,
backup generation, and artifact permission migration suites pass (44 tests).
The exact Gateway API-contract invocation plus test-module assignment,
architecture-decision, backlog-link, and shared-hex suites pass (one existing
opt-in test skipped); module compilation and `git diff --check` pass. Exact-head
CI at `ed1ee079` passes: Python 3.11–3.13, Sites Worker/D1, Gateway/API/
PostgreSQL contracts, Project bridge, trusted reference container, and publish;
`publish-image` is skipped under the PR condition. PR #74 remains open and
review-required; no merge or deployment occurred. No filesystem, database,
provider, credential, deployment, or experiment state changed.

# 2026-12-05 — A610: refresh the architecture-map source checkpoint

The repository map still pointed at older PR source trees for both its guarded
runtime-graph snapshot and its Sites line-count inventory. Refreshed those
checkpoints to `ed1ee079`, the current candidate tree, and remeasured every
listed Sites module. All listed line counts and graph sizes remain unchanged.

Validation: repository graph-map and Modal graph checks pass (5 tests); Worker
graph discovery tests pass (7 tests), and the Worker architecture check reports
an acyclic graph across 118 runtime modules. No runtime, data, provider,
credential, deployment, or experiment state changed.

Exact-head CI at `3fcf922d` passes: Python 3.11–3.13, Sites Worker/D1,
Gateway/API/PostgreSQL contracts, Project bridge, trusted reference container,
and publish; `publish-image` is skipped under the PR condition. PR #74 remains
open and review-required; no merge or deployment occurred.

# 2026-12-05 — A611: centralize artifact filesystem path derivation

The Gateway artifact store and live/archive backup verifiers independently
derived the hashed run-scope directory and `.blob` filename. Added
`artifact_scope_name` and `artifact_blob_name` to `gpu_gateway.artifact_identity`
and migrated runtime, backup, and fixture consumers. Golden output vectors
preserve the existing on-disk layout. ADR 0394 records the boundary; no file,
database or backup format changes.

Validation: artifact identity, storage, owner migration, backup artifact/
archive, backup generation, and permission migration suites pass. The exact
Gateway API-contract invocation plus test-module assignment, architecture-
decision, backlog-link, and shared-hex suites pass (one existing opt-in test
skipped); module compilation and `git diff --check` pass. Exact-head CI found
the Gateway graph edge count was one higher than the repository-map snapshot;
A612 updates the measured count. No filesystem, database, provider,
credential, deployment, or experiment state changed.

# 2026-12-05 — A612: refresh the Gateway graph edge count

A611 routes owner migration through the canonical artifact identity module,
adding one legitimate Gateway import edge. Updated the map to current tree
`d94eaf04`; Python core remains 58 modules / 241 edges, Gateway is 78 / 237,
and Modal remains 56 / 121. Sites Worker remains 118 / 476. This corrects the
measurement used by the repository-map architecture test.

Validation: repository graph-map and Modal graph checks pass (5 tests); Worker
graph discovery passes (7 tests) and the architecture guard confirms the
118-module graph is acyclic and reachable. Exact-head CI at `1cb99968` passes:
Python 3.11–3.13, Sites Worker/D1, Gateway/API/PostgreSQL contracts, Project
bridge, trusted reference container, and publish; `publish-image` is skipped
under the PR condition. PR #74 remains open and review-required; no merge or
deployment occurred.

# 2026-12-05 — A613: connect artifact metadata to its digest owner

The Gateway `ArtifactMetadata` wire model used the generic lowercase-hex
pattern independently of the artifact storage/backup validator. Added
`ARTIFACT_SHA256_FIELD_PATTERN` to `artifact_identity` and wired the metadata
schema to it. Other digest fields retain their separate domain contracts. The
accepted JSON shape stays unchanged. ADR 0395 records the rule.

Validation: artifact identity/storage/backup/permission and owner-migration
suites pass; the exact Gateway API-contract invocation plus architecture and
backlog checks pass (one existing opt-in test skipped). Module compilation and
`git diff --check` pass. Exact-head CI at `205247ba` passes: Python 3.11–3.13,
Sites Worker/D1, Gateway/API contracts, Project bridge, trusted reference
container, and publish; `publish-image` is skipped under the PR condition. No
data, credential, provider, deployment, or experiment state changed.

# 2026-12-05 — A614: split local container test ownership

`test_local_backend.py` mixed container construction, environment isolation,
image immutability and provenance with backend dispatch, result parsing and
reconciliation. Moved the pure container policy checks to
`test_local_container_contracts.py`; kept lifecycle/result tests in the
original module and assigned both in Gateway API-contract CI. ADR 0396 records
the boundary. Assertions are retained; runtime code is unchanged.

Validation: both test modules and the assignment guard pass (18 tests); the
exact Gateway API-contract suite passes with one existing opt-in test skipped;
`git diff --check` passes. Exact-head CI at `c6549184` passes: Python 3.11–3.13,
Sites Worker/D1, Gateway/API/PostgreSQL contracts, Project bridge, trusted
reference container, and publish; `publish-image` is skipped under the PR
condition. PR #74 remains open and review-required. No provider, credential,
deployment, or experiment state changed.

# 2026-12-05 — A615: share canonical JSON for signed test payloads

Four Gateway test modules had identical `_canonical` JSON encoders for signed
receipt and authorization fixtures. Added the test-only
`canonical_payload_bytes` adapter over `gpu_control.canonical_json` and migrated
all four. The Gateway test-structure suite now verifies byte equivalence and
prevents local copies. ADR 0397 records the boundary; production code and wire
formats are unchanged.

Validation: the four affected fixture suites plus the Gateway test structure
contracts pass; the full Gateway API-contract suite passes with one existing
opt-in test skipped; `git diff --check` passes. Exact-head CI at `904271bb`
passes: Python 3.11–3.13, Sites Worker/D1, Gateway/API/PostgreSQL contracts,
Project bridge, trusted reference container, and publish; `publish-image` is
skipped under the PR condition. PR #74 remains open and review-required. No
provider, credential, deployment, or experiment state changed.

# 2026-12-05 — A607: use the canonical run-ID syntax in backup verification

`gateway/deploy/backup_generation.py` independently compiled the same exact
32-character lowercase-hex run-ID pattern already owned by
`gpu_control.hex`. Switched its backup-manifest readers to
`LOWERCASE_HEX_32_PATTERN`. Extended the existing artifact-backup contract
suite to require the canonical pattern, reject a duplicate inline definition,
and preserve uppercase, short, long, and non-hex rejection. No data format or
backup behavior changed for valid run IDs.

Validation: the artifact-backup, provider-identity, and shared-hex tests pass
(27 tests); the exact Gateway API-contract CI invocation passes, including the
new tests; architecture-decision and backlog-link checks pass (17 tests).
`git diff --check` passes. Exact-head PR #74 CI at code commit `c44b8787`
passes: Python 3.11–3.13, Sites Worker/D1, Gateway/API/PostgreSQL contracts,
Project bridge, trusted reference container, and publish; `publish-image` was
skipped under the PR condition. PR #74 remains open and review-required; no
merge or deployment occurred. No database, provider, credential, deployment,
or experiment state changed.

# 2026-12-05 — A606: split Modal adapter architecture guards by owner

The 437-line `test_provider_adapter_packaging.py` mixed deploy-image contents,
single-owner/pure-contract rules, and runtime lifecycle/resource wiring. Split
those checks into packaging, architecture, and wiring suites while preserving
their assertions. Registered the two focused suites in the existing Gateway
provider-runtime CI invocation and extended its assignment guard. ADR 0390
records the test ownership boundary; no runtime behavior changed.

Validation: the six directly affected adapter suites pass (45 tests). The exact
Gateway CI provider-runtime invocation passes with one opt-in integration test
skipped. The repository `.venv` alone lacks Gateway test dependencies, so the
validation used `gateway/.venv` and the workflow's `PYTHONPATH`. Exact-head CI
at source commit `0c0d2ee7` passes: Python 3.11–3.13, Sites Worker/D1,
Gateway/API/PostgreSQL contracts, Project bridge, trusted reference container,
and publish; `publish-image` was skipped under the PR condition. PR #74 remains
open and review-required; no merge or deployment occurred. No credentials,
provider, deployment, or experiment state changed.

## 2026-12-05 — A605: share Modal lifecycle test storage semantics

Five Modal lifecycle suites defined separate `put(..., skip_if_exists=True)`
fakes with identical first-claim behavior. Replaced them with
`test_modal_support.FakeModalDict`, converted the RunPod relay test from its
custom `records` wrapper to the same mapping API, and added an architecture
check that all five consumers import the shared double and do not define a
local `put`. The helper filename is excluded from Modal runtime source
discovery. Added `test_custom_training_lifecycle.py`, previously absent from the
routine Modal CI list, plus the architecture guard to that CI step. ADR 0389
records that the fake does not establish production Dict durability or
concurrency. No runtime or provider behavior changed.

Validation: the exact Modal CI test command for these suites plus provider
packaging passes (88 tests); `git diff --check` passes. Exact-head PR #74 CI at
`35c593d4` passed: Python 3.11–3.13, Sites Worker/D1, Gateway and PostgreSQL
contracts, Project bridge, trusted reference container, and publish. The
publish-image job was skipped under the PR condition. PR #74 remains open and
blocked on review; no merge or deployment occurred. No credentials, provider,
or experiment state changed.

## 2026-12-05 — A604: share Gateway PKCE S256 challenge derivation

External OIDC created its authorization challenge with inline SHA-256 and
Base64URL calls; local OAuth repeated those operations via a private
`_b64url` helper, and three test modules imported a duplicate test-only helper.
Added `gpu_gateway.oauth_pkce.s256_code_challenge`, migrated both runtime
callers and the test setup, removed the superseded test helper, added the RFC
7636 known-answer vector, and expanded the Gateway architecture guard to both
call sites. Verifier validation, state handling, token storage, and error
mapping stay with their OAuth flows. ADR 0388 records the boundary. Gateway
graph counts changed to 78 modules / 236 edges at source commit `7aa0f7f5`.

Validation: Gateway local OAuth, refresh, registration, external OIDC, and
owner migration tests pass (29); the Gateway architecture and import-boundary
tests pass (19); all Gateway Python modules compile; graph count, architecture
decision-link, backlog-contract, and `git diff --check` tests pass. Exact-head
PR #74 CI at `c157b991` passed: Python 3.11–3.13,
Sites Worker/D1, Gateway, Gateway API/PostgreSQL contracts, Project bridge,
trusted reference container, and publish. `publish-image` was skipped under
the PR condition. PR #74 remains open with no submitted reviews; no merge or
deployment occurred. No provider, credential, or experiment state changed.

## 2026-12-05 — A603: use the canonical Gateway owner digest in external OIDC

`ExternalOIDC.verify` derived the persisted issuer/subject owner key inline,
while local authentication and owner migration used
`owner_identity.owner_identity_digest`. Changed external OIDC verification to
use the canonical owner and expanded `test_gateway_owner_identity_derivation_has_one_authority`
to reject a local implementation in all three consumers. Added an integration
assertion that an externally authenticated owner matches the persisted digest.
ADR 0387 records the compatibility boundary. The source graph gained one
Gateway internal import edge; the map now records 77 modules / 234 edges at
source commit `8c0ac737`. No token validation, scope, persistence value,
credential, provider state, or deployment behavior changed.

Validation: the Gateway owner migration and external OIDC tests pass (19
tests); the full Gateway architecture guard passes (10 tests); the architecture
map, decision-link and backlog-contract checks pass; `git diff --check` passes.
PR #74 exact-head CI for the previous map-only commit `147b92dd` passed,
including the PostgreSQL-backed Gateway contracts and the RunPod image build.
The A603 source commit `8c0ac737` and its ADR/map record at exact PR head
`30a7c092` are pushed. Exact-head CI passed: Python 3.11–3.13, Sites Worker
and D1, Gateway, Gateway API and PostgreSQL contracts, Project bridge, trusted
reference container, and publish. `publish-image` was skipped by its PR
condition. PR #74 remains open and blocked on review; nothing was merged or
deployed.

## 2026-12-05 — A602: refresh the current architecture-map measurements

The repository map still named A596/`0ce4b4ac` for its structural snapshot
and A556/`47e55930` for module hotspots. Re-measured the guarded Python core,
Gateway, Sites Worker, and Modal graphs at source tree `ba43118d`; graph counts
are unchanged and the graph guards pass. Refreshed every listed Worker, Gateway,
core, and Modal hotspot line count against that tree. Clarified that generated
contracts now cover key shared subcontracts, while full plan/observation,
cross-provider cleanup receipt, and capability schemas remain partial under
A10. No runtime behavior or external state changed.

Validation: the Sites `npm test` suite passes (366 tests), including generated
contract freshness and the Worker graph guard. Python graph-count,
decision-link, and backlog-contract tests pass; current-count measurements
were cross-checked directly against each listed source file. `git diff --check`
passes.

## 2026-12-05 — A601: separate environment and systemd test ownership

The systemd test module contained one large test that mixed environment
template values, database roles, provider/signing credential templates, and
which services could read those files. Moved template content and value checks
to `test_deployment_environment_ownership.py`, adding one active-value parser
there. Kept only service-to-secret-file isolation assertions in
`test_deploy_units.py`. ADR 0386 records the separation; both modules remain in
their existing Gateway CI suites.

Validation: deployment-unit, environment-ownership, and Gateway test-module
assignment suites pass (24 tests); `git diff --check` passes. Exact-head CI is
pending after push. No runtime or external state changed.

## 2026-12-05 — A600: separate Hugging Face Space preflight and lifecycle tests

`test_huggingface_space_backend.py` mixed remote-call preflight checks with
post-submission lifecycle behavior and defined a shared fake API/client and
run builder. Moved quota, allowlist, private-visibility, completion-capability,
and exact Gradio contract checks into `test_huggingface_space_preflight.py`.
Kept submission, reconciliation, capture/receipt, and cancellation behavior in
`test_huggingface_space_backend.py`. The narrowly scoped shared fakes and plan
builder now live in `huggingface_space_test_support.py`; both test modules are
assigned to provider-runtime CI. ADR 0385 records the boundary.

Validation: the two focused suites and test-module assignment contract pass
(22 tests). The full provider-runtime suite and exact-head CI are pending after
push. No provider, credentials, runtime configuration, deployment, or
experiment state changed.

## 2026-12-05 — A599: reconcile completed contract work in the task pool

The progress log recorded A589–A595 as implemented and validated, with source
commits, focused tests, and exact-head PR #74 check evidence. Their task-pool
headings omitted completion state and could be mistaken for unfinished work.
Marked those seven entries `completed in source`; no source, test, or external
state changed. The labels mean implementation is present in this source
candidate, not that it is merged or deployed.

Validation: backlog contract, decision-link, and repository-map graph tests
pass (5 tests); current PR #74 head `22a08142` has all required CI checks passed,
with `publish-image` skipped under its PR condition. The PR remains open and
undeployed.

## 2026-12-05 — A598: keep Kaggle quota parser tests single-owner

`test_kaggle_backend.py` duplicated the conservative and ambiguous quota-JSON
parser cases already owned by `test_kaggle_quota.py`. Removed the duplicate
parser assertions and import. Kept the backend contract that refuses submission
when quota evidence is unknown or insufficient. ADR 0384 records this boundary.

Validation: Kaggle backend, quota parser, and Gateway test-manifest contracts
pass (26 tests); `git diff --check` passes. This is test-only cleanup: no
provider, credential, configuration, deployment, or experiment state changed.

## 2026-12-05 — A597: give Gateway deployment tests domain owners

`gateway/tests/test_deploy_units.py` mixed systemd service boundaries with
environment-template values, worker-image packaging, and Caddy proxy-template
security. Kept systemd service identity, privilege, sandbox, timer, CI verify,
and per-unit environment-file isolation assertions there. Moved the shared
environment values to `test_deployment_environment_ownership.py`, worker image
contents and provider dependencies to `test_provider_runtime_compat.py`, and
Caddy template filtering/security checks to `test_caddy_proxy_integration.py`.
The Caddy module now belongs to routine provider-runtime CI for its static
contract; its real disposable-container integration remains opt-in. ADR 0383
records the ownership boundary.

Validation: the four focused suites pass (21 passed, one opt-in integration
skipped), Gateway test-module assignment checks pass (5 tests), and
`git diff --check` passes. Assertions and runtime behavior are unchanged. No
provider, credential, configuration, deployment, or experiment state changed.

## 2026-12-05 — A558: unify Worker training cleanup-field interpretation

Sites Worker training persistence, live reconciliation, and historical-result
projection each interpreted `cleanup_state` and its legacy `cleanup` alias
with separate truthy fallbacks. Added `training_cleanup_state.js` as the single
Worker parser, using the generated training cleanup vocabulary and rejecting
unknown or conflicting fields. Migrated all three boundaries to that parser;
single-field historical aliases still normalize to `cleanup_state`. Worker and
Modal now run the same `training-cleanup-state-cases.json` vectors. Added
regressions proving conflicting claims cannot be persisted, accepted from a
provider, or used to unlock a historical terminal result. ADR 0348 records the
contract.

The Worker graph now measures 112 reachable runtime modules / 423 static
import edges at code candidate `13fb8dd8`; the architecture map records that
source snapshot. Validation: the complete Sites `npm test`
suite passes (353 tests), the Modal cleanup lifecycle suite passes, the
decision-link/backlog/status contracts pass (9 tests), the Worker architecture
guard reports an acyclic graph, and `git diff --check` passes. This source-only
change does not touch provider, credential, setting, budget, admission,
deployment, or experiment state. Exact-head CI then exposed a stale root
architecture allowlist for the old alias readers; updated it to name the new
parser owner. The full root Python suite passes locally with one expected
skip. Corrected exact-head CI passed across Python 3.11–3.13, Sites Worker/D1,
Gateway, PostgreSQL contracts, Project bridge, and publish; the image publish
step was skipped by its PR condition. GitHub still reports `REVIEW_REQUIRED`.

## 2026-12-05 — A557: give the unlinked GitHub state one explanation owner

`github_connection_status` and `github_repositories` duplicated the same
owner-facing explanation for `GITHUB_CONNECTION_REQUIRED`. Moved the shared
message to one private constant in `github_tools.js` and added an integration
assertion that both tools return identical guidance. Setup misconfiguration
and successful-connection messages remain distinct. ADR 0347 records the
boundary.

Validation: the focused owner-connections integration suite and architecture
decision-link/backlog-ID contracts pass; `git diff --check` passes. After push,
all required exact-head PR checks passed and the image-publication job was
skipped; GitHub reports `REVIEW_REQUIRED`. This is a source-only candidate
change: no MCP schema, persisted state, owner connection, provider setting,
credential, deployment, or experiment changed.

## 2026-12-05 — A556: give RunPod adapter operations a domain owner

Moved RunPod-only operation validation and dispatch (fixed route selection,
owner/plan binding, exact request checks, and one-use create claims) from the
Modal/FastAPI composition root into `provider_adapter_runpod.py`. The Sites
adapter still authenticates the signed envelope and delegates only the verified
owner and arguments. `RUNPOD_API_KEY` now has that domain module as its sole
reader. Added offline behavioral coverage for idempotent create replay,
pre-claim rejection, owner/job mismatch, and fixed catalog routing. Refreshed
the Modal architecture graph measurement to 53 modules / 93 edges at
`47e55930`. The SDK-free Modal ownership, packaging, architecture, submission,
observation, contract, core, and RunPod suites pass (81 tests); repository graph,
decision-link, and backlog checks pass (5 tests). Python compilation and
`git diff --check` pass. Full Modal test discovery is unavailable locally
because this environment lacks the Modal SDK. No provider call, credential
change, deployment, or experiment was performed.

## 2026-12-05 — A555: make Sites Worker setting ownership declarative

Moved the complete static Worker binding-to-reader map out of
`check-worker-architecture.mjs` into
`sites/gpu-control-sites/contracts/worker-environment-ownership.json`. The
architecture check now loads that contract, validates its shape and module
owners, and still rejects missing/extra runtime reads and doc drift. Computed
account-evidence keys retain their existing bounded reader allowlist, separate
from statically named settings. Updated the configuration inventory and
repository map and added ADR 0345. This is source ownership evidence only; it
does not assert hosted binding values. No runtime behavior or external state
changed. Validation: Sites `npm test` passes all 20 script tests and 350 Worker
tests; the runtime graph is acyclic across 111 modules. Modal ownership,
packaging, and architecture suites pass (31 tests), and architecture link and
backlog checks pass (4 tests). Both Modal and Worker ownership manifests reject
duplicate JSON keys.

## 2026-12-05 — A554: make Modal environment ownership declarative

Moved the exact Modal environment-reader and whole-environment-handoff maps
from `test_configuration_ownership.py` into
`sites/gpu-control-sites/contracts/modal-environment-ownership.json`. Both
configuration ownership and adapter-packaging tests now consume that same
manifest through `test_configuration_support.py`; contract checks validate its
schema, reject empty or duplicate owners, and keep it outside the packaged
Modal directory. Updated the architecture inventory, repository map, and A11
backlog, and added ADR 0344 to supersede ADR 0324's map-placement choice. The
focused ownership and packaging suites pass (28 tests), with architecture graph
guards bringing the combined run to 31 passing tests. No runtime configuration,
provider, credential, Site setting, deployment, or experiment changed.

## 2026-12-05 — A553: give delegated result/artifact tests a domain owner

Moved five integration cases for terminal-result visibility, cleanup evidence,
and immutable artifact retrieval from the 768-line delegated lifecycle suite
into `delegated_result_artifacts.integration.test.js`. The lifecycle suite is
now 531 lines and the new domain suite is 242 lines; runtime imports and
behavior are unchanged. All 14 tests across both files pass, and the complete
Sites suite passes (350 tests). The repository map and A8 backlog now name the
new test owner. No provider, credential, Site setting, deployment, or
experiment changed.

## 2026-12-05 — A552: refresh repository architecture measurements

Refreshed `repository-map.md` against candidate `e821c978` after verifying the
checked-out source. The Worker graph-count guard, architecture decision-link
guard, and refactoring-backlog contract pass (5 tests). Re-measured the Modal
adapter files and added `provider_adapter_submission.py` as the explicit owner
of async submission, ambiguous-outcome recovery, and observation transitions.
The map now distinguishes that module from contract validation and core
composition. `git diff --check` passes, and no older snapshot SHA or stale
Modal line-count values remain in the current measurement section.

No runtime code, provider, credential, Site setting, deployment, or experiment
changed.

## 2026-12-05 — A545: guard the provider plan contract boundary

ADR 0340 assigns pure fixed-workload plan and authorization checks to
`provider_adapter_contract.py`. Added a packaging architecture test that rejects
imports from provider adapters, lifecycle/backends, persistence-facing or
networking modules, and verifies that `AdapterError` has only the contract
module as its class owner. This guards the dependency direction established in
A543.

Validation: provider adapter packaging/core/observation/contract suites pass
(54 tests). This new guard is included in the existing Gateway CI contract
invocation. No runtime code or external state changed.

## 2026-12-05 — A544: give Modal observation tests a domain owner

`test_provider_adapter_core.py` mixed plan construction, authorization,
submission, provider observation, cancellation, cleanup, and artifact retrieval.
Moved the ten observation/lifecycle/artifact cases to
`test_provider_adapter_observation.py` and placed deterministic plan and
authorization builders in `test_provider_adapter_builders.py`. Added the new
observation suite to the Gateway CI contract invocation. The production import
graph is unchanged because the new files are test modules.

The focused adapter suites pass (71 tests), and the complete available Modal
suite passes (211 tests). `test_map_training_backend.py` remains excluded from
local collection because the `modal` Python package is unavailable in this
environment; GitHub CI's trusted reference container remains the authoritative
check for that module. Workflow-security, architecture-map and decision-link
tests pass (17 tests), as do `py_compile` and `git diff --check`.

## 2026-12-05 — A509: remove repeated training lifecycle ownership prose

The repository map's Sites hotspot section described the owners of
`training_plan_state.js`, `training_provider_observations.js`,
`training_tool_reconciliation.js`, and `training_tools.js` twice: once with the
production hotspot inventory and again after the Worker integration-suite
list. Removed the second copy and kept that paragraph focused on test-suite
ownership. This leaves one source-level ownership statement and one distinct
test-boundary statement without merging their meanings.

Validation: the architecture map graph-count, decision-link, backlog-ID, and
Project Status contract tests pass; `git diff --check` passes. The Worker
architecture guard still reports an acyclic graph across 111 runtime modules.
No source behavior, provider, credential, Site setting, deployment, or
experiment changed.

## 2026-12-05 — A508: preserve canonical status/map assertions

The first exact-head CI run for the A507 documentation refresh exposed two
existing Project Status contract assertions: Verification must retain links to
the feature PRs and the GitHub-authority statement, and the architecture map
must keep identifying the stable main product-code source separately from its
current candidate graph snapshot. Python 3.11/3.12/3.13 failed on those
documentation assertions; the other completed jobs passed, while
`gateway-postgres-contracts` and `publish` were still running at the time of
the first read.

Restored those stable references and kept mutable PR-head evidence in
GitHub rather than copying it into the canonical status page. The focused map,
ADR-link, backlog, and Project Status tests pass (8 tests); `git diff --check`
passes. On PR revision `a35a1e100916d2aaf7cd746e0233e4a74357a399`, exact-head
CI completed with ten checks successful and the PR-only `publish-image` check
skipped; no review was submitted and the PR remains unmerged.

## 2026-12-05 — A507: rebind architecture-map measurements to the current source

The repository map still labeled its runtime graph and source hotspots with
the 2026-12-04 source snapshot `2d24fcd5`, although the latest non-documentation
code in the consolidated PR #74 worktree is `68858836` (2026-12-05). Recounted
the listed Worker, Gateway, Python-core, and Sites-owned Modal modules; fixed
the training lifecycle counts and made the Modal paths explicit. Replaced
volatile Gateway test-file line counts and informal suite labels with the
current contract-owner filenames and CI-manifest ownership.

The same refresh re-read the owner-scoped GitHub connection/repository tools:
the saved All-repositories grant remains distinct from the GPU Control owner
link, which still reports `connected=false` and `GITHUB_CONNECTION_REQUIRED`.
GitHub reports PR #74 open and unmerged at `e092903e`; ten exact-head checks
succeeded, `publish-image` was skipped, and no review has been submitted. The
map now identifies the measured source, and Project Status preserves the
source-versus-live boundary.

Validation: `node sites/gpu-control-sites/scripts/check-worker-architecture.mjs`
reports an acyclic graph across 111 runtime modules. The architecture map,
decision-link, and backlog-ID contract tests pass (4 tests), and
`git diff --check` passes. No provider, credential, App scope, Site setting,
deployment, or experiment was changed.

## 2026-12-05 — A506: refresh owner training projections without provider polling

At 2026-12-04 22:40 UTC, the owner-scoped `training_list` returned four MAP
runs persisted as `dispatching / cleanup_state=unknown`. It showed one
registration with an execution profile and two functional-quotient-compression
registrations without profiles. This is D1-backed list evidence only; it does
not establish current Modal resource state or cleanup. I did not call
`training_status`, reconcile, submit, cancel, or delete resources, avoiding a
potentially billed provider control call and preventing an ambiguous action on
the existing runs. A326 remains open for independent same-run cleanup evidence.

No state mutation or experiment occurred. Run identifiers and provider handles
are omitted from the repository record.

## 2026-12-05 — A505: enforce unique architecture backlog task IDs

While recording A503, the detailed backlog already contained a different A472
task, so reusing that identifier created an ambiguous second task. Added a
dedicated root architecture contract that requires each backlog task heading
to have a unique ID, then replaced the colliding row with the matching A503
and A504 records and added A505 for this guard. The new test failed first on
the duplicate and passes after the correction.

Validation: `gateway/.venv/bin/python -m pytest -q
tests/test_architecture_backlog_contract.py` passes (1 test), along with the
Gateway manifest and architecture ownership tests (6 tests); `git diff
--check` passes. Root CI runs the full `pytest` suite, which includes this
contract. No runtime behavior or external state changed.

## 2026-12-05 — A504: verify the refreshed source snapshot on exact-head CI

After pushing A472, GitHub reports PR #74 at
`433400949d945c90387eb4046e9b40d0cb535568`, still open and unmerged. All ten
required exact-head checks completed successfully. The `publish-image` check
was skipped by its PR condition; this is not an image publication. The PR
review list remains empty and GitHub reports merge state `blocked`. Refreshed
the status timestamp; no merge, deployment, provider execution, or security
setting change occurred.

Validation: GitHub check-runs and PR review endpoints read directly at
2026-12-05 07:33 JST; local focused suites and `git diff --check` had already
passed for A472.

## 2026-12-05 — A503: refresh live GitHub linkage and Gateway CI inventory evidence

At 07:26 JST, the current owner-scoped GPU Control MCP still reports the
GitHub App setup as configured while the owner connection is disconnected;
repository listing returns `GITHUB_CONNECTION_REQUIRED`. The saved
All-repositories installation grant and this owner OAuth link are separate
states. PR #74 is open and unmerged at `0596944e530b965ac7c55fe025070651ebef0429`;
its live tool catalog has not caught up with the candidate's all-repository
callback contract. No installation scope, credential, provider, admission,
budget, deployment, or experiment was changed.

The Gateway architecture backlog still carried a 2026-12-01 CI count of 57/82.
Current routine manifests assign 105 of 110 top-level Gateway test modules
(14 provider-runtime, 83 API, 8 PostgreSQL); five more have explicit opt-in
reasons. `gateway/tests/test_test_module_contracts.py` verifies exact assignment
coverage. Updated the inventory and caller-check date in the backlog, and
refreshed the live-linkage timestamp in `docs/STATUS.md`.

Validation: `gateway/.venv/bin/python -m pytest -q
gateway/tests/test_test_module_contracts.py` passes (3 tests); the focused
architecture ownership tests pass (3 tests); `git diff --check` passes. No
runtime or external state was changed.

## 2026-12-05 — A502: correct the Worker graph builder paths in the architecture map

While checking whether the repository map still matched the current checkout,
both references to `scripts/worker-module-graph.mjs` proved unresolvable from
the repository root. The authoritative module is
`sites/gpu-control-sites/scripts/worker-module-graph.mjs`; corrected both
references without changing graph ownership or recorded counts.

Validation: `node scripts/check-worker-architecture.mjs` passes and reports an
acyclic graph across 111 runtime modules. The focused root documentation and
graph-count contract tests pass 7/7. No runtime code, provider, deployment,
credential, setting, or external state changed.

## 2026-12-05 — A501: refresh the saved All-repositories grant against live owner linkage

At 07:12 JST, the ordinary ChatGPT GPU Control MCP returned
`configured=true`, `setup_configured=true`, `connected=false` from
`github_connection_status`; `github_repositories` returned
`GITHUB_CONNECTION_REQUIRED` with an empty list. A fresh capability read also
reports owner-selected training blocked by that connection, and the deployed
catalog still exposes the disabled legacy Colab route. The App's All
repositories installation grant is already saved (direct GitHub UI observation
at 06:59 JST; the owner reaffirmed the save). Installation scope and the
owner-bound OAuth callback are separate states. No new connection URL was
created, and the owner does not need to repeat the All-repositories selection.

The isolated worktree is at PR #74 head
`6885883624f05b3dabfd0c4bc6e7f917ccc668e7`, matching the remote PR branch;
`main` remains at `7c4ea0b0649c8b87ab0b92b6dc5eb528f84726cb`. The PR remains
open and unmerged. All four exact-head pull-request workflows completed with
success (`CI`, `Project bridge tests`, `GPU Control provider and Gateway
contracts`, and `Publish Runpod canary image`); the GitHub review list is empty.
The candidate's all-repository callback path therefore remains source-only; the
live MCP's selected-only wording and disconnected state are release drift, not
proof that the owner's saved installation scope failed.

No provider health, prepare, submit, or GPU execution was called. No secret
value, credential, installation permission, budget, admission, Site setting,
or deployment was changed. The read-only capability tool warns that its Modal
control-function request may incur a separate fee; the response provides no
amount. A324 identity-header provenance, required PR review/release, migration
state, owner OAuth linkage, and deployed-version reconciliation remain open.

## 2026-12-05 — A496: bind training submit confirmation to transport

An independent partial Security Review of PR #74 found that the owner-bound
training submit path treated every authenticated MCP `training_submit` call as
the human's exact-plan confirmation. The public OAuth client registration does
not establish that generic clients present or enforce a native destructive
approval screen. Owner and plan binding limited the target but did not prove
the approval surface.

The training boundary now receives the authenticated principal's
`auth_method`. Only the ChatGPT Sites identity-header transport may create the
native one-use authorization. Generic MCP OAuth submits return an exact-plan
Site authorization URL and stop before provider dispatch; after the owner
confirms that URL, the same plan can proceed. The persisted source string is
preserved for the existing D1 contract. The tool description, function names,
and authorization guide now describe this split explicitly.

Validation: the focused authorization, submit integration, and MCP tool
contract tests pass (9/9); the full Sites Worker suite passes (350/350).
The integration test confirms generic OAuth creates no authorization row and
sends no provider request. No compute, credentials, budget, admission, Site
environment, deployment, or GitHub settings were changed. This remains
source-only; production Sites is still Version 95 and GitHub owner connection
still reports `connected=false`.

## 2026-12-05 — A497: distinguish GitHub Connector installation from GPU Control OAuth

The GitHub MCP reports two `ChatGPT Codex Connector` installations with
`repository_selection=all`. That is a different GitHub App from GPU Control's
`gpu-control-github-read-access` App. The owner-scoped GPU Control MCP still
reports `configured=true`, `setup_configured=true`, `connected=false`, and an
empty repository list (`GITHUB_CONNECTION_REQUIRED`). Its connection-start
response asks for selected repositories and Contents/Metadata read access.
Therefore the saved all-repository setting on the connector App does not
complete GPU Control's owner OAuth or prove all-repository access for its App.

No GitHub settings, provider credentials, budgets, admissions, experiments,
Site variables, or deployment were changed. The current production connection
link is selected-repository-only and does not meet the all-repository goal;
the candidate source supports the separate all-or-selected installation
contract but remains unreleased. The Sites identity-header provenance gate
A324 also remains open.

The A496 follow-up moved private-source token issuance and re-reading behind
exact owner authorization. Focused authorization tests pass 9/9, the full Sites
suite passes 350/350, and `git diff --check` passes. Independent follow-up
review is still pending; no release claim is made.

## 2026-12-05 — A498: publish the authorization-boundary batch to PR #74

Pushed commit `c62159bad10ab06337d662b68d3f3b08206670f9` to the existing PR #74
branch after confirming the remote had not advanced. The exact-head GitHub
workflows `CI`, `Project bridge tests`, `GPU Control provider and Gateway
contracts`, and `Publish Runpod canary image` all completed successfully. The
RunPod image workflow used its pull-request path (`push: false`); publishing
to GHCR is restricted to a manual run on `main`. The PR remains open and
unmerged, and the GitHub review list is empty. Repository policy requires an
independent security review before release. No merge, production deployment,
credential change, or provider execution occurred.

## 2026-12-05 — A499: verify the GPU Control installation scope and review the authorization fix

GitHub settings for the actual **GPU Control GitHub Read Access** App show it
installed for `@Unjuno`, **All repositories** selected, Save disabled, and
read-only code/metadata permissions. This confirms the owner's installation
scope is already saved; the earlier interim note that this App-specific scope
could not be verified is superseded by this direct UI observation. The
separate ChatGPT Codex Connector installations are not the basis for this
finding.

GPU Control's owner-scoped MCP still reports `connected=false`, and repository
listing returns `GITHUB_CONNECTION_REQUIRED`. The live production
connection-start response still describes a selected-only flow, while the
PR #74 source supports the existing-installation update callback and
all-repository scope. Do not restart installation or narrow the existing
grant: the verified blocker is owner OAuth linkage through the stale deployed
connection flow, not the All-repositories setting. No permission, installation,
credential, Site setting, provider resource, or execution state was changed.

The independent follow-up review of PR #74 head
`3d823e655c8e083a54cd3926890536589e00164b` confirmed that private GitHub token
issuance and source re-reading occur only after exact owner authorization, and
found no new bypass in the changed path. The remaining `chatgpt_sites` trust
depends on `oai-authenticated-user-id` provenance, which remains UNKNOWN under
A324. The reviewer also identified an OAuth usability gap: prepare/status do
not surface the Site authorization URL until the first submit safely blocks;
this is tracked as A500. The review was read-only and ran no tests.

# 2026-12-05 — A500: surface OAuth plan authorization before submit

Following the independent review's UX finding, `auth_method` now flows through
the training prepare/status projection. Only the ChatGPT Sites transport can
advertise the native submit-confirmation path; generic OAuth gets the bound
Site `authorization_url` during prepare/status and does not see
`training_submit` until that same owner's exact-plan authorization is stored.
After confirmation, refreshing the same run exposes submit. No D1 field,
second approval step, or new lifecycle tool was added. ADR 0339 records the
decision.

Focused authorization, MCP contract, and plan-state tests pass (10/10).
Full Sites CI, root architecture contract tests, and independent review of this
follow-up are still pending. The implementation is local to the PR worktree;
no provider call, credential, setting, deployment, or repository access scope
was changed.

## 2026-12-05 — A500 follow-up: validate and independently review the transport-aware authorization UX

The focused authorization/MCP-contract/plan-state tests passed 10/10, the full
Sites Worker suite passed 350/350, and the root architecture documentation
contracts passed 6/6. An independent read-only review found no new
authorization bypass or disclosure: `auth_method` reaches the plan projections,
generic OAuth cannot advertise submit before Site confirmation, and submit
still independently enforces exact owner/plan authorization. The ChatGPT Sites
native confirmation path is preserved.

A324 remains open: the hosting boundary's protection of
`oai-authenticated-user-id` is still unverified. No provider, credential,
installation, budget, admission, or production state was changed.

# 2026-12-03 — A449: refresh live GitHub source-access and execution readiness

Re-read the connected GPU Control MCP's GitHub connection status,
`github_repositories`, and `experiment_capabilities` at 2026-12-03 04:13 UTC.
The deployed GitHub App remains unconfigured/disconnected, and the repository
list is empty. The live MCP description still says only explicitly selected
repositories, while PR #84 source supports installing the App for all current
and future public/private repositories within each connected personal account
or organization. Thus the user's desired access is not active in ChatGPT yet.

The same capabilities response says owner-selected training is blocked by
`GITHUB_APP_NOT_CONFIGURED`, its site profile is absent, `ready_to_prepare` is
false, and admission is disabled; the fixed Modal GPU workload is disabled.
The top-level Modal budget projection reports ready ($30 monthly, $1 per run,
zero reserved) while the nested owner-training projection reports unavailable.
No connection attempt, environment read, provider health probe, experiment,
credential action, or deployment occurred. The capabilities call did return
Modal adapter readiness and may incur the separate control-function cost
warned by the tool description; the result does not reveal whether a charge
was recorded.

Updated `docs/STATUS.md` with the current evidence and retained historical
training-list observations separately. Source support, Site configuration,
owner installation consent, profile/admission, and actual run readiness remain
distinct release gates.

# 2026-12-03 — A448: repair historical reservation leaks on repeated RunPod cancellation

The A447 independent review found that replaying cancellation on an already
confirmed prepared tombstone returned before the reservation cleanup helper.
Extended the fix so an idempotent repeat also removes any stale owner/run-bound
RunPod reservation on confirmed terminal records. A follow-up review caught
that a generic terminal fast path could downgrade known job/cancellation
evidence; the shortcut is now limited to pre-allocation cancellation codes,
while provider-backed terminal runs keep using their existing synchronization
projection. Regression cases cover both an old no-job tombstone reservation
and a provider-backed cancellation while preserving resource evidence.

Validation: the RunPod lifecycle and local cancellation integration suites pass
(24 tests); full Sites `npm test` passes (19 architecture/script tests and
322 Worker tests); `git diff --check` passes. No provider resource, production
state, GitHub permission, or deployment changed. Independent review covered
A447's atomic batch and both A448 review findings were addressed. Independent
review of c78ff365 found no further issue in the corrected provider-backed
replay path; review did not run tests or inspect live state.

# 2026-12-03 — A447: release RunPod budget reservations in the cancellation transaction

Independent review of PR #74's lifecycle foundation found a cancellation race:
RunPod submission reserves monthly budget before transitioning the plan and
creating the run, while the submit continuation released the reservation only
after it observed cancellation. If that continuation was interrupted, a
confirmed cancelled run could leave the reservation consuming capacity.

Added one owner/run/state-guarded reservation-delete statement to the same D1
batch as both prepared-plan tombstone cancellation and queued-run cancellation.
The existing cleanup function now shares that statement builder. Extended the
RunPod lifecycle regression cases to assert the reservation is already gone
inside the cancellation callback, before submit can resume.

Validation: RunPod lifecycle and local cancellation integration tests pass
(23 tests); full Sites `npm test` passes (19 architecture/script tests and
321 Worker tests); Worker graph remains acyclic at 109 runtime modules.
No provider resource, production state, GitHub permission, or deployment was
changed. This fix is on PR #84 source and must pass exact-head CI after push.

# 2026-12-03 — A446: map the release-critical PR stack and review boundary

Rechecked the open PR stack before treating the all-repository source support
as releasable. PR #84 (`176fb372`) is Draft and based on PR #81; #81 is Draft
and based on #72; #72 is based on PR #80; PRs #80 through #75 form the refactor
stack and #74 is its first PR against `main`. All reported checks pass for the
current heads of #74–#81 and #84. PR #74 remains Draft with GitHub
`reviewDecision=REVIEW_REQUIRED`; the remaining stack PRs checked here do not
report a review decision. This is a real release-chain dependency, not a code
or test failure. No PR was promoted, merged, or deployed.

An independent read-only reviewer examined the exact A444 code range
`00d6f159..fc4f8db5` and found no actionable security findings; its coverage
did not include tests or external services. The dedicated Codex Security diff
scan could not initialize because it rejected the isolated worktree as lacking
a resolvable HEAD, even though Git confirms this is a non-bare worktree at
`176fb372`. No scan was created and no security-scan pass is claimed.

Validation: live GitHub PR metadata and exact-head checks for #74–#84 in the
stack; local worktree/HEAD verification. No Site or provider mutation.

# 2026-12-03 — A445: refresh the architecture graph after permission-policy ownership

Measured PR #84 source `fc4f8db55848038523a61a4024fdacabe3961382` after A444.
The reusable Python core remains 55 modules/216 edges and Gateway 77/229; the
Sites Worker remains 109 reachable modules and now has 414 static import edges
(two new consumers import the existing GitHub configuration owner). All graphs
remain acyclic. Updated the architecture map and GitHub App module line count;
this records source structure only, not a hosted release.

Validation: Python AST graph and cycle checks, Worker graph/reachability guard,
and `git diff --check`.

# 2026-12-03 — A444: centralize GitHub App repository permissions

Moved the exact `contents: read` and `metadata: read` App permission map and
user-facing summary to `github_app_configuration.js`. Installation verification,
repository-scoped/list token minting, connection-start output, and the MCP tool
description now consume that owner. The setup-ownership test prevents runtime
consumers from reintroducing inline permission copies and checks the setup
guide's stated permission scope. Added ADR 0245. All-repository installation
coverage and exact-repository source tokens are unchanged.

Validation: focused GitHub App connection/MCP/architecture tests (22 passed),
full Sites Worker and script suite (340 passed), Worker architecture guard
(109 reachable modules, acyclic), and `git diff --check`. No live GitHub API,
provider, or Site setting was changed.

# 2026-12-03 — A443: recheck all-repository GitHub access and execution readiness

At 03:47 UTC, called the live owner-scoped `experiment_capabilities`,
`github_connection_status`, and `github_repositories` MCP tools. The GitHub App
is still unconfigured and disconnected, and the repository list is empty.
Owner-selected training is not ready to prepare: its GitHub App connection and
site runtime profile are absent, and owner-training admission is disabled. The
fixed Modal GPU workload is also disabled. The connected MCP catalog still
describes repositories as explicitly selected, unlike PR #84's source contract.
This confirms that granting all repositories is not currently possible through
GPU Control and, after configuration, would grant source reading only; it does
not by itself enable arbitrary code execution. The ChatGPT GitHub connector is
separate from the GPU Control GitHub App. No credentials, provider state, site
settings, or compute resources were changed.

Candidate verification at PR #84 head `3656ce921653dc24ea64564ee764ae0072517978`:
the focused GitHub repository access and owner-selected source integration
tests pass (7/7). GitHub reports the PR open and Draft with all nine checks
successful. These prove the candidate source path, not hosted release or live
App configuration.

Validation: focused Node integration tests and live read-only MCP calls.

# 2026-12-03 — A442: refresh the exact PR #84 architecture graph

Measured the runtime graph at candidate head
`d8ce4cf2815fcb40fb3e54ce33ee3ad10274e979`. The reusable Python core has 55
modules/216 explicit import edges, Gateway 77/229, and the Sites Worker 109
reachable runtime modules/412 static import edges. All three are acyclic under
their repository-owned graph guards. Counts match the prior map snapshot;
A440 changed state vocabulary ownership but added no module dependency, and
A441 was documentation-only. Updated the map and A442 task evidence. This is a
source measurement, not evidence of deployed runtime state.

Validation: exact-source AST graph measurement, Worker graph discovery/acyclic
and reachability guard, and `git diff --check`.

# 2026-12-03 — A441: refresh source and hosted GitHub readiness

At 03:36 UTC, re-read the owner-scoped production Sites GitHub connection,
repository listing, and experiment capabilities. The App remains
`GITHUB_APP_NOT_CONFIGURED` (`configured=false`, `connected=false`), the
repository list is empty, and owner-selected training is not ready to prepare.
The live MCP catalog still says only explicitly selected repositories are
available, while PR #84 source and its MCP contract support all-repository
installations. Updated `docs/STATUS.md` to preserve this source/release
mismatch and remove a stale assertion that exact-head PR checks are currently
green; GitHub remains the authority for those mutable checks. No credentials,
Site settings, provider state, or compute resources were changed. Added A441 to
the backlog. The all-repository feature remains source-only.

Validation: `tests/test_project_status_contract.py` and `git diff --check`.

# 2026-12-03 — A440: distinguish provider-adapter run states from projections

The Sites persistence boundary used the broad public run-state list for
provider-adapter responses. That was too permissive for plan/public projection
states such as `prepared` and `expired`, but changing it directly to raw
provider-observation states was too strict: submit and adapter-recovery
responses legitimately use `queued` and `uncertain`. The correct interface is
a separate generated adapter-run vocabulary: `queued`, `uncertain`, plus the
provider-observation states. Sites now validates against that list through
`persistProviderAdapterRunResponse`, retaining `PUBLIC_RUN_STATES` only for
legacy public-state envelopes. The generator enforces the precise union, and
Worker tests cover accepted adapter states, rejection of every public-only
state, and successful submit/recovery flows. Updated the architecture map,
added ADR 0244, and updated A10 evidence.

Validation: Modal provider-adapter tests, Worker observation-persistence tests,
the full Sites suite, generated contract freshness, and the Gateway
provider-runtime CI-equivalent suite pass. No provider was called; public run
state compatibility and persistence schema are unchanged.

# 2026-12-03 — A439: reject invalid provider observation result containers

The Modal adapter previously treated a scalar or array `observation.result` as
if no result had been provided, while the Sites Worker persistence boundary
could store those values. Both runtimes now enforce the existing structured
result contract: object, `null`, or omission. The Modal adapter returns the
generated `provider_observation_result_invalid` error for malformed containers;
the Worker rejects them before D1 persistence. Shared scalar and array vectors
exercise the same boundary in both runtimes. The large-result Worker case now
uses a large object so it continues to cover the distinct serialized-size
limit.

Added ADR 0243 and updated the A10 backlog evidence. No schema, valid provider
result, public MCP contract, or live provider state changed.

Validation: Modal provider-adapter tests (10 passed), Sites Worker persistence
tests (8 passed), generated error freshness check, full Sites suite (321 Worker
tests and 18 script/architecture tests passed), and Gateway provider-runtime
contract suite passed. No live provider was called.

# 2026-12-03 — A438: give Gateway artifact reads a focused contract owner

Moved the two Gateway MCP artifact-read tests from
`test_artifact_storage.py` to `test_artifact_read_contract.py`. The moved
assertions still cover owner-scoped lookup, bounded chunk assembly and
checksum, rejection for another owner, expiry, and unlisted artifacts. The
storage module now owns filesystem readiness, content-addressed storage,
pruning, and pruning cadence without importing the Gateway API invocation,
run model, or Worker test setup. Registered the new focused module once in
`gateway/tests/ci/api-contracts.txt`; added ADR 0242 and updated the A8 task
pool evidence. No runtime code or public contract changed.

Validation: focused artifact and manifest-ownership tests passed (14 passed).
The complete Gateway API-contract manifest passed (519 passed, 1 skipped).
The existing assertions were reviewed side by side after the move, and
`git diff --check` passes. The source/release boundary is unchanged.

# 2026-12-03 — A437: refresh all-repository GitHub access readiness

After the owner clarified that every personal repository, including private
ones, should be available, re-read the live GPU Control `github_connection_status`,
`experiment_capabilities`, and `github_repositories` tools. At 02:59 UTC,
connection status still reported `GITHUB_APP_NOT_CONFIGURED` with
`configured=false` and `connected=false`; repository listing returned an empty
set. Capabilities likewise reported the custom-source route not ready because
the GitHub App is unconfigured. The source in PR #84 already supports
all-repository installations for each personal account or organization,
intersects that scope with the linked user's current access, and mints
read-only tokens scoped to one exact repository. It does not grant write
permissions or enable arbitrary code execution.

The current connected MCP catalog still describes repository access as
explicit-selection-only, while PR #84 source describes all-repository support.
This is a source/release contract mismatch; do not infer that the source
feature is live. A prior redacted Sites environment inventory (revision 69,
last updated 2026-11-28) lacked the seven GitHub App runtime keys. No
credentials, environment values, App installation settings, provider settings,
or compute resources were displayed or changed. The authorization/installation
flow cannot proceed until the Site administrator configures and releases the
GPU Control GitHub App; then the owner can install it with **All repositories**
and complete linked-user authorization.

Validation: `tests/test_project_status_contract.py` checks the status document's
source/release boundary; `git diff --check` passes. This read-only refresh does
not prove current migration state, GitHub App permission settings, or access to
any private repository.

# 2026-12-03 — A436: give Gateway configuration validation a focused test owner

Moved the seven hosted, environment and provider-credential Settings tests
from `test_service.py` into `test_service_configuration.py`. Their assertions
and fixtures are unchanged; the lifecycle service test module no longer imports
`Settings`, and its unused `Decimal` import was removed. Added the focused
module exactly once to `gateway/tests/ci/api-contracts.txt`; the Gateway CI
workflow already runs this manifest, so no separate or duplicate workflow
entry was added. No runtime code or public contract changed.

Validation: the complete Gateway API-contract manifest passes (519 passed,
1 skipped); focused service/configuration and manifest tests pass (45 passed).
Independent review found no assertion or CI-scope issue. `git diff --check`
passes.

# 2026-12-03 — A435: give the shared filesystem-measurement contract a domain test owner

Moved `test_artifact_capacity_consumers_share_filesystem_measurement_owner`
from the broad `test_configuration_ownership.py` module into the focused
`test_artifact_filesystem_ownership.py` module. The cross-consumer assertion
still proves that both the Gateway artifact path and deployment capacity
monitor call the shared filesystem owner and do not duplicate `statvfs`.
Registered the focused module exactly once in
`gateway/tests/ci/api-contracts.txt`, adjacent to artifact tests, and removed
the now-unused deploy-root constant from the Settings test module. No runtime
code or public contract changed.

Validation: the Gateway API-contract manifest suite passes; the manifest
ownership test passes. Independent review found no behavior or CI-scope issue.
`git diff --check` passes.

# 2026-12-03 — A434: reconcile the Sites identity skill with the public header contract

The installed Sites plugin's `identity-and-secrets.md` guidance states that
signed-in visitors receive `oai-authenticated-user-id` and that the ID is
stable within one Site. The public Sites data-and-connections page currently
documents forwarding `oai-authenticated-user-email` and
`oai-authenticated-user-full-name`, but not the ID header. The skill confirms
the expected identity contract but neither source specifies whether a
client-supplied ID header is stripped or overwritten at the hosting boundary.

Updated the current status and A324 evidence to reflect both sources without
claiming spoof resistance. A324 remains open pending an explicit integrity
guarantee or an authenticated non-owner spoof test. No source/auth code,
identity setting, secret, production configuration, or provider state changed.
`git diff --check` passes.

# 2026-12-03 — A433: refresh live GitHub source readiness after connector-scope check

At 02:32 UTC, the deployed Sites MCP's owner-scoped
`github_connection_status` still returned `GITHUB_APP_NOT_CONFIGURED`, with
`configured=false` and `connected=false`. `github_repositories` returned the
same blocker and an empty repository list. These results confirm that the
separate ChatGPT GitHub connector installation does not configure the GPU
Control Site's GitHub App. The earlier redacted Site-environment inventory
also remains relevant; no setting value was inspected.

Refreshed `docs/STATUS.md` and the backlog with this current product-path
evidence. No OAuth flow, GitHub App permission, Site environment setting,
secret, repository grant, migration, deployment, or compute state was changed.
`git diff --check` passes.

# 2026-12-03 — A432: distinguish ChatGPT GitHub connector scope from GPU Control App readiness

Read GitHub MCP's accessible-installation inventory. It returned the
`chatgpt-codex-connector` installation for Unjuno with
`repository_selection=all`. This is the ChatGPT GitHub connector's installation
and does not configure GPU Control's separate GitHub App. The deployed Sites
MCP still reports `GITHUB_APP_NOT_CONFIGURED` from the existing 01:52 UTC
readback; no newer product-App status was inferred from the connector result.

Updated the compact status snapshot to prevent treating a broad ChatGPT
connector grant as GPU Control's repository source authorization. This is
documentation/evidence only: no GitHub App permission, Site setting, secret,
OAuth installation, repository grant, migration, deployment, or compute state
was changed. `git diff --check` passes.

# 2026-12-03 — A431: refresh the existing Modal run projection without provider calls

At 02:23 UTC, the authenticated production Sites MCP `training_list` returned
three registrations (one `can_prepare=true`) and four existing runs, each still
persisted as `dispatching` with `cleanup_state=unknown`. This tool read the
owner's stored ledger; it did not synchronize with Modal. No individual
`training_status`, reconciliation, cancellation, provider resource operation,
or new experiment was performed. A326 remains open because this projection
cannot prove current Modal resource state or cleanup.

# 2026-12-03 — A430: refresh architecture evidence after setup-guidance ownership

Measured the exact A429 source commit `8c22cda86527f6c60947994cd3c1de8d109aa282`:
Python core remains 55/216, Gateway 77/229, and Sites Worker 109/412; all
graphs are acyclic. The setup-guide ownership change removes one Worker import
edge without adding a runtime module. Updated the current map source stamp and
GitHub configuration/connection sizes (38/126 lines). The product source and
hosted release boundary remain separate.

Validation: Python package-boundary graph tests, the Sites Worker graph guard,
and the full Sites suite pass on A429; `wc -l` confirms the named module sizes.
No runtime configuration or deployment changed.

# 2026-12-03 — A429: keep GitHub setup guidance in configuration ownership

Moved `GITHUB_APP_SETUP_GUIDE_URL` from `github_app_connection.js` into
`github_app_configuration.js`. Both GitHub connection tools and owner-training
capabilities now import the shared configuration constant directly; capability
projection no longer depends on connection orchestration. Added a structural
guard and ADR 0241. Public URL and MCP response behavior are unchanged. The
Worker graph remains acyclic at 109 runtime modules/412 static import edges.

Validation: the complete Sites suite passes (18 architecture/script tests and
321 Worker tests); `git diff --check` passes. No external configuration,
provider, deployment, or source-access grant changed.

# 2026-12-03 — A428: reconcile all-repository source access with live Site configuration

At 01:52 UTC, the authenticated production Sites MCP returned
`GITHUB_APP_NOT_CONFIGURED` from both GitHub connection status and repository
listing; the list is empty. A redacted Sites environment inventory for project
`appgprj_6af482670c2081919ffe27a6faa0f746` is revision 69 (last updated
2026-11-28) and contains none of the seven required `GITHUB_APP_*` settings.
Only setting names and presence were inspected; values were not emitted or
changed. Therefore the PR #84 source supports all-repository installation
coverage for public/private source access, but production currently grants no
GitHub source access. Once configured, installation coverage and linked-user
access are checked, and each source token remains read-only and scoped to one
repository. This does not grant GitHub writes or authorize code execution.

At exact PR #84 head `1aa985706b6686b6195d20defe39bdb8789aea67`, all three
GitHub Actions workflows passed (CI 47014972201, provider/Gateway contracts
47014972018, Project bridge 47014971970). This is source/CI evidence; no Site
configuration, deployment, migration, provider, or repository grant changed.

# 2026-12-03 — A427: refresh the architecture map after the connection-store refactor

Remeasured the exact PR #84 product source `3ff9c765ff6d464728d14ad261454cd3b1c06b85`:
Python core remains 55/216, Gateway 77/229, and Sites Worker 109/413; all
graphs are acyclic. A426 changes the boundary inside existing Worker modules,
so module and edge totals stay fixed. Refreshed the map's GitHub connection and
store hotspot sizes (129 and 139 lines) and identified the store as owner of
OAuth completion persistence, conflict classification, and disconnect cleanup.
Kept the stable product-code SHA distinct from candidate source measurements.

Validation: Python package-boundary graph tests and the Sites Worker graph
guard pass; `wc -l` matches the named hotspot counts; `git diff --check`
passes. This is source architecture evidence, not hosted-state evidence.

# 2026-12-03 — A426: give GitHub connection persistence one store operation

Moved the complete owner installation OAuth write from
`github_app_connection.js` into `persistGithubInstallationOAuthCompletion()`
in `github_app_installation_store.js`. The store now owns the atomic one-use
capacity claim, identity-token persistence, installation upsert, and
classification of linked-installation, identity-relink, capacity, and replay
conflicts. The connection orchestrator retains GitHub API verification,
selected-repository authorization, and token sealing, then calls one persistence
operation. Moved disconnect deletion and encrypted-token erasure to a
store-owned operation too. This keeps remote I/O and cryptography out of the
D1 store while removing installation/identity table SQL from the OAuth
coordinator. ADR 0240 records the boundary.

Extended the overlapping-callback regression to assert the rejected second
installation leaves its setup state unconsumed, writes no completion nonce,
and creates no partial identity. Added a structural test that guards the
connection/store persistence boundary. The complete Sites suite passes: 321
Worker tests and 17 architecture/script tests; the Worker graph remains
acyclic at 109 runtime modules. No migration, live GitHub App, provider, credential,
deployment, or experiment changed.

# 2026-12-03 — A425: keep the architecture map to one current snapshot

The architecture map repeated several historical PR #81 and PR #84 graph
snapshots in its current-state paragraph, despite directing readers to this
append-only log for historical deltas. Replaced that chronology with the exact
PR #84 product-source measurement at `7ab3deac`: Python core 55/216, Gateway
77/229, and Sites Worker 109/413, all acyclic. Updated GitHub App hotspot
counts after A423 (`github_app_connection.js` 177 lines and
`github_app_installation_store.js` 63 lines). This removes competing notions
of the current architecture snapshot while preserving historical evidence in
the progress log. Preserved the separate stable product-code source reference
from `docs/STATUS.md`, as required by the source-snapshot contract. No runtime
code or deployment changed.

Validation: the reusable-core and Gateway graph tests pass; the Sites Worker
graph guard reports 109 runtime modules and is acyclic; hotspot counts were
measured with `wc -l`; and `git diff --check` passes. Graph counts are source
evidence only and do not establish the deployed Site state. The first exact
PR CI run caught the map's separate stable product-source reference being
omitted; retained that marker alongside the candidate graph SHA and reran the
source-map contract successfully.

# 2026-12-03 — A424: refresh owner-scoped GitHub and training readiness

At 2026-12-03 01:33 UTC, the authenticated production Sites MCP returned
`GITHUB_APP_NOT_CONFIGURED` for both GitHub connection status and repository
listing; the list was empty. The owner-scoped `training_list` returned three
registrations (one `can_prepare=true`) and four MAP-44M Modal runs still
projected as `dispatching / cleanup_state=unknown`. This refresh did not call
individual `training_status`, because that path can synchronize with a billed
Modal control function. No provider state, resource, admission, credential,
migration, or deployment was changed. A326 remains open because this listing
does not establish provider-side terminal state or cleanup. Updated
`docs/STATUS.md` and the task pool. This is production evidence, not proof that
the PR #84 source candidate is deployed.

# 2026-12-03 — A423: enforce installation capacity at OAuth completion

Reviewing the all-repository multi-install flow found that the existing
20-installation check ran only when a setup link was created. Two pending
callbacks could both pass that preflight, complete sequentially at the D1
boundary, and leave the owner with 21 installations; the bounded installation
read would then fail closed. Added an atomic owner-capacity predicate to the
one-use OAuth completion claim in the installation-store owner. A reconnect of
an already-owned installation remains allowed at capacity. Failed new
installations return the existing `GITHUB_INSTALLATION_LIMIT_REACHED` error
without consuming their completion state or changing owner identity. No
migration was needed. ADR 0239 records this extension to ADR 0232.

Validation: the new regression first failed before the fix, demonstrating the
20-to-21 overrun, then passed after the atomic claim. Focused GitHub connection,
repository-access, and user-installation suites pass (30 tests); full Sites
tests pass (321); the Worker graph is acyclic across 109 modules; migration
replay passes; and `git diff --check` passes. No live GitHub App, repo grant,
provider, credential, deployment, or experiment was changed.

# 2026-12-03 — A422: refresh architecture evidence after Gateway test reorganization

Remeasured the reusable Python core, Gateway, and Sites Worker runtime graphs
against PR #84 product source `0e103835`. The graphs remain acyclic at 55
modules/216 edges, 77/229, and 109/413 respectively; A419–A421 only changed
Gateway tests and documentation, so no runtime graph delta was expected. The
Gateway Settings ownership module is now 288 lines, with 169 lines for the
deployment-template suite, 87 for workload registry/scope contracts, 100 for
process-environment contracts, and 180 in shared environment test support.
Updated the architecture map to the measured source and current test ownership.

Validation: repository-owned Python graph tests and the Sites Worker graph
guard pass. These measurements describe source only, not the deployed Site.
At 2026-12-03 00:57 UTC, owner-scoped live reads of
`github_connection_status` and `github_repositories` still return
`GITHUB_APP_NOT_CONFIGURED` and an empty list. This confirms All repositories
support remains candidate-only; no Site configuration or grant was changed.
No provider state, credentials, migration, deployment, or compute changed.

# 2026-12-03 — A421: separate deployment environment ownership contracts

Moved deployment-template inventory, secret-placeholder parsing, and template
coverage/redaction assertions out of the broad Settings ownership test into
`test_deployment_environment_ownership.py`. The Settings module retains the
runtime environment parser, validation ordering, authorization fail-closed,
and list-normalization contracts. Added the extracted test module to Gateway
API contract CI, recorded ADR 0238, and updated the architecture map and task
pool. The shared Settings environment-name AST query now has one owner in the
existing test-support module. This is a test-only boundary cleanup; deployment
files and runtime configuration behavior did not change.

Validation: focused Settings, deployment-template, process-environment,
workload-registry, and suite-manifest tests pass. The exact manifest-driven
Gateway API suite passes (519 passed, 1 skipped). Test-name inventory confirms
that all 25 prior test functions remain exactly once. The first exact push
(`beb05df6`) exposed a documentation-contract failure in the Python matrix:
the status summary stated mutable PR state directly. The status page was
corrected to delegate that state to GitHub, and the next exact head
(`6906fbd1`) passed all 9 checks. No credentials, providers, migrations,
deployment, or compute were changed.

# 2026-12-03 — A420: isolate process-environment ownership contracts

Moved the environment-owner inventory, imported-alias scanner checks, the
`Settings.from_env()` wrapper boundary, and scanner-shape cases into
`test_process_environment_ownership.py`. The AST scanner implementation remains
single-owned by `configuration_environment_test_support.py`; Settings and
deployment-template contracts were initially kept in
`test_configuration_ownership.py` and are split in A421.
Added the new module to Gateway API contract CI, recorded ADR 0237, and updated
the architecture map. The union of the prior two ownership modules and the
current three focused modules contains the same 25 test functions, with no
missing, duplicate, or additional tests.

Validation: focused ownership and manifest-contract tests pass. The exact
manifest-driven Gateway API suite passes (519 passed, 1 skipped), and
`git diff --check` passes. This is test organization only; runtime behavior,
provider state, credentials, migrations, deployment, and compute were not
changed.

# 2026-12-03 — A419: separate Gateway workload-registry ownership tests

Split the workload-model/registry owner, registry environment access, registry
source snapshot, local CPU policy path, and OAuth-scope ownership tests out of
the broad `test_configuration_ownership.py` module into
`test_workload_registry_ownership.py`. Moved the common AST process-environment
reader into `configuration_environment_test_support.py`, which both suites
import directly. Added the new test module to the Gateway API-contract
manifest, documented the test boundary in ADR 0236 and the architecture map,
and kept the full Gateway test-module assignment guard active. An AST inventory
confirms all 25 original tests remain present exactly once across the two
modules.

Validation: focused old/new modules and the suite-manifest architecture tests
pass. The exact manifest-driven Gateway API suite passes (519 passed, 1
skipped). `git diff --check` passes. This is test organization only; no
production code, providers, credentials, migrations, deployments, or live
compute changed.

# 2026-12-03 — A418: reconfirm the Modal list projection without provider calls

At 2026-12-03 00:21 UTC, read-only owner-scoped `training_list` still returns
the four existing MAP-44M Modal attempts as `dispatching` with
`cleanup_state=unknown`. This confirms the list projection remains unresolved;
it does not establish the provider-side run or resource state. Did not call
`training_status`, cancel, submit, reconcile, or inspect provider resources,
because individual status synchronization can invoke a separately billed
Modal control function. Updated the current status and A326 evidence. No run,
resource, credential, budget, admission, migration, or deployment changed.

# 2026-12-03 — A417: refresh exact-head checks and live GitHub readiness

At 2026-12-03 00:17 UTC, the owner-scoped Sites MCP still returns
`GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and `connected=false`. PR #84
remains open and Draft with no submitted reviews. Its exact current head has
all nine GitHub Actions checks successful. The status-document contract test
passes locally after removing a stale full commit hash from the PR summary
line; that documentation-only correction was pushed and the PR body now
describes the current CI and release boundary. Updated `docs/STATUS.md` to
separate source support from the unavailable live App configuration. No source
code, App setting, private-repository grant, secret, migration, deployment, or
compute state changed. The outstanding blocker remains the missing Site-side
GitHub App configuration and release, not a repository visibility setting.

# 2026-12-03 — A416: refresh all-repository GitHub readiness evidence

At 2026-12-03 00:06 UTC, the authenticated owner's read-only
`github_connection_status` returned `GITHUB_APP_NOT_CONFIGURED`,
`configured=false`, and `connected=false`. The source candidate supports
All repositories installation coverage with Contents/Metadata read and an
exact-repository token, but private source access is not live. No GitHub App,
Site setting, repository grant, secret, migration, or deployment changed.

PR #84 head `e108331b6ef722fe4f0b43acaf2df6570a241f81` passed all current
GitHub Actions checks, including Gateway API/PostgreSQL/provider-runtime suites.
The PR remains Draft without a review decision. An exact-range Codex Security
diff-scan setup recognized the worktree and revisions, but scan launch failed
with `Review changes requires a non-bare Git worktree with a resolvable HEAD`.
No scan was created; the latest PR diff therefore has no new security-review
result. Preserve this as an open review gate rather than treating it as a clean
scan.

# 2026-12-03 — A415: make Gateway CI test ownership explicit

Created one checked-in manifest for each routine Gateway CI suite and an
opt-in manifest with a reason for tests requiring disposable infrastructure or
an explicitly configured smoke image. Expanded routine coverage to include
previously unlisted in-process and PostgreSQL contracts. A structural test
now verifies that every `gateway/tests/test_*.py` module is assigned exactly
once to a routine suite or documented opt-in, and that CI expands all three
routine manifests directly into pytest commands. This removes the workflow's
hand-maintained test list as a second authority; it does not change runtime
behavior.

Verification: all 97 Gateway test modules are assigned once with no duplicate,
missing, or stale entries. The structural guard passes (3 tests); the exact
manifest-driven API suite passes (519 passed, 1 skipped); and the provider
runtime CI command passes (273 passed). Workflow YAML parses successfully.
The local environment has no dedicated PostgreSQL test URL, but the exact
manifest-driven PostgreSQL suite passed in PR #84 CI for head
`f3d246d8d232e288a897a8968cec9384267430ba`, alongside the provider-runtime job.
No provider work, hosted configuration, secrets, database migration, or
deployment was changed.

# 2026-12-03 — A414: separate Gateway HTTP route ownership tests
Moved six HTTP route composition assertions and their `_route_paths` helper
from `gateway/tests/test_configuration_ownership.py` into the focused
`gateway/tests/test_http_route_ownership.py`. Gateway configuration and
workload registry ownership tests remain in the original module. Added the
new module to Gateway API contract CI only; it is not part of the similarly
named Modal ownership suite. Preserved every moved assertion and changed no
runtime behavior. Updated ADR 0234, the architecture map, and the task pool.

Verification: the two Gateway modules pass together (37 tests), and
`git diff --check` passes. Independent security review found no security
findings; it caught the initially misplaced Modal workflow entry, which was
removed before final verification. No production settings, provider state,
database schema, or deployment changed.

# 2026-12-03 — A413: identify the missing production GitHub App configuration

The live owner-scoped `github_connection_status` at 2026-12-02 23:27 UTC still
returns `GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and `connected=false`.
Read the production Site environment inventory without outputting values:
revision 69 (last updated 2026-11-28) contains none of the seven GitHub App
variables required by the source contract: `GITHUB_APP_ID`,
`GITHUB_APP_SLUG`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_APP_CLIENT_ID`,
`GITHUB_APP_CLIENT_SECRET`, `GITHUB_APP_OAUTH_CALLBACK_URL`, and
`GITHUB_APP_TOKEN_ENCRYPTION_KEY`. Updated `docs/STATUS.md` and
`docs/CHATGPT_SETUP.md` to name the exact Site-side configuration and which
values must be secrets. No secret value was read into output or changed; no
account permission, migration, connection, deployment, or experiment was
modified. The user must complete GitHub App administration and Site secret
configuration before the App can be installed through MCP.

# 2026-12-03 — A412: align source-choice language with All repositories access

Updated A1 to define repository choice as an experiment-level decision over
the union of connected GitHub App installation coverage and the linked user's
current access. An **All repositories** installation removes per-repository
installation selection for current and future repositories in that account or
organization; each experiment still pins one immutable commit and must pass
the declared manifest, dependency-lock, runtime, provider, budget, and
admission checks. This makes clear that repository access is not a permanent
execution allowlist or authorization to run arbitrary code.

Refreshed `docs/STATUS.md` from the live owner-scoped
`github_connection_status` at 2026-12-02 23:23 UTC: the deployed MCP still
returns `GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and `connected=false`.
The PR #84 source candidate remains distinct from this deployed state. At
exact head `ac7d661420d1bef308bb03253dc109982484642c`, GitHub reports all nine
Actions checks passed; PR #84 remains Draft with no review decision. No
GitHub App installation, account permission, Site secret, migration, provider
setting, deployment, or experiment was changed.

# 2026-12-03 — A411: split GitHub repository-access tests by contract

Moved six repository-access acceptance cases out of the 643-line
`github_app_connection.test.js` into
`github_app_repository_access.integration.test.js`. The remaining connection
suite now owns setup/OAuth, installation API, and lifecycle cases; the new
suite owns exact-repository authorization, all-repository coverage, scoped
tokens, token refresh, and multi-installation access. Extracted their shared
test environment, migrated D1 fixture, fake response, and connection seeder
into `worker/test-support/github_app_test_support.js`. The nested test-support
module is outside the Worker graph root and is not packaged.

All assertions were retained. The two focused suites pass 19 tests together;
full Sites `npm test` passes 320 Worker tests and 16 architecture/script tests.
`npm run validate`, `npm run build`, and `git diff --check` pass. The Worker
runtime graph remains acyclic at 109 modules/413 static imports. No production
code, schema, OAuth or repository authorization behavior changed.

# 2026-12-03 — A410: centralize GitHub installation capacity reads

At source commit `f9975b76`, moved the setup-time installation `COUNT(*)`
query from `github_app_connection.js` into
`assertGithubInstallationCapacity()` in `github_app_installation_store.js`.
The connection lifecycle still owns creating the one-time setup state, while
the installation store now owns all capacity/read query policy. The Worker
architecture guard rejects a duplicate capacity query in connection
orchestration. Added a migrated-D1 test proving the existing 20-installation
bound returns `GITHUB_INSTALLATION_LIMIT_REACHED` before writing a setup
intent.

Validation: Sites `npm test` passes 320 Worker tests and 16 architecture/script
tests; `npm run validate`, `npm run build`, and `git diff --check` pass. The
Worker graph remains acyclic at 109 modules/413 static imports. The check is a
preflight usability bound, not an atomic quota for concurrent setup flows. No
schema, authorization semantics, credentials, grants, deployment, provider
resource, or experiment changed.

# 2026-12-03 — A409: refresh exact PR and live GitHub readiness evidence

At PR #84 head `6bb3c3e17dbaca0adef5f758a4e98d75b3b0d328`, all nine GitHub
Actions checks pass; the PR is still open and Draft. A read-only call to the
connected production MCP's `github_connection_status` returned
`GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and `connected=false`. This
confirms the source candidate's all-repository support is not an active
production grant. The status page now records the exact head, checks, and
current blocker.

The usable sequence remains: administrator configures the GitHub App in the
Sites deployment; the owner installs that App on each personal account or
organization with **All repositories**; the owner completes linked-user
authorization; and the candidate's required forward-only migration is
released. The App itself requests only Contents read and Metadata read, and
source requests receive a token for one exact repository. No GitHub settings,
App grants, credentials, migration, deployment, provider state, or experiment
were changed in this evidence refresh.

# 2026-12-03 — A408: separate GitHub App readiness and installation reads

At source commit `58754a19`, moved composed App/OAuth/token-vault readiness to
`github_app_configuration.js` and the bounded owner-scoped installation query
to `github_app_installation_store.js`. GitHub connection lifecycle and source
authorization now import those direct owners; MCP, GitHub tools, and owner
capabilities also import them directly. Removed an unused TTL export and
extended the architecture guard to require the intended dependency direction.
The Worker graph is acyclic with 109 reachable modules and 413 static imports.

The A408 changes preserve all-or-selected repository coverage, linked-user
access intersection, exact-repository read-only tokens, public contracts, and
database schema. No GitHub App setting, private-repository grant, secret,
provider, migration, deployment, or experiment changed. Production App
readiness remains an independent deployment configuration prerequisite.

Validation: Sites `npm test` passes 319 Worker tests and 16 architecture/script
tests; `npm run validate`, `npm run build`, and `git diff --check` pass. The
build packages all 109 Worker modules. This records source-candidate evidence,
not live GitHub access or deployment readiness.

# 2026-12-03 — A400: give the dedicated artifact-filesystem test fixture one owner

Added `gateway/tests/dedicated_filesystem_test_support.py` as the sole owner
for probe-directory creation and the test-only device override. Migrated the
experiment API fixture and four individual test modules to import it directly;
removed their previous helper copies. The local and PostgreSQL worker-crash
tests now import the same helper into their child processes instead of
embedding duplicate `Path.stat` wrappers. `test_test_module_contracts.py`
rejects duplicate fixture owners, and Gateway CI now runs
`test_artifact_storage.py` in the API-contract job. No production runtime code
or behavior changed.

Validation: the affected Gateway tests pass **35 tests** with **4 integration
cases skipped** because the prebuilt CPU smoke image and dedicated PostgreSQL
container are not configured. A separate child-process check confirmed the
test-support import path and that only the artifact root and probe directory
receive the simulated device. `git diff --check` passes. No provider,
credential, migration, deployment, or experiment state changed.

# 2026-12-03 — A401: route remaining filesystem simulations through one owner

Migrated the capacity monitor, local admission, and readiness test copies of
the dedicated-filesystem `Path.stat` simulation to
`dedicated_filesystem_test_support.py`. Generalized the shared helper to accept
the exact set of paths each test models, preserving root-only behavior where
appropriate and root-plus-probe behavior for readiness and worker processes.
Extended the AST/source contract guard to reject duplicate device-spoof
implementations. ADR 0227 records the boundary; no production code changed.

Validation: the focused Gateway set passes **56 tests** with **4 environment-
gated integration tests skipped** because the prebuilt CPU smoke image and
dedicated PostgreSQL container are unavailable. `git diff --check` passes.

# 2026-12-03 — A402: describe GitHub installation coverage accurately

The Sites MCP setup and repository-list descriptions already explain the
All-repository installation path, but the machine-readable owner-training
capability still said `authenticated_owner_selected_github_repositories`.
Changed it to `authenticated_owner_github_app_installation_coverage`; the
connected state remains the authority for the owner's actual installation
mode. This aligns the capability with all-or-selected installation support
without broadening access or changing token scope. ADR 0228 records the
contract. The live MCP deployment still needs its configured release before
ChatGPT clients receive the updated descriptions and capability value.

# 2026-12-03 — A407: separate GitHub connection from repository source access

At source commit `19453a42eb1c1a19f6a0a80e583bbbb49df0cf79`, moved linked-user
token refresh and identity revalidation, all-or-selected repository
authorization, bounded listing, and exact-repository token minting from
`github_app_connection.js` to `github_app_repository_access.js`. Migrated
MCP dispatch and GitHub tool callers plus integration-test imports. The
connection module retains installation setup/callback, status, persistence
reads and disconnect; the new access module depends on that installation view,
but connection orchestration never depends upward on source authorization.
The architecture check enforces this direction and requires the two direct
source-access call sites to import the new owner.

The connection module shrank from 370 to 232 lines; the cohesive source-access
module is 143 lines. No authorization predicate, token scope, MCP contract,
database schema, or live provider setting changed. Existing all-repository,
selected-repository and identity-rotation integration tests run through the
migrated module.

Validation: Sites `npm test` passes 319 Worker tests and 16 architecture/script
tests; `npm run validate`, `npm run build`, and `git diff --check` pass. The
Worker graph is acyclic with 107 reachable modules and 402 static imports.
No secrets, grants, migrations, deployments, or experiments changed.

# 2026-12-03 — A406: refresh the architecture map at exact PR #84 head

At pushed PR #84 source head `a8f0c716eecb5180a3accc1e4c096594fb4f4c9e`,
remeasured all runtime graphs: reusable Python core 55 modules/216 edges,
Gateway 77/229, and Sites Worker 106/396; all are acyclic. Compared with the
previous exact-head snapshot, A405 leaves the Worker module count unchanged
and adds four static import edges. Refreshed the current hotspot counts,
distinguished `training_tools.integration.test.js` from
`experiment_execution_tools.integration.test.js`, and corrected the
capabilities/public-status suite count. Python and Gateway runtime source are
unchanged by A405.

Verification: the Worker graph discovery reports 106 reachable modules; the
Python boundary graph builder reports 55/216 and 77/229. Exact-head GitHub
Actions for PR #84 head `a8f0c716` all pass (Sites Worker/D1, Python 3.11/3.12/
3.13, trusted reference container, Project bridge, Gateway, API, and PostgreSQL
contracts). This is structural evidence only; it does not establish deployed
behavior or live GitHub App readiness.

# 2026-12-03 — A405: separate GPU workload admission from budget policy

A read-only live `experiment_capabilities` response showed the Modal GPU route
disabled while the Modal `provider_budgets` item reported
`modal_gpu_admission_enabled=true`. These are independent facts: the latter is
the D1 workspace admission bit; route readiness also depends on an environment
kill switch and provider/profile configuration. The public shape was easy for
an agent to misread as a runnable GPU route.

Moved the environment and D1 gate projection to `modal_gpu_policy.js` and
removed its read and readiness semantics from `provider_budget_policy.js`.
Capabilities now names `machine_state.modal_gpu_workload_admission`, and
owner-selected capability/prepare/status/submit flows combine the separate
workload gate with monetary budget readiness. The atomic reservation SQL keeps
its D1 admission predicate to prevent a read-to-reservation race. Existing
`modal_gpu_admission_enabled` and
`owner_selected_training.provider_budget_admission_enabled` fields remain as
compatibility aliases for the D1 bit; tool guidance marks them as non-readiness
signals and directs agents to `providers[].enabled` and
`ready_to_prepare`.

Verification: full Sites `npm test` passes (319 Worker tests and 16
architecture/script tests); the Worker architecture check reports 106
reachable acyclic modules; `npm run build` packages all 106; and
`git diff --check` passes. No provider run, D1 mutation, production setting
change, or deployment occurred. This is source-only; production capability
behavior is unchanged until release.

# 2026-12-03 — A403: refresh architecture measurements at the exact PR head

At exact PR #84 head `0d86c0673c6c242a7c054a097f44e64b5e97453c`, reran the
repository-owned Sites graph guard and imported the Python package-boundary
graph builder. Counts remain: Python core 55 modules/216 edges, Gateway 77/229,
and Sites Worker 106/392; all graphs are acyclic. Refreshed the map's named
Sites, Python, Gateway, Modal, and test-suite line counts from this checkout.
The Sites tests pass 319 Worker and 16 architecture/script cases; Gateway
package-boundary tests pass (36 tests). These source measurements do not imply
that the candidate is deployed.

# 2026-12-03 — A404: refresh Modal run-list evidence without provider calls

Called only the owner-scoped read-only `training_list` MCP tool. It returned
four existing MAP-44M runs with persisted `dispatching` state and
`cleanup_state=unknown`, matching the unresolved list projection recorded in
A326. No `training_status` provider polling, cancellation, cleanup, new run,
or provider mutation was performed. The source candidate's shared persisted
projection is not deployed, so A326 remains open; this list response cannot
prove current Modal resource state or cleanup.

# 2026-12-03 — A399: reconfirm the production GitHub App blocker

Called only the owner-scoped, read-only production `github_connection_status`
tool after updating the all-repository candidate. It again returns
`status=blocked`, `GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and
`connected=false`. The live Site still cannot list private repositories or
authorize an all-repository installation. The source candidate and its
successful checks do not change that state. Updated `docs/STATUS.md`; no
credentials, permissions, migration, deployment, provider setting, or
experiment changed.

# 2026-12-03 — A398: refresh the map after direct GPU policy binding

Measured exact source head `5076888f`. The Sites Worker remains acyclic with
106 reachable runtime modules and 392 static import edges. `index.js` is 161
lines, `mcp_tool_dispatch.js` 29, and `experiment_tool_dispatch.js` 90. A397
removes forwarding exports without changing the graph size and makes the
composition root import `readModalGpuProviderEvidence` from its policy owner.
Updated the architecture map to name this boundary and retain earlier graph
measurements as dated evidence.

Validation: `worker-module-graph.mjs` reports 106 modules/392 imports;
`check-worker-architecture.mjs` passes; `git diff --check` passes. The
Sites tests/build for exact A397 source passed (319 Worker tests, 16
architecture/script tests, and 106 packaged modules). No runtime setting,
provider state, migration, or deployment changed.

# 2026-12-03 — A397: bind Modal GPU evidence at the composition root

Removed the unused forwarding-export path for `readModalGpuProviderEvidence`
through `experiment_tool_dispatch.js` and `mcp_tool_dispatch.js`. The Worker
entrypoint now imports the function from its policy owner and injects it under
that explicit name; lifecycle and prepare consumers use the same service
contract. The integration test imports the policy helper directly instead of
using the Worker entrypoint as a test facade. Extended the architecture guard
to enforce the owner import and prohibit the old re-exports. ADR 0225 records
the decision.

Validation: Sites `npm test` passes all 319 Worker tests and 16
architecture/script tests; the Worker graph is acyclic with 106 reachable
modules and 392 static imports; `npm run build` packages all 106 modules; and
`git diff --check` passes. No MCP wire behavior or provider state changed.

# 2026-12-03 — A396: independent Security Review of PR #84

An independent read-only Security Review examined the exact PR #84 code
candidate `d17be5e1c57cd9ed524942ba9f6f7f5606e77ba9` against
`codex/colab-retirement-four-provider`. It found no actionable security
issues. The review specifically checked the all-repository installation
boundary, the linked user's exact-repository authorization, short-lived
single-repository read-token scope, and the recent capability-owner changes.
The reviewer made no changes. This result is not a GitHub approval, protected
branch requirement, production GitHub App configuration, migration, or
deployment. It does not authorize private-repository or compute access in the
live Site.

# 2026-12-03 — A395: refresh the map at the post-A394 PR #84 source

Measured exact A394 source head `b811d17ee756b0ac3493c70c948ab04391c40062`.
The Worker graph remains acyclic with 106 reachable runtime modules and 392
static imports. Updated the map to distinguish fixed experiment argument
validation, training input normalization, generated MCP result constants,
result-envelope normalization, and MCP transport projection. The current
hotspot measurements include `index.js` at 162 lines and
`github_app_connection.js` at 370 lines. A394 removes unused forwarders
without changing the module count or public contracts.

Validation: the graph measurement reports 106 modules/392 edges;
`check-worker-architecture.mjs` passes; exact-head CI and Project bridge
workflows pass; and `git diff --check` passes. The Site remains source-only.

# 2026-12-03 — A394: remove internal Worker forwarding exports

Removed three internal Worker forwarding exports. The fixed experiment input
module no longer re-exports training argument normalization; its runtime
callers now import from `training_input_contract.js`. MCP contract tests read
schema constants from `mcp_result_contract.js`, and the result normalization
test imports from `mcp_result_envelope.js` rather than the MCP transport
projection wrapper. The architecture check now guards against reintroducing
these facades and verifies the direct owner imports.

Validation: Sites `npm test` passes all 319 Worker tests and 16
architecture/script tests; the Worker graph is acyclic with 106 modules and
392 imports; `npm run build` packages all 106 runtime modules; and
`git diff --check` passes. No public MCP behavior changed.

# 2026-12-03 — A393: refresh the map at the post-A392 PR #84 source

Measured the exact A392 source head `5ff396fcd420edf04a06bff6122eef9ddf58262d`.
The Worker remains acyclic at 106 reachable runtime modules; static import
edges are now 393 because the deleted GitHub re-export edges are replaced by
three direct dependencies from their actual callers. `github_app_connection.js`
is 370 lines after removing the helper re-export surface. Updated the
architecture map while retaining A391's preceding source measurement as dated
history. This is source architecture evidence only; it does not change the
release or GitHub App configuration state.

Validation: `worker-module-graph.mjs` reports 106 modules/393 edges;
`check-worker-architecture.mjs` confirms the graph is acyclic; the Sites build
packages 106 modules; and `git diff --check` passes. Full Sites test results
for A392 are recorded in the adjacent entry.

# 2026-12-03 — A392: keep GitHub App capabilities with their domain owners

Removed the lower-level helper re-exports from `github_app_connection.js`.
GitHub OAuth routes now import installation verification and token-vault
readiness from their owning modules; external MCP OAuth imports authenticated
GitHub identity reads from the user OAuth module; the focused connection test
imports JWT and Installation API helpers directly. Connection state,
multi-installation access resolution, and exact repository token selection
remain in the connection orchestrator. All-repository and selected-repository
authorization behavior is unchanged.

Extended the Worker architecture guard to reject a return of these re-exports
and require the current call sites to depend on the owning modules. No
permission grants, account settings, migrations, Site deployment, provider
settings, or experiments changed.

Validation: Sites `npm test` passes all 319 Worker tests and 16
architecture/script tests; `npm run build` packages all 106 reachable Worker
modules; `check-worker-architecture.mjs` confirms an acyclic 106-module graph;
the import graph has 393 static edges; and `git diff --check` passes. No
provider, account, external permission, migration, deployment, or experiment
state changed.

# 2026-12-03 — A391: refresh the architecture map at PR #84 head

Re-measured the exact PR #84 source head `6753054b1ffe513473dd0a34a3c57e7a9f7882f5`.
The Sites Worker graph is acyclic with 106 reachable modules and 392 import
edges, up from 105/387 at the preceding head `11446756f01972e6aad5a6bc2e740cd07d7472e5`;
the difference is A390's GitHub repository identity module and its five
imports. Rechecked the named Worker, Sites Modal, Python core, and Gateway
source/test line counts in the map. `src/gpu_control`, `gateway`, and the
Sites Modal runtime are unchanged from the PR #84 base, so their measured graph
and source facts remain valid. Updated the map's source stamps and cohesion
inventory; no module was moved or split based on size alone.

Validation: the Worker graph script reports 106 modules and 392 static
imports; the Worker architecture check passes; named `wc -l` measurements
match the map; and `git diff --check` passes. No runtime behavior, migration,
credential, provider, budget, admission, deployment, or experiment state
changed.

# 2026-12-03 — A390: give GitHub repository identity syntax one owner

Added `github_repository_identity.js` as the authority for GitHub owner-login,
repository-name, full-name, and exact metadata-path syntax. Migrated source
registration, exact user-access checks, OAuth request fencing, App installation
token minting, and App/user response validation. This removes five divergent
runtime copies, rejects invalid trailing-hyphen owner names, and permits valid
repository names containing `..` as a substring while still rejecting `.` and
`..` path segments. Operation-specific errors and exact one-repository,
read-only token scope remain unchanged. The Worker architecture guard now
requires each consumer to use the shared identity owner and rejects the
previous duplicated grammar fragments. ADR 0222 records the contract.

Validation: `npm test` passes all 16 architecture/script checks and 319 Worker
tests; the graph is acyclic with 106 reachable runtime modules and 392 static
imports. `npm run build` packages all 106 reachable modules, and
`git diff --check` passes. The first architecture-guard run exposed another
copy in GitHub OAuth identity validation; it was migrated to the same owner
before the passing run. No GitHub account/app permissions, migrations,
credentials, provider, budget, admission, deployment, or experiment state was
changed.

# 2026-12-02 — A359: confine Gateway process-environment access to its entry point

Strengthened the Gateway environment ownership test from a file-level check to
a method-level boundary for `config.py`. The guard now counts direct and
imported `environ`/`getenv` access forms, including function-local imports, and
requires the only one to remain inside `Settings.from_env()`;
`Settings.from_environment(mapping)` remains process-global-state-free. An
independent review exposed the local-import bypass and a related alias gap in
the per-setting owner scanner. Both scanners now recognize function-local
`os` aliases plus imported `environ`/`getenv` forms, including wildcard
imports, with regression fixtures for `getenv`, mapping `.get`, and
subscripting. Follow-up review confirmed those import forms are detected and
found no additional simple bypass. Reflection and dynamic imports remain
outside the guard's static scope. ADR 0198 records the constraint.

Validation: the focused configuration ownership suite and full Gateway suite
pass with the configured environment-dependent skips. Independent review is
complete; exact-head CI is pending this batch. No runtime behavior or provider
state changed.

# 2026-12-02 — A358: parse Gateway settings from an explicit environment snapshot

`Settings.from_env()` previously combined process-global `os.environ` access
with the full Gateway parse and validation path. Added
`Settings.from_environment(mapping)` as the deterministic parser and kept
`from_env()` as the existing process entry point delegating to it. Existing
consumers, defaults, validation, and error behavior remain in the same settings
owner. The environment ownership scanner now follows mapping aliases, and an
AST contract requires the parser to stay free of process-global reads. ADR 0197
records the boundary. Independent review found no blocking issue; it noted that
the alias scanner conservatively follows aliases across function scopes.

Validation: the focused configuration ownership, service, and provider-account
scope suites pass; the full Gateway test suite passes with its configured
environment-dependent skips. `git diff --check` passes. The first full-suite
attempt omitted the CI `PYTHONPATH` and failed to collect two compatibility
tests; rerunning with the documented CI import paths passed. No provider,
credential, budget, admission, deployment, or experiment state was accessed or
changed.

# 2026-12-02 — A357: refresh architecture evidence after Gateway extraction

Remeasured the current PR #81 product source `03eb82a8` instead of carrying
forward A347's older map stamp. The Python core graph is 54 modules/215 edges,
the Gateway graph is 69/195, and the reachable Sites Worker graph is 103/380.
Updated the map's source stamp and Gateway complexity inventory to include
`artifact_capacity_config.py` and `artifact_filesystem.py`; refreshed the
Gateway PostgreSQL test inventory from the current tree. No runtime or provider
behavior changed. A347 remains as historical evidence for its original source.

Validation: graph counts were recomputed with the repository's Python package
graph helper and Worker graph script; named source/test line counts were
rechecked with `wc -l`; `git diff --check` and architecture guards are run at
this source. No provider, credential, budget, admission, deployment, or
experiment state was accessed or changed.

# 2026-12-02 — A353: give candidate-receipt key ID normalization one owner

`Settings.validate()` and `Settings.candidate_receipt_signer()` duplicated the
ordered merge and duplicate removal of the legacy singular candidate-receipt
key ID and current tuple. Added one private Settings projection and migrated
both consumers. Existing order and compatibility semantics are preserved. A
test proves repeated IDs normalize once; an AST ownership guard rejects a
second field-specific `dict.fromkeys` implementation. ADR 0193 records the
boundary.

Validation: candidate-receipt and Gateway configuration-ownership tests pass;
the full Gateway suite and `git diff --check` pass. The AST guard verifies the
normalizer is defined once and both validation and provider-specific signer
selection consume it. No private key value, provider, budget, admission,
hosted configuration, deployment, or experiment state was read or changed.
Independent review found no remaining issue. Exact-head CI passed at source
commit `6c3ad172` (CI, Project bridge, and provider/Gateway contracts); the
canary image build check passed and its publication job was skipped.

# 2026-12-02 — A352: remove the deprecated empty worker environment template

Removed `gateway/deploy/worker.env.example`, which contained only a
deprecation notice, had no current systemd consumer, and was absent from
current setup/operations instructions. The exact template file-set contract
now rejects its reintroduction. Historical upgrade notes remain as records;
this does not retire the Legacy Gateway service or claim external operators do
not exist. ADR 0191's temporary inventory inclusion is superseded by ADR 0192.

Validation: Gateway configuration-ownership and deployment-unit tests pass.
No installed environment file, hosted setting, credential, provider, budget,
admission, deployment, service, or experiment state was changed.

# 2026-12-02 — A351: inventory Gateway deployment environment templates

Added a bidirectional source contract for the checked-in Gateway deployment
environment templates. It requires the expected template file set, checks
each file's exact variable-name set, requires each Settings variable to be
present or explicitly classified as a compatibility alias or rejected
unintegrated setting, and verifies known owners. `GATEWAY_RUNPOD_FACTORY` is
isolated in a worker-provider template loaded only by the worker and recovery
supervisor. The parser rejects malformed and duplicate assignment names and
rejects non-placeholder values for known secret settings without printing the
value. Independent review found the original one-way coverage, value, and
syntax gaps; the revised contract addresses them. Updated the configuration
ownership reference and recorded ADR 0191. This covers checked-in templates
only, not hosted bindings, secret grants, deployed revisions, or provider
account state. A11 remains open.

Validation: the complete Gateway test suite passes; the output includes
environment-dependent skips. No hosted setting, credential,
provider, budget, admission, deployment, or experiment state was read or
changed.

# 2026-12-02 — A350: unify canonical provider identifier syntax

The provider adapter review exposed two more copies of the exact
`^[a-z0-9][a-z0-9_.-]{0,63}$` grammar in approved plans and human authorization.
Moved the predicate to `gpu_control.validation` and migrated those models,
adapter identity checks, and result capture. Capability evidence retains its
narrower grammar because it accepts a different language. Added an AST
ownership guard and tests that preserve each model's existing error message.
Independent review found the initial guard could be bypassed with a differently
named regex constant; the guard now rejects duplicate copies of the canonical
literal and has synthetic regression coverage. ADR 0190 records the boundary.

Validation: targeted plan, authorization, provider lifecycle, finalization,
and package-boundary tests pass; the full Python suite passes. At product
source `2ee04339`, the measured graphs are core 54 modules/215 edges, Gateway
67/193, and Sites Worker 103/380. Exact-head CI is the remaining source
verification. No provider, credential, budget, admission, deployment, or
experiment state changed.

# 2026-12-02 — A349: centralize Python provider adapter identity checks

Moved adapter-name validation, expected-provider binding, and provider job-ID
validation from duplicate controller/finalizer helpers into
`gpu_control.providers.base`. The finalizer now applies the same canonical
provider-name rule as submit/status/cleanup and rejects an invalid adapter
before reading result data. The accepted job-ID limit and existing error
contract remain unchanged. ADR 0189 records the ownership decision.

Independent review found no actionable issue. Targeted provider/controller,
finalization, RunPod reconciliation, and package-boundary tests pass; the full
Python suite passes (one skipped). An initial CI run on the product-only
commit exposed the still-unmigrated text-contract AST expectation; the followup
test change now recognizes the shared provider job-ID owner. The next CI run
also required refreshing the map's source stamp; the exact graph measurements
at product source `e4dbcf90` are core 54 modules/212 edges, Gateway 67/193, and
Sites Worker 103/380. The map and source stamp now agree. GitHub is authoritative
for exact-head checks on the latest PR head. `git diff --check` passes. No
provider, credential, budget, admission, deployment, or experiment state changed.

# 2026-12-02 — A348: close the text-ownership guard gap found in review

Independent review found that the text-ownership architecture guard rejected
duplicate `ord()` checks but would allow a consumer to add `str.isprintable()`
or an ASCII control-range regex while still calling the shared owner. Extended
the AST guard to reject those alternate implementations and added a synthetic
regression case proving both are detected. No runtime behavior changed.

Validation: targeted guard and text-contract tests pass; the full Python suite
passes (all collected tests, one skip); `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment state changed.

# 2026-12-02 — A347: refresh architecture complexity evidence

Re-measured current source files after the Colab retirement and Gateway
refactorings. Corrected the map's Worker/Gateway/core/Modal module sizes and
current focused test-suite inventory, removed the stale Colab lifecycle
reference, and recorded that Sites has a shared server-rendered HTML shell but
no component-based UI or separate design system. Measurements are pinned to
product-code source `e51e415d`; this is inventory evidence, not a proposal to
split files based on line count.

Validation: every named source and test path was checked with `wc -l` or an
equivalent current-tree line count; the Colab lifecycle file is absent; the
shared Sites HTML shell and its route injection points were confirmed in
source; `git diff --check` passes. No runtime, provider, credential, budget,
admission, deployment, or experiment state changed.

# 2026-12-02 — A346: reuse the shared text owner in capability/workload contracts

Migrated the exact trimmed/nonempty/ASCII-control-free checks in capability
evidence and workload requirements to `gpu_control.text_contract`. Capability
and workload collection shape, uniqueness, domain messages, and fields with
different accepted text remain local. Added value-level rejection coverage and
extended the architecture guard. ADR 0188 records this ownership boundary.

Validation: targeted capability, selection, and package-boundary tests pass;
the full Python suite passes. The reusable core graph is acyclic at 54 modules
and 212 explicit runtime edges; `git diff --check` passes. Exact-head CI passes
for source `e51e415d` at PR head `70c44b08`. No provider, credential, budget,
admission, deployment, or experiment state changed.

# 2026-12-02 — A345: give authorization text checks the shared owner

Extended `gpu_control.text_contract` with an optional length bound and moved
paid-execution and human-authorization lexical checks to that owner. Existing
bounded callers now use the same named contract; authorization callers retain
their current unbounded semantics, exception classes, and error messages.
Repository-security validation remains local because it accepts a different
language. The package-boundary AST guard now requires all migrated consumers to
delegate to the shared function. ADR 0187 records the extension.

Validation: focused text, authorization, paid-policy, and package-boundary
tests pass. The full Python suite passes; the reusable core graph is acyclic at
54 modules and 210 explicit runtime edges; `git diff --check` passes. Exact-head
CI passed for source `f9f14084` at PR head `2072a3b0`. No provider, credential,
budget, admission, deployment, or experiment state changed.

# 2026-12-02 — A344: give bounded control-plane text validation one owner

Moved the identical trimmed-text/maximum-length/control-character rule from
execution plans, provider controller responses, RunPod reconciliation, and
provider finalization into `gpu_control.text_contract.require_bounded_text`.
`results.validate_result_text` now delegates to the same implementation.
Each domain still selects its original exception class and field-specific
message; fields with different accepted text remain locally owned. Removed the
five duplicate validators and added both value-level tests and an AST guard
that rejects reimplementation in the migrated consumers. ADR 0186 and the
repository map record the new owner.

Validation: focused contracts and package-boundary tests pass (121); the full
Python suite passes (760 passed, 1 skipped, 5 subtests). The reusable core
dependency graph is acyclic at 54 modules and 208 edges. `git diff --check`
passes. No provider, credential, budget, admission, deployment, or experiment
state changed. Exact-head CI remains authoritative on the live pull request.

# 2026-12-02 — A343: guard the terminal training projection owner

Added a focused architecture contract that fails if the terminal training
projection is reimplemented in another Worker module, if live status stops
calling its canonical helper, or if persisted status/list paths stop using the
canonical persisted projection. The existing behavior tests remain responsible
for state and cleanup semantics; this check protects module ownership without
moving code or adding a runtime abstraction.

Validation: ownership guard passes; full Sites suite passes (308); Worker
architecture checks report 103 reachable runtime modules and no cycles;
build, artifact validation, append-only D1 migration tests, and
`git diff --check` pass. No provider, credential, budget, admission,
deployment, or experiment state changed. Exact-head checks remain
authoritative on the live pull request.

# 2026-12-02 — A342: give terminal training projection one owner

The live `training_status` response and persisted `training_list` projection
both decided whether terminal provider execution remained `cleanup_pending`,
but maintained that rule separately. Added
`projectTerminalTrainingObservation()` to the existing training-state
projection owner and routed both paths through it. The helper treats a
provider-reported `confirmed` string as unknown unless the caller supplies
independent cleanup verification; durable result and cleanup-marker checks
remain in `training_plan_state.js`. Added focused truth-table coverage and
recorded the boundary in ADR 0185 and the architecture map.

Validation: focused training state/status tests pass (17); full Sites suite
passes (308), including the 103-module acyclic Worker graph; Worker build,
artifact validation, append-only D1 migration tests, and `git diff --check`
pass. This is source-only; no provider, credential, budget, admission,
deployment, or experiment state changed. Exact-head checks remain authoritative
on the live pull request.

# 2026-12-02 — A341: lock failed-run cleanup-pending projection

The existing source regression covered a succeeded Modal terminal result with
unconfirmed cleanup, while the live incident also contains failed runs. Added a
failed `TRAINING_RUNTIME_LIMIT` case with GPU/checkpoint metadata. It asserts
that `training_status` persists the terminal observation, projects
`cleanup_pending / failed / unknown`, and keeps the failure code and checkpoint
hidden. It then verifies the owner-scoped list exposes the same persisted
projection. The focused training-tools suite passes (13 tests); the complete
Sites suite passes (307 tests), including the Worker architecture guard across
103 modules. `git diff --check` passes. This tests candidate source only; it
does not correct the deployed stale list, prove Modal cleanup, or perform any
provider resource operation. No admission, budget, credential, deployment, or
experiment state changed.

# 2026-12-02 — A340: refresh Modal training state and cleanup evidence

Using the connected owner-authenticated GPU Control MCP, refreshed the
training list, queried same-run status for each of the four existing MAP runs,
then queried the list again. The status responses were two `succeeded` and
two `failed`; all four reported `cleanup_state=unknown`. The second list still
projected all four as `dispatching`, demonstrating that the deployed
list/status mismatch remains. Checkpoint metadata was returned for three runs,
but no checkpoint payload was downloaded and metadata does not prove cleanup.
The calls did not create runs, request cancellation, delete provider resources,
or claim cleanup. They may record provider observations through the status
read path; the separate provider-resource state remains `UNKNOWN`. Updated the
single release snapshot and kept A326 open because PR #81 is not deployed.

# 2026-12-02 — A339: share the RunPod result-test plan fixture

The two adjacent provider result-capture suites each built the same valid
`ApprovedExecutionPlan` with identical RunPod identity, price-window,
authorization, and runtime-bound fields. Moved that canonical test input to
`tests/runpod_result_plan_test_support.py`; both suites now import the typed
builder while keeping their own lifecycle, failure, and artifact scenarios.
This removes 53 duplicated constructor lines without introducing a runtime
abstraction or combining semantically distinct test cases. The focused suites
pass (13 tests), and the full Python suite passes (752 passed, 1 skipped, 5
subtests). `git diff --check` passes. No production behavior, provider,
credential, budget, admission, deployment, or experiment state changed.

# 2026-12-02 — A338: run the full local candidate verification

Verified the pushed PR #81 head `e2ac739fd43eff47bbbaf407350eaad31e090439`
without changing source, credentials, provider state, budget, admission, or
deployment. The Sites suite passes (306/306); its architecture check reports
103 reachable runtime modules and no cycles. The full Python suite passes
(752 passed, 1 skipped, 5 subtests passed). Provider-contract generation
checks, Site artifact validation, a fresh Worker/Modal artifact build, and
forward D1 migration tests also pass. `git diff --check` passes and the
worktree remains clean after the build. GitHub reports the same head on open
Draft PR #81; CI, Project bridge, provider/Gateway contracts, and RunPod image
build checks pass, while the main-only image publish step is skipped as
intended. No GitHub reviews are recorded. These results establish source and
packaging behavior only: they do not resolve A324's hosted identity-header
provenance, A326's Modal cleanup evidence, the broad independent security
review, or production deployment and live acceptance.

# 2026-12-02 — A337: refresh Colab retirement and PR release evidence

The connected production ChatGPT MCP still exposes the pre-PR Colab tool
surface. Its read-only Colab capabilities call returned
`GOOGLE_COLAB_OAUTH_NOT_CONFIGURED` and explicitly made no Google API request;
the owner-scoped `experiment_list(provider=google_colab)` returned zero runs.
Therefore the Sites-held Colab connection is disabled and no saved Colab run is
visible, while Google-side runtime/session state remains unknown. No OAuth,
Google, deployment, provider, budget, admission, or experiment state was
changed. Updated `docs/STATUS.md` with this dated evidence and the latest exact-
head check state. The current product-code revision is `4760471f`; `70190bb2`
is a documentation-only PR head. All its GitHub checks passed, and
`publish-image` was skipped. The exact-head checks were CI `46674041165`,
Project bridge `46674040961`, provider/Gateway contracts `46674041179`, and
RunPod canary image build `46674040778`. The Worker graph snapshot remains 103
reachable modules and 379 static import edges because the product-code change
touches only the RunPod Dockerfile; the architecture-map source checkpoint is
updated to `4760471f`.

The Codex Security setup inspector validated the local target and exact range
`eac60eaa6bfbf0088a5a9392ece840a17afa8810` →
`70190bb23ced5daa065bd45c26930ce294db8a7e`, but the scan launcher returned
`Review changes requires a non-bare Git worktree with a resolvable HEAD` before
issuing a scan ID. No canonical scan artifacts or security findings were
created; the full diff review remains outstanding. The account advisory also
reported Daybreak access not granted, which may prevent protected report
display but does not itself prevent the scan. No replacement scan was started.

# 2026-12-01 — A336: use the Azure Ubuntu mirror for the canary image

The exact-head PR image build showed that HTTPS alone did not fix package
index retrieval from the Canonical archive endpoints on the GitHub runner.
Switched both Ubuntu archive entries to the Azure archive mirror while keeping
the pinned CUDA base, package set, workload, and main-only publication boundary
unchanged. A full local linux/amd64 Docker build succeeded; the built image
starts with Python 3.10 and imports the pinned RunPod SDK. `docker buildx
build --check` and `git diff --check` pass. This validates packaging only, not
RunPod GPU execution or image publication. No provider was contacted and no
image was pushed. An older rerun for the previous commit was still in progress
when checked; acceptance uses only the exact-head checks for this revision: CI
`46673431699`, Project bridge `46673431667`, provider/Gateway contracts
`46673431774`, and RunPod canary image build `46673432546`. The image publish
job was skipped on the pull-request event as required. This is a PR build, not
publication or provider execution.

# 2026-12-01 — A335: use HTTPS for Ubuntu package mirrors in the canary image

The exact-head PR build failed while installing the RunPod canary image's
existing Ubuntu packages: the GitHub build runner could not connect to the
Ubuntu archive endpoints over HTTP, so apt had no package candidates. Updated
only the pinned CUDA image's Ubuntu archive scheme to HTTPS before `apt-get
update`. Kept the base image digest, package pins, workload code and main-only
publish boundary unchanged. The exact-head PR image build is the acceptance
check; GitHub Checks records its live result, and the PR path must keep
`publish-image` skipped. No image was pushed and no provider was contacted.

# 2026-12-01 — A334: record the public Sites identity contract boundary

Reviewed the current primary OpenAI Sites documentation for identity headers
and authenticated access. It says Sign in with ChatGPT forwards the visitor's
email and optional full name to server code; it does not document the
integrity or anti-spoofing contract for `oai-authenticated-user-id`. The same
documentation says a SIWC bypass token passes the sign-in gate but does not
provide an authenticated visitor identity, so it cannot substitute for the
owner-bound Site identity used by GPU Control. A324 remains open pending an
authoritative boundary guarantee or a separately authenticated non-owner
forged-header test. No live request, account, deployment, credential, or
provider state was accessed or changed.

Source checked: [OpenAI Sites — Data and connections](https://learn.chatgpt.com/docs/sites/data-and-connections),
accessed 2026-12-01. This documentation review is evidence about the public
contract's stated scope; silence is not proof that the platform is vulnerable.

# 2026-12-01 — A333: synchronize source and release evidence owners

Updated the sole current source snapshot to the A332 product-code revision and
re-measured the Worker graph at 103 reachable modules and 379 import edges
(acyclic). Removed Draft/stacking/review-snapshot wording from README, setup,
and status text so mutable PR relationship, review, and CI remain on GitHub.
Kept deployment and provider state explicitly distinct from source validation,
and retained A324 identity-header provenance plus A326 Modal cleanup as open
evidence gates. Added documentation contracts for the GitHub state boundary
and source-to-graph snapshot link.

Validation: full Sites suite 306/306, build, artifact validation, graph
discovery, and the project-status contract tests pass; `git diff --check`
passes. No hosted resource, provider, credential, budget, admission, or
deployment state changed.

# 2026-12-01 — A332: reuse the strict JSON byte codec for training and RunPod evidence

Removed duplicate strict UTF-8/JSON parsing from the pinned training manifest
and dependency-lock contract and from RunPod completion markers. Those callers
now use `json_codec.js`, while retaining immutable source checks, manifest and
lock validation, canonical marker byte comparison, identity/HMAC verification,
and their existing stable domain errors. Extended the Worker architecture
guard to preserve this ownership and added malformed UTF-8 regressions for the
manifest and provider completion bytes.

Validation: focused training-contract and RunPod-completion suites pass (9
tests); the full Sites suite passes (306/306), the Worker architecture graph
is acyclic at 103 runtime modules, and build, artifact validation, and
`git diff --check` pass. No GitHub, provider, credential, budget, admission,
deployment, or experiment state was accessed or changed.

# 2026-12-01 — A331: reuse the canonical Sites JSON codec for GitHub responses

Changed GitHub OAuth/App response decoding and the authenticated GitHub
source-reader response path to use the existing `json_codec.js` implementation
for fatal UTF-8 and JSON syntax parsing. `githubJson()` now accepts caller-owned
byte bounds and stable error codes, allowing token refresh to share the bounded
reader without changing its public authorization error. Response-byte
acquisition remains owned by `http_response_body.js`; GitHub source GET
transport and origin/token policy remain owned by `github_api_read.js`.
Separated these responsibilities in the architecture map and retained the
existing ADR 0033/0184 boundaries.

Validation: focused GitHub JSON/source/OAuth tests and full Sites tests pass;
build, artifact validation, and `git diff --check` pass. No GitHub API,
provider, credential, budget, admission, deployment, or experiment state was
accessed or changed.

# 2026-12-01 — A330: align configuration inventory status with existing guards

Corrected the A11 inventory summary so it no longer lists already guarded
configuration projections or CI workflow scopes as future work. Modal MAP and
owner-selected profile projections have exact owner-derived key-set checks;
the Kaggle child environment has an exact output-key test and its statically
declared input keys are covered by the Modal ownership AST contract (ADR 0060).
The checked-in Actions variable/scope inventory is complete under A313.
Dynamic computed-key dataflow, deployment ownership, and hosted resource state
remain distinct open work. This documentation batch records existing evidence;
it does not change runtime behavior or promote source checks to live evidence.

Validation: related repository configuration-ownership, workflow-security,
and Project Status contracts pass (15); focused Modal environment/provider
runtime and training lifecycle contracts pass; full Sites suite passes
(302/302), Site build and artifact validation pass, and `git diff --check`
passes. No provider, credential, budget, admission, deployment, or experiment
state changed.

# 2026-12-01 — A329: refresh source and dependency-graph snapshots

After A328, the latest product-code commit is `e07a6c3e58f721bc839ebc22b400714cc1eb280a`.
Reran the repository-owned Worker dependency graph and updated Project Status
and the architecture map to 103 reachable modules and 376 static import edges,
with no cycles. The map now accounts for the shared GitHub source reader and
the resulting seven-module net reduction from the PR #72 base. Mutable PR
head, review and check state remains on the linked GitHub pages.

Validation: graph guard passes; the A328 full Sites suite, build, artifact
validation and root status contract tests passed. This is source structure
evidence only, not a deployment or provider-state claim.

# 2026-12-01 — A328: centralize authenticated GitHub source reads

Added `worker/github_api_read.js` as the common read-only HTTP boundary for
repository metadata, commit verification, experiment manifests and dependency
locks. It enforces the GitHub API origin before attaching an installation
token, permits GET only, rejects redirects, applies the shared five-second
timeout and bounded response reader, and uses strict UTF-8/JSON parsing. The
source and manifest callers retain their domain-specific not-found, parse and
readiness semantics. Added direct transport regressions and a static contract
that prevents the consumers from duplicating transport policy. Recorded the
ownership rule in ADR 0184.

Validation: focused GitHub transport/source/manifest tests pass (13/13); full
Sites suite passes (302/302), and the Worker graph remains acyclic at 103
reachable modules and 376 static import edges. No provider or GitHub account
operation, credential change, deployment, experiment or external mutation was
performed.

# 2026-12-01 — A327: keep mutable PR evidence out of Project Status

Removed PR head/base SHAs, copied check results, review state and merge-state
claims from the status snapshot. It now retains the stable product-code
revision, source/deployment boundary and direct links to PR #81/#72 for current
state. Added a documentation contract test permitting only the product-source
SHA in the current-source section and prohibiting commit/run identifiers in
the verification section. Recorded the rule in ADR 0183.

Validation: focused Project Status contract tests and `git diff --check` pass.
The current PR/check state was read from GitHub before editing and remains
authoritative there; the snapshot intentionally does not record those mutable
values. No product runtime, provider, account, credential, budget, admission,
deployment or experiment state changed.

# 2026-12-01 — A326: record live training-run projection and cleanup evidence

Read the authenticated owner's production `training_list` and same-run status
for the four outstanding MAP-44M attempts. The list showed all four as
`dispatching` with `cleanup_state=unknown`. Same-run status reported two
successful GPU executions with checkpoints and two failures. A second list
still showed the stale `dispatching` values; all four cleanup states remained
unknown. The production plugin tool contract also still exposes historical
Colab routes, while an owner-scoped Colab run-list query returned zero
records. That does not enumerate Google-side sessions or Modal provider
resources.

No new run, status-triggered replacement, cancellation, provider resource
deletion, or credential/budget/admission change was performed. No cleanup is
claimed. The source candidate has the monotonic D1 training read-model changes,
but is not deployed. Current Modal resource identities and cleanup evidence
must be established before any resource action. See A326.

# 2026-12-01 — A325: keep README current-state claims subordinate to the release snapshot

Rewrote the README's current-status section to point to `docs/STATUS.md` for
the mutable release boundary, identify PR #81 as the open Draft stacked on PR
#72, and state that the candidate is not deployed. Kept the four historical
provider acceptance records and their limits, but labeled them as dated
evidence rather than current readiness. Updated the ChatGPT setup guide's
source-candidate reference to PR #81. The existing Colab retirement notice
remains explicit and does not advertise Colab as an execution route.

Validation: the focused root policy/operator documentation tests pass (19
tests), Sites full suite passes (297 tests), D1 forward migration passes, and
the SDK-independent Modal custom-training/provider tests pass. Full Modal test
collection remains unavailable because the local environment has no `modal`
package. No code, provider, account, credential, budget, admission, deployment,
or experiment state changed. Exact-head CI for the documentation update is
pending at the time of this entry. See A325.

# 2026-12-01 — A324: refresh security and exact-head evidence

Refreshed the current status after the documentation-only PR #81 head advanced
from `5a0ca3aa` to `d942b056`. GitHub reports PR #81 still open, Draft,
mergeable, unmerged and undeployed; all 10 required checks on the exact head
pass and the guarded `publish-image` job is skipped. PR #72 remains open and
its previously recorded exact-head checks pass.

The offline Standard security review has covered five focused trust surfaces:
D1/R2, provider delegation and cleanup, CI/package publication, Colab
retirement/history, and public MCP/OAuth. No issue was found in four surfaces;
Sites identity-header provenance remains a follow-up question. The full
1,137-file baseline and final report remain incomplete. Focused offline tests
remain 14 Modal adapter auth, 7 Colab/history/owner-connection, 24 lifecycle
and artifacts, 60 MCP/OAuth and RunPod lifecycle/transport, and 297 full Sites
tests passing; Worker dependency graph remains acyclic at 102 modules.

This evidence is source/CI-only. No experiment, provider health, credential,
budget, admission, deployment, hosted setting, or external resource was
changed or inspected.

# 2026-12-01 — A323: classify source and hosted evidence separately

The compact status page distinguished source from deployment but did not give
the per-provider and per-release state classification required for handoff.
Added a matrix for Sites, Colab retirement, Modal, Kaggle, Hugging Face,
RunPod, the unapplied receipt migration, owner-selected training, run cleanup,
and independent security review. Each historical provider acceptance is dated;
unqueried current account, artifact, run, and cleanup state is explicitly
unknown. The security-tool startup blocker is recorded without claiming a
completed scan.

Validation: reconciled the dates and claims against the archived 2026-12-01
read-only production observation, historical release evidence, and
`policies/repository-state.yaml`. No provider or hosted state was queried or
changed. `git diff --check` passes.

# 2026-12-01 — A322: archive detailed Project Status history

`docs/STATUS.md` had grown to nearly 2,000 lines, mixing current release
boundaries with repeated batch reports and historical hosted snapshots. Moved
its prior contents verbatim to
`docs/archive/STATUS-history-through-2026-12-01.md` and replaced the entry page
with a concise source/release snapshot. The new page distinguishes mutable PR
state, source policy, deployed state, and historical acceptance. No historical
claims were promoted to current evidence. Recorded the rule in ADR 0182.

Validation: compared the archive byte-for-byte with the prior committed
`docs/STATUS.md`; checked all repository references to the status page and
found no section-anchor links that would be broken by moving dated sections.
`git diff --check` passes. This is a documentation-only change; no runtime,
provider, account, credential, deployment, or experiment state was accessed or
changed.

# 2026-12-01 — A318: refresh hosted GitHub policy evidence

Read the repository Actions permissions and `main` branch protection through
the GitHub API. Actions are enabled with all actions allowed, repository-level
SHA pinning is disabled, default workflow token permissions are read-only, and
the generated token cannot approve PRs. `main` uses strict current checks,
requires one approval after the latest push, enforces the rule for admins,
requires conversation resolution and linear history, and disallows force-push
and deletion. The source workflow contracts independently enforce full action
SHAs and the exact token scopes. This confirms a merge gate; it does not grant
or change any permission. PR #81 remains Draft and unmerged.

Validation: source findings were checked against current workflow-security
tests and the protected branch API response. No GitHub setting was changed.

# 2026-12-01 — A319: synchronize the current release snapshot

The opening status still identified A310 as the latest product-code revision
and described A305 as the branch head, despite later source changes and a
current PR head at A318. Refreshed the concise release snapshot from the live
PR #81/#72 refs and exact-head Actions results. It now separates product-code
revision `355ea5b6` from documentation-only PR head `e02e7332`, records the
current required checks and GitHub protection facts, and keeps deployed MCP
behavior labeled pre-PR. Historical detailed batch records remain unchanged.

Validation: compared the snapshot against read-only GitHub PR and Actions API
responses, checked that the recorded source commit is the latest code-changing
commit, and ran `git diff --check`. No platform, repository setting, provider,
or deployment state was changed.

# 2026-12-01 — A320: refresh the Worker dependency graph snapshot

The repository map and current status still reported 372 Worker import edges
at source `c9170fd9`. Reran the repository-owned architecture guard and the
same graph discovery implementation against the current product-code source
`355ea5b6`. It finds 102 runtime modules, all reachable from `worker/index.js`,
and 375 static import edges; the graph is acyclic. Updated the architecture
map and current status to this measured snapshot. The count excludes tests and
non-static loading by design; it describes source only, not the deployed Site.

Validation: `node scripts/check-worker-architecture.mjs` passes and the
repository graph discovery reports `{modules: 102, reachable: 102, edges: 375}`;
`git diff --check` passes. No runtime code or hosted state changed.

# 2026-12-01 — A321: make live PR state single-source

Every status-page refresh that wrote an exact PR head created a new
documentation-only commit and made that head stale. Replaced the claimed
current head/check/review values with a dated A320 snapshot and linked the PR
as the authority for changing head, review, and check state. Added ADR 0181 to
make the ownership rule explicit. The latest product-code revision remains a
stable source identity, while the current PR page is used for mutable state.

Validation: the A320 snapshot was checked against current GitHub PR #81/#72
metadata and exact-head CI. The document now labels those values as snapshot
evidence rather than current state. `git diff --check` passes. No GitHub
settings, provider configuration, or deployment state changed.

# 2026-12-01 — A317: guard Modal Secret attachment scope

Extended the Modal resource ownership AST contract beyond Secret declaration
names to enumerate every non-test function Secret attachment. Only
`provider_submit_worker` and `provider_adapter_api` in `provider_adapter.py`
may attach the existing provider and adapter-auth Secrets. The architecture
inventory distinguishes source attachments from current hosted deployment
state.

Validation: focused ownership test passes. No Modal account, Secret value,
deployment, provider, or experiment state was accessed or changed. See ADR
0180.

# 2026-12-01 — A316: validate the ChatGPT Sites hosting manifest

`validate-artifact.mjs` now requires the exact supported hosting metadata
shape: a ChatGPT Sites project identifier, D1 alias `DB`, R2 alias `BUCKET`,
and the MCP capability. It still verifies the built artifact contains the
source manifest byte-for-byte. The configuration inventory now treats
`.openai/hosting.json` as the source authority and records hosted D1/R2 IDs,
secret values, environment revisions, and deployment as external state. This
Sites product path has no Wrangler config.

Validation: `npm run build` and `npm run validate` pass. No hosted platform
state or secret was read or changed. See ADR 0179.

# 2026-12-01 — A315: separate CI source inventory from deployment-state work

Updated the remaining A11 checklist after A313: checked-in Actions environment
values/scopes are source-inventoried; outstanding work is Wrangler bindings,
hosted GitHub grants, and Modal resources/Secrets. The distinction prevents a
checked-in YAML contract from being described as a live platform audit.

Validation: wording checked against ADRs 0177/0178 and the workflow inventory;
`git diff --check` passes. No runtime or hosted configuration was inspected or
changed.

# 2026-12-01 — A314: prevent RunPod canary checkout credential persistence

The RunPod canary PR-build and manual main-only image-publish jobs both used
the default checkout credential persistence. Set `persist-credentials: false`
in both and added a regression requiring exactly one such checkout in each
job. This keeps the generated package-write token at the explicit GHCR login
step and prevents it from remaining in local Git configuration for later build
steps.

Validation: workflow-security tests pass (11) and `git diff --check` passes.
Exact-head Actions pass on `1dcbc5a798c456d181263c7cba6acf553afc9560`: CI
`46633735441`, provider/Gateway contracts `46633735280`, Project bridge
`46633735066`, and the PR-only RunPod canary build `46633735485`. No image was
published and no hosted token grant or provider state was inspected.

# 2026-12-01 — A313: inventory GitHub Actions environment scopes

Added a complete explicit source inventory of non-empty workflow, job,
service, and step environments and compare it against every checked-in Actions
workflow. Separate checks constrain generated token consumers to source
verification, sanitized issue reporting, and GHCR login; verify MAP image
publication is manual/main-only with fixed source and base-image identity; and
keep Project report permissions apart from the credential-free workload
execution job. Documented test sentinels and local database credentials as
fixtures, not hosted secrets. This closes only workflow-source ownership, not
GitHub org/repository policy or effective runtime grants.

Validation: workflow-security tests pass (10) and `git diff --check` passes.
Exact-head Actions pass on `7494ca0e80774daaf71c950d7b599183f6cdab3e`: CI
`46633312127`, provider/Gateway contracts `46633312220`, and Project bridge
`46633312234`. PR #81 remains Draft and undeployed.

# 2026-12-01 — A312: constrain full Modal environment handoffs

`provider_adapter.py` passes the full process environment only to five named
MAP and owner-training domain readers. Added an AST contract that inventories
those receivers, rejects undeclared handoffs, and follows `os` module aliases,
direct `os.environ` imports, and assignment aliases. Existing setting-reader
ownership and exact projection contracts remain in place. This prevents a
future helper from receiving provider credentials and unrelated process
settings merely because the call site passed the whole environment.

Validation: focused configuration-ownership tests pass (8); the full Modal
suite passes (208); Python compileall and `git diff --check` pass. Exact-head
Actions pass on `51712bb4b67acb004422170c528c1b5674e3f1df` (CI `46632071645`,
provider/Gateway contracts `46632072146`, Project bridge `46632071432`). No
credentials, Modal resources, budgets, admission, deployment, provider, or
experiment state was accessed or changed. See ADR 0176. Broader A11 deployment
and CI inventory remains open.

# 2026-12-01 — A311: align resource ownership inventory with current code

The deployment resource table and older active-backlog summaries still named
`custom_training_plan.py` and `map_training_configuration.py` as direct identity
authorities after A302/A309 changed the owners. Updated the current inventory to
name `modal_resource_identity.py` for Provider Adapter resources and the
`contracts/map-training-identity.json` generated contract for MAP identities.
Preserved prior ADRs as historical decisions and marked superseded backlog
items accordingly.

Validation: source references and generated bindings were checked against the
current Modal modules and MAP identity generator. Exact-head Actions pass on
`98d02fc97f7b8769bc4d41b5e09833768bce51e5` (CI `46630747257`, provider/Gateway
contracts `46630747614`, Project bridge `46630747158`). No source, hosted
resource, credential, provider, deployment, or experiment state changed.

# 2026-12-01 — A310: bind Modal resource declarations to canonical names

A309 centralized the adapter resource identities and prevented duplicate
runtime literals. A second AST contract now verifies that the App, each
Volume, each Dict, and each Secret declaration uses its assigned identity
constant. This catches cross-wiring errors even when all names remain uniquely
owned.

Validation: focused ownership tests pass (6); the full Modal suite passes
(206); Python compileall and `git diff --check` pass. Exact-head Actions pass on
`885eeac94fa483a755607de7bc8e1445c2a12a14` (CI `46629915427`,
provider/Gateway contracts `46629915521`, Project bridge `46629915496`). This
test-only guard does not inspect or change hosted Modal state.

# 2026-12-01 — A309: centralize Modal Provider Adapter resource identities

The Provider Adapter declared eight Modal Volume, Dict, and Secret names inline,
while the owner-training provider resource ID was declared separately in the
plan validator. Moved these stable names and the derived App name into
`modal_resource_identity.py`. The plan validator imports and re-exports its
existing provider resource ID for in-package compatibility; the adapter uses
only the canonical constants. Added an AST regression that rejects copies of
these names in other Modal runtime modules and updated the ownership inventory.
No hosted resource identifier or creation/lookup option changed.

Validation: the full Modal suite passes (205); Python compileall and
`git diff --check` pass. Exact-head GitHub Actions pass on
`6f61601b3058c850cd51a9e4adc5ddc4455fef2b` (CI `46629025461`,
provider/Gateway contracts `46629025408`, Project bridge `46629025443`). No
Modal account, resource, credential, budget, admission, deployment, or
experiment state was inspected or changed. See ADR 0175.

# 2026-12-01 — A308: inventory and guard Modal resource declarations

The environment ownership guard did not cover Modal App or persistent-resource
declaration locations. Added a source inventory for the Sites app, Provider
Adapter Volumes/Dicts/Secrets, generated MAP identities, and the isolated GPU
canary. Extended `test_configuration_ownership.py` to restrict App, persistent
Volume declarations, Dict, and Secret declarations to those owner modules.
Runtime Volume lookups remain consumers; the canary remains independent from
the control-plane package and is checked against its registered route. This
does not inspect hosted resources or secret values.

Validation: Modal configuration-ownership tests pass (5); the selected
provider adapter, owner-training, MAP, packaging, and canary suite passes (94).
Exact-head GitHub Actions pass on `43b68d06319407b312c6b6db023517198cddbdad`
(CI `46627512655`, provider/Gateway contracts `46627512990`, Project bridge
`46627512640`). No Modal account state was inspected or changed.

# 2026-12-01 — A307: route custom GitHub work through training tools

The fixed-workload `experiment_prepare` schema retains repository and commit
fields, which could mislead an agent into treating that tool as arbitrary
repository admission. Clarified its description: fixed workloads stay on
`experiment_prepare`, while user-selected GitHub models go through
`training_register` then `training_prepare`; the registration ID remains
internal to the agent. Added MCP contract assertions. This changes guidance
only; runtime schema, authorization, or execution behavior is unchanged.

Validation: focused MCP tool-contract tests pass (6); full Sites suite passes
(13 script, 297 Worker), D1 forward migration and build pass. Exact-head
GitHub Actions pass on `697ed7bfa7b70cb1983579046b10f067ccd8b136`: CI
`46625930437`, provider/Gateway contracts `46625930375`, and Project bridge
`46625930291`.

# 2026-12-01 — A306: make included-quota zero-cost policy catalog-owned

Kaggle and Hugging Face ZeroGPU's zero monetary ceiling was enforced by the
existing D1 constraint and seed, but not declared in the Provider Catalog.
Added explicit zero monthly/per-run ceilings for both included-quota routes.
The registry generator rejects nonzero ceilings or paid fallback, and the
Worker validates existing D1 rows against the catalog before publishing the
owner's budget policy. Tests guard the append-only migration constraints and
seeds against catalog drift. Provider compute quota remains external live
state and is not inferred from the zero monetary ceiling. No migration was
rewritten and no provider state was accessed.

Validation: Sites `npm test` passes (13 script tests, 297 Worker tests);
`npm run test:migrations`, `npm run build`, and `git diff --check` pass.
Worker architecture remains acyclic across 102 runtime modules. Exact-head
GitHub Actions pass on `94d7a0a8ea36971b427318478455df5a0e84f6e4`: CI
`46624750357`, provider/Gateway contracts `46624750233`, and Project bridge
`46624750241`.

# 2026-12-01 — A305: give paid Sites budget ceilings one catalog authority

The Modal and RunPod Sites-side monthly/per-run ceilings were interpreted in
the provider-budget D1 validator, owner-training bounds, and MCP cost
descriptions independently. Added `sites_budget_ceiling` to the existing
cross-runtime provider catalog and generated it into Worker and Modal. Paid
D1 policy rows still own current configured limits/reservations, but must
match the catalog ceiling or fail closed. Owner-training validation and
user-facing MCP dollar amounts now derive from the catalog. Included-quota
provider policy and MAP's narrower lane ceiling remain separate. Existing
applied migrations were not changed; a contract test asserts their fixed
Modal/RunPod seeds and constraints match the catalog.

Validation: the focused catalog/migration, provider budget and MCP contract
set passes (17/17); Worker build and `git diff --check` pass. Full Sites suite
passes (13 script tests, 297 Worker tests); Worker architecture remains
acyclic across 102 runtime modules. An initial full run found one stale
description expectation for the normalized `$30.00` / `$1.00` format; its
test was corrected and the full rerun passed. D1 forward migration passed.
Exact-head CI passed on source commit
`7e4deff54fc11055d142506ceb2ff222cfd77ca1`: CI `46623297473`, provider/Gateway
contracts `46623297444`, and Project bridge `46623297527`. No live provider,
D1 account, budget, credential, migration or deployment state was accessed or
changed.

# 2026-12-01 — A304: reconcile Project Status with the current candidate

`docs/STATUS.md` still labeled `c9170fd9` as the latest candidate product code,
although PR #81 had advanced through A299–A303. Updated the authoritative
release record with the current product-code commit, docs-only PR head, Draft /
unmerged / undeployed state, current test counts, and exact-head CI evidence.
The deployed ChatGPT MCP snapshot remains separately labeled pre-PR and
Colab-visible; no live behavior was inferred from source. Repository-state
focused tests and `git diff --check` pass. Exact-head GitHub Actions pass for
STATUS commit `9f19a05f142663fcfdb0e7c571fca71f3f32ce69`: CI `46621141999`,
provider/Gateway contracts `46621141411`, and Project bridge `46621141960`.

# 2026-12-01 — A303: make the RunPod endpoint catalog-owned

The RunPod endpoint ID was embedded in the Modal adapter and separately
configured as a Sites environment variable. A mismatch made the route unusable
only when provider endpoint evidence was checked. Added the fixed endpoint ID
to `workloads/provider-catalog.json`, the existing cross-runtime provider
registry source, and switched Worker configuration plus Modal relay paths to
the generated route value. Removed the redundant Sites binding, its ownership
entry, test fixtures, and setup documentation. The repository-state policy
still records the endpoint as an independent approval/resource fact; a test
now rejects drift between that policy and the runtime catalog. No RunPod API,
credential, endpoint, budget, or execution state was accessed or changed.

Validation: Sites `npm test` passes (12 script tests, 296 Worker tests); 23
Modal relay, packaging, and configuration-ownership tests pass; five repository
state tests pass; `npm run build` and `git diff --check` pass. Worker graph:
102 reachable modules, 372 edges, acyclic. Exact-head GitHub Actions pass for
commit `7f6e4ad316f5dddf9005d062045101ca35c0119d`: CI `46620374620`,
provider/Gateway contracts `46620374636`, and Project bridge `46620374568`.

# 2026-12-01 — A302: make MAP execution identity cross-runtime canonical

The Worker plan still hardcoded `gpu-control-map-training/train_map` while
Modal derived it from Python configuration. Added
`contracts/map-training-identity.json` as the authority for the MAP app,
training/checkpoint functions, and two volumes; generation emits Worker and
Modal modules, and both runtimes now consume the generated provider identity.
The Modal function image explicitly includes the generated module. Added
freshness and cross-runtime identity tests, updated ADRs 0062 and 0168, and
recorded the current Worker graph as 102 modules and 371 edges. No hosted Modal
resources were read or changed.

Validation: Sites `npm test` passes (12 script tests, 296 Worker tests); MAP
Modal/backend packaging/configuration focused tests pass (34 tests) with the
CI-pinned Modal SDK and pytest. `npm run build` and `git diff --check` pass.
Exact-head GitHub Actions pass for code commit
`0c7c4febb0a5583991c59894de87d37b0447bbd6`: CI `46618323617`, provider/Gateway
contracts `46618323691`, and Project bridge `46618323652`.

# 2026-12-01 — A301: centralize the MAP corpus volume identity

The MAP app, training/checkpoint functions, provider resource ID, and
checkpoint volume were already owned by `map_training_configuration.py`, but
the corpus volume name remained inline in `map_training_app.py`. Added
`MAP_CORPUS_VOLUME_NAME` beside the other MAP resource identities, switched
the app declaration to consume it, and extended the ownership regression to
reject a repeated literal. Updated the configuration ownership inventory and
recorded ADR 0168. This confirms source identity only; it does not verify the
Modal account's resource inventory or volume contents.

Validation: focused MAP provider and configuration-ownership tests pass
19/19 with the CI-pinned Modal SDK and pytest. Exact-head CI passed for source
commit `99814c405c7b5d9998af0af898815e0186445e03`: CI `46616352116`,
provider/Gateway contracts `46616352061`, and Project bridge `46616352257`.
No Modal account, secret, volume, admission, or experiment was accessed or
changed.

# 2026-12-01 — A300: remove the unused mixed Gateway environment template

Removed `gateway/.env.example`, an API-labelled but mixed template that
duplicated settings now owned by process-specific files under
`gateway/deploy/`. Repository search found no current Compose, deployment-unit,
or operator-runbook consumer; the only path mentions are historical planning
records. The deployment contract test now fails if this obsolete file returns.
No runtime setting, credential, or hosted service was changed. The remaining
A11 inventory for Gateway, Modal, Sites deployment manifests, and CI-only
configuration remains open.

Validation: Gateway deployment and configuration-ownership tests pass 38/38
in a temporary Python 3.12 environment installed from the repository's pinned
Gateway test requirements. The default local Python lacked the Gateway test
dependencies, so no project environment was modified.

# 2026-12-01 — A299: refresh the candidate Worker graph snapshot

Re-ran the repository's Worker architecture and dependency graph checks at
PR #81 head. The candidate contains 101 reachable runtime modules and 370
static import edges, with no cycles. Updated the repository map to the current
product-code head `c9170fd9` and accounted for the five runtime modules added
alongside the 14 retired Colab runtime modules removed since the PR #72 base.
This is a source architecture measurement only; it says nothing about the
deployed Worker or provider availability.

Validation: `node scripts/check-worker-architecture.mjs` passes; an independent
graph count reports 101 runtime modules, 101 reachable modules, and 370 edges.
The current docs-only PR head `e760c2ee134d9d69aecf6b4036a99c4ba8ec3409`
has successful exact-head CI (runs `46613079869`, `46613079870`, and
`46613079468`). PR #81 remains Draft, open, unmerged, and undeployed.

# 2026-12-01 — A298: persist terminal ZeroGPU results first seen during polling

Reviewing the completion callback's call sites showed that an initial
`/evaluate` or explicit `experiment_reconcile` could persist a terminal
receipt, but a normal `experiment_status`/`experiment_result` poll that first
observed terminal state did not publish it. Sites now re-derives the existing
run-bound capability for eligible submitted HF runs until a durable receipt
exists, and the adapter publishes fresh terminal `/status` responses through
the same callback. The bearer is not stored in the provider handle or exposed
to MCP. Existing D1 ownership, receipt CAS, result normalization, and cleanup
separation remain authoritative. Added Worker-to-adapter capability and
terminal status-poll regressions. See ADR 0167.

Validation: Sites suite 296/296; focused delegated lifecycle integration
12/12; focused provider adapter and ZeroGPU backend tests pass; the complete
CI provider/Gateway pytest set passes locally in the temporary pinned test
environment; D1 forward migration, Worker build, and artifact validation pass.
Independent read-only security review found no issues. Exact-head CI passed on
source head `c9170fd9e22107792900a93468a8d5dc7bcedf60`: CI run `46612785910`,
provider/Gateway contracts run `46612785909`, and Project bridge run
`46612785943`. No provider calls,
experiments, credentials, budgets, admissions, production migration, or
deployment changed. PR #81 remains Draft, unmerged, and undeployed.

# 2026-12-01 — A297: align ZeroGPU regression fixture and exact-head CI

The first exact-head CI run for A296 exposed one existing Gateway ZeroGPU
backend fixture that omitted the newly required completion capability. Updated
the fixture with a deterministic run-bound request ID, test capability, and
bounded expiry; no runtime behavior changed. CI then passed for the exact head
`02c74ddad76cfe79bf99afc4c38ce746913df31e`: CI run `46610543892`,
provider/Gateway contracts run `46610544052`, and Project bridge run
`46610543914`. The changed Gateway-owned provider runtime test passed in the
provider/Gateway workflow. Re-ran the complete provider/Gateway pytest command
locally with the workflow's `--noconftest` mode in a temporary venv populated
from `requirements-provider-test.txt`; it passed. A first plain pytest
invocation loaded Gateway's conftest and failed because this checkout lacks
PyJWT; that is not the CI invocation, and no project environment was changed.
No provider calls, experiments, credentials, budgets, admissions, production
migration, or deployment changed. PR #81 remains Draft, unmerged, and
undeployed.

# 2026-12-01 — A296: persist ZeroGPU completion on the existing run ledger

Implemented the A295 durability proposal without adding another run table or
changing the pinned Space API. Sites derives an owner/run/fingerprint/request-
bound capability from the existing domain-separated adapter HMAC key, stores
only its digest on the existing delegated-plan row, and accepts a bounded
write-once completion receipt through a fixed callback. The trusted Modal
adapter posts only after the Space evaluation API returns. Later status reads
pass the D1 receipt into the existing Python result normalizer. The callback
cannot assert cleanup; missing, expired, or conflicting receipts keep the run
unresolved and never trigger a replacement submit.

Validation: full Sites suite 295/295; Worker dependency graph and generated
contract checks pass; D1 forward-migration test passes; focused Modal provider
adapter and ZeroGPU suites pass 33/33. The attempted full Modal test directory
could not collect because this local environment lacks the `modal` Python
package; no dependency was installed. No provider calls, external experiments,
credentials, budgets, admissions, production migration, or deployment changed.
Independent review found a redirect exfiltration path and public invalid-token
D1 read amplification; both were fixed, with focused 307/308 and zero-D1-read
regressions. Follow-up independent security review found both findings fixed
and no additional issues. Exact-head CI is pending. Source-only; PR #81
remains Draft, unmerged, and undeployed. See ADR 0166.

# 2026-12-01 — A294: guide agents through unresolved run status

The `experiment_status` MCP description now gives an explicit recovery path for
`PROVIDER_STATE_UNAVAILABLE`: keep the existing run identity, retry status or
reconcile, and never submit a replacement. A tool-contract regression guards
the guidance. This improves chat recovery without claiming that a lost
ZeroGPU receipt can be reconstructed. Focused MCP contract tests pass (6/6).
No provider call, deployment, credential, budget, or account setting changed.

# 2026-12-01 — A293: preserve typed ZeroGPU state error in the submit journal

The asynchronous provider submit worker already kept a ZeroGPU receipt-loss
outcome uncertain and never resubmitted it, but stored the generic
`provider_operation_failed` code. The existing safe error projection now
retains `provider_state_unavailable`; a regression verifies the submit journal
stores that code and remains uncertain after a lost receipt. See ADR 0164.

Focused submit-journal and adapter classification tests pass (41/41). No
provider operation, deployment, account or credential was changed.

# 2026-12-01 — A292: preserve uncertain Hugging Face ZeroGPU state

The approved ZeroGPU Space stores receipts only in process memory. A restart
made `/status` report a missing request as `failed`, and `/cancel` wrote a
`cancelled` marker without stopping a GPU evaluation. The Space now reports a
missing receipt as `unknown`; the Modal adapter maps that to a bounded
`PROVIDER_STATE_UNAVAILABLE` error, leaving the persisted run nonterminal and
preventing an automatic replacement submission. Hugging Face ZeroGPU
cancellation is now explicitly blocked, and the registry advertises its
status-only lifecycle. The compatibility endpoint returns `unsupported`
without mutating run state. See ADR 0163.

The ZeroGPU app and missing-receipt adapter regressions pass. The full
Sites/Worker suite passes (292/292); the repository Python suite passes (738
passed, 1 skipped, 5 subtests); and the provider-runtime/adapter CI selection
passes, including the updated Hugging Face cancellation contract. Worker
architecture, build, artifact validation, D1 forward-migration validation,
generated bindings, and `git diff --check` pass. Commit `24c2c1df` is pushed to
Draft PR #81; all nine exact-head CI checks pass (Actions runs `46600044047`,
`46600044078`, `46600044096`). No provider operation, deployment, account or
secret change occurred.

# 2026-12-01 — A291: centralize training cancellation eligibility

The owner-training projection and delegated status path maintained separate
cancel-eligible state checks. Moving `cancel_requested` out of the cancellable
set exposed a regression: the owner projection returned no next action, so it
could not continue polling the same cancellation. The canonical lifecycle
contract now owns the cancellable set, validates it as a subset of provider
observations, and generates Worker/Modal bindings. Pollable states derive from
the canonical reconciliation states minus terminal states. `cancel_requested`
now exposes status polling only; `staging` and `running` expose status and
cancel. See ADR 0162.

Focused Worker state and lifecycle tests pass (23/23); Modal lifecycle-contract
binding passes (17/17). Full Sites suite passes (292/292), repository Python
suite passes (736 passed, 1 skipped, 5 subtests), and full Modal adapter suite
passes (193/193). Worker build, artifact validation, D1 forward-migration
checks, generated-contract checks, and `git diff --check` pass. Exact-head CI
and project status refresh are pending. No provider or account state changed.

# 2026-12-01 — A290: centralize training reconciliation order

The stale-response recovery branch in `training_tools.js` contained its own
rank map for dispatch/observation/cleanup/terminal progress. This was separate
from the lifecycle contract already used by training persistence. Added an
explicit `training_reconciliation_states`/`training_reconciliation_order`
contract, generated Worker and Modal bindings, and changed conflict handling to
use that order. `uncertain` remains deliberately incomparable; terminal states
share the final rank. Existing concurrent terminal and conflicting-terminal
tests still pass. No schema, provider, account, budget, or deployment changed.
See ADR 0161.

Generator freshness, Worker persistence tests and training lifecycle tests pass
(20/20); Modal provider runtime tests pass (17/17). Full Sites tests pass
(291/291), repository Python tests pass (736 passed, 1 skipped, 5 subtests),
and the complete Modal adapter suite passes. Worker build, artifact validation,
D1 forward-migration checks, and `git diff --check` pass. Independent review,
commit, push, and exact-head CI are pending.

# 2026-12-01 — A289: derive training readiness from Modal assessment

A read-only capabilities response showed contradictory owner-training budget
readiness: the shared policy envelope was `ready` while the lane's Modal budget
assessment was `unavailable`, yet `provider_budget_policy_ready` was true. The
source used two authorities for that field. It now derives the field from the
same validated Modal assessment used by the lane budget projection and prepare
gate. A regression supplies a ready envelope without a valid Modal budget row
and requires the owner-training lane to remain unavailable. This is a
fail-closed source correction; no configuration was changed. See ADR 0160.

Focused capability tests pass (6/6); the full Sites suite passes (291/291),
Worker graph remains acyclic with 100 reachable modules, build/artifact
validation and D1 forward-migration checks pass, and Modal adapter tests pass
(26/26). Independent review found no issue. Exact-head CI remains pending.

# 2026-12-01 — A288: preserve legacy terminal training evidence

A targeted regression using the legacy storage shape reproduced the reported
inconsistency: a terminal success in `provider_result_json`, without an
observation or `cleanup_confirmed_at`, projected as `dispatching` with unknown
cleanup. The shared training projection now recognizes a valid terminal result
as state evidence. Without independent cleanup confirmation it reports
`cleanup_pending`, preserves `execution_state` and cleanup evidence in both
list and exact status, and never exposes checkpoint/result fields. No database
migration or provider call is needed. See ADR 0159.

Targeted regression and training lifecycle tests passed (14/14); the full Sites
suite passed (290/290), Worker graph remained acyclic with 100 reachable
modules, build/artifact validation and D1 forward-migration checks passed, and
Modal adapter tests passed (26/26). Independent review found and verified a
fix for the case where legacy result JSON claimed cleanup confirmation without
the independent database marker. All nine exact-head checks passed on the
A288 implementation commit `bede7a82` (Actions runs `46593442274`,
`46593442314`, `46593442344`).

# 2026-12-01 — A287: classify public run terminal states

Source audit found a second terminal category in the delegated response
fallback: public `expired` was grouped inline with provider terminal states.
Those concepts differ because providers report `succeeded`, `failed`, and
`cancelled`; the Sites control plane owns `expired`. The canonical lifecycle
JSON now partitions all public run states into explicit terminal and
nonterminal sets, separate from provider observation partitions. Worker and
Modal bindings are generated from it, and the delegated fallback uses the
public terminal set. The generator checks disjoint/exhaustive membership and
keeps training terminal states inside the public terminal set. The source guard
also prevents duplicate public terminal arrays/SQL lists. See ADR 0158.

Targeted lifecycle and guard tests passed (11/11), full Sites suite passed
(289/289), generator freshness, build, artifact validation, and D1 migration
checks passed, and the Modal adapter suite passed (26/26). Independent review
found no concrete issue. No provider execution, deployment, or credential
change was performed.

# 2026-12-01 — A286: use one provider terminal-and-cleanup policy

Provider terminal literals were duplicated in delegated artifact/result
eligibility, run-list availability, Modal GPU lease release, RunPod lease
recovery, cancellation, RunPod SQL lease-release checks, and reconciliation
selection. These decisions now use
`runCleanupConfirmedAfterTerminal`, which reads the generated lifecycle
contract through `run_output_policy.js`; SQL predicates bind the generated
terminal states. A static Worker graph guard rejects duplicate terminal arrays
and SQL `IN` lists, including order changes, comments and trailing commas.
Training lifecycle state stays separate. The current provider-state behavior
is unchanged; the edit only consolidates policy ownership. No provider was
contacted or mutated. See ADR 0157.

Focused provider lifecycle/RunPod/read-model suites pass 45/45; full Sites suite
passes 289/289; guard tests pass 2/2; architecture graph is acyclic with 100
runtime modules; build, artifact/contract validation, D1 forward-migration
checks, Modal adapter tests 26/26, and `git diff --check` pass. Independent
read-only review found no issue; it verified both SQL placeholder/bind orders
and the widened guard forms. All nine exact-head CI checks pass on
`921d89a19c6d7b01b31a35c1001a84f736327d9a` (Actions runs `46590559527`,
`46590559495`, `46590559570`).

# 2026-12-01 — A285: gate R2 artifact reads on successful cleanup

The read-path audit found a bypass: direct `experiment_artifact` read verified
the owner, immutable metadata and checksum, but selected no cleanup state and
accepted any `succeeded` row with artifact metadata. A regression reproduced
the R2 read while cleanup was pending. The artifact reader now selects cleanup
state and consumes `successfulRunOutputAvailable`, the same predicate as status
and list. The request is blocked before R2 access unless execution succeeded
and cleanup is confirmed. Owner binding and full-object checksum verification
remain intact; no provider or stored object is mutated. See ADR 0156.

Focused artifact tests pass 7/7; full Sites suite passes 289/289; build,
contract/artifact validation, D1 forward-migration checks, Modal adapter tests,
and `git diff --check` pass. Independent source review found no issue. All nine
exact-head CI checks pass on `ecc4b8ef9a1dad7360cf52377e8597eb44d95dcb`
(Actions runs `46589029882`, `46589029867`, `46589029859`).

# 2026-12-01 — A284: require terminal cleanup before exposing local outputs

A focused regression reproduced an inconsistent D1 row (`state=running`,
`cleanup_state=confirmed`) where `experiment_status` returned its saved result and
artifact reference. The read path now shares terminal-cleanup policy with
`experiment_list`; active provider observations cannot expose results, successful
output/artifact availability requires `succeeded` plus confirmed cleanup, and
confirmed terminal failure diagnostics remain available without exposing
artifacts. An independent review found that deriving terminal states as
"observations minus running" could make future nonterminal states fail open.
The shared JSON now explicitly partitions terminal and nonterminal provider
observations; its generator and Worker/Modal bindings reject unclassified
states. Follow-up review found no further issue. The projection does not contact
or mutate a provider.

The focused suite passes 11/11, the complete Sites suite passes 288/288, and
the Modal adapter suite passes 26/26. The Worker graph is acyclic with 100
reachable modules; build, artifact/contract validation, D1 forward-migration
validation, and `git diff --check` pass. All nine exact-head CI checks pass on
documentation head `a9a0af4f810ea9e12c8bad20507b0ac421a76b3e` (Actions runs
`46588180651`, `46588180687`, `46588180661`). No provider call, experiment,
credential, budget, admission, migration application, or deployment was
performed. See ADR 0155.

# 2026-12-01 — A283: centralize retired-provider compatibility policy

The retired Colab provider/workload IDs and old tool names were duplicated
across the MCP entrypoint, experiment routers, and historical read projections.
Added `retired_provider_policy.js` as the single owner, reused its predicates
for the external rejection boundary and internal fail-closed guards, and made
historical result/artifact readers use the same IDs. A Worker architecture
check now rejects duplicate runtime literals outside that policy owner.

Baseline focused suites passed 16/16 before the change. Post-change focused
suites pass 18/18; the complete Sites suite passes 287/287; the Worker graph is
acyclic across 99 reachable runtime modules; build, artifact/contract validation,
D1 forward-migration checks, and `git diff --check` pass. All nine exact-head
checks pass at source `ca509946eca5e4a7de12b5c38d67f0e525a866c1`: Project bridge
run `46586075743`, CI run `46586075750`, and provider/Gateway contracts run
`46586075801`. Independent source review found no high- or medium-severity issue; it did not inspect hosted state
or provider resources, and the architecture guard is a source-text check. No
provider call, experiment, credential, budget, admission, migration application,
or deploy was performed. See ADR 0154.

# 2026-12-01 — Refresh production evidence for Colab retirement and training state

Read the connected ChatGPT GPU Control tool registry, `experiment_capabilities`,
`experiment_list`, and `training_list` at 2026-12-01 04:53 UTC. The deployed
registry still exposes four Colab connection/capability tools and old Colab
references in capability, prepare, reconcile, and list contracts. The live
capability response reports Colab disabled, but the MCP surface is stale. The
first 50 experiment rows include another page. Four persisted owner-selected
training dispatches remain `dispatching` with cleanup `unknown`; no status call
was made because it can delegate provider reconciliation, so provider state
and actual resource cleanup remain unknown. The same capabilities response
reports ready Modal budget values while its owner-training subsection says
`budget_policy.state=unavailable`; GitHub App and owner runtime profile are
not configured. Modal GPU admission remains disabled. The capabilities tool
may call a billable Modal control function; actual charges were not inspected.

No run, provider resource, credential, budget, admission, migration, or
deployment was changed. This is a live-state evidence refresh, not proof that
the candidate has been deployed or that historical resources are absent. See
the current snapshot in `docs/STATUS.md`.

# 2026-12-01 — A282: require terminal state for retired-provider results

The historical Colab compatibility path could report a nested saved result as
available when cleanup was marked confirmed even though the persisted provider
state was still `running`. It now exposes a historical result only when the
persisted run is terminal, cleanup is confirmed, and a result payload exists.
The status availability bit uses the same predicate; active runs remain
pollable, and no Google/provider call is made. Added an ADR, backlog entry, and
a regression case covering a cleanup-confirmed but still-running record.

Validation: focused delegated lifecycle suite passes 11/11; the complete Sites
suite passes 285/285; Worker graph is acyclic across 98 runtime modules; build
copies all 98 modules; D1 forward-migration tests pass; and `git diff --check`
passes. No provider call, experiment, credential, budget, admission setting,
migration, or deployment changed. See ADR 0151.

# 2026-12-01 — A281: gate result and artifact visibility on terminal cleanup

**Finding:** a provider may return a result-shaped payload while its run is
still active. The Modal adapter forwarded that payload through
`experiment_result`, while the local run list/status and delegated list/artifact
paths did not consistently require terminal cleanup before advertising or
returning saved result data.

**Change:** active Modal-adapter status replies now expose state and cleanup
metadata without forwarding provider result payloads. The adapter and Sites
both reject `experiment_result` until a terminal state and confirmed cleanup.
Local status withholds stored results/artifact references while cleanup is
unknown, and both local/delegated lists set `result_available` only after
cleanup confirmation. Delegated and historical Colab artifact reads stop
before provider/R2 access unless the same saved run is terminal and clean.
Status polling remains available on the existing run.

**Validation:** the full Sites suite passes (285/285), including result/list/
artifact lifecycle regressions; the provider adapter and offline Kaggle/HF
contract suite passes. No experiment, provider call, credential, budget,
admission, migration, or deployment changed. See ADR 0150.

# 2026-12-01 — A280: isolate the retired Colab artifact reader

After Colab retirement, the generic `run_artifacts.js` module still exposed a
Colab-key-only reader under a provider-neutral name and retained an exported
writer with no repository callers. Renamed the reader to
`readVerifiedColabHistoryArtifactChunk`, deleted the dead writer, and added a
regression test that rejects an active `runs/...` key before R2 access. Raw R2
operations remain centralized in `run_artifacts.js`; historical reads remain
owner-bound, read-only, checksum-verified, and migration-compatible.

Validation: focused artifact suites pass (7/7); the full Sites suite passes
(281/281); Worker graph remains acyclic/reachable at 98 modules; generated
contracts, architecture checks, and `git diff --check` pass. No provider,
credential, budget, admission, migration, deployment, or live run changed.
Exact-head CI is pending. See ADR 0149.

# 2026-12-01 — A279: preserve cleanup evidence across conflicting observations

Independent review of the lifecycle contract found a missing generator check
that training cleanup states remain within the public cleanup set; added that
guard. A further review of A277's result merge found that `confirmed` and
`not_required` share a lifecycle rank, so a same-terminal late response could
replace one with the other. The writer now preserves existing cleanup evidence
when an incoming observation is weaker or conflicts at equal rank, including
when execution state advances, while retaining compatible result enrichment.
Added regression coverage for weaker cleanup on terminal state advance and for
both directions of the equal-rank conflict.

Validation: focused provider observation and delegated lifecycle suites pass
(17 tests); full Sites suite passes (280 tests); D1 forward-migration
validation, build, Worker graph (98 modules), artifact validation, generated
contract checks, and `git diff --check` pass. All nine exact-head CI checks pass
at `11822935597ebf3dd3c445f4a78cd4a424aacd1b` (Actions runs `46572828574`,
`46572828471`, `46572828513`). Scoped independent read-only review found no
significant issues. No provider execution, live run, credential, budget,
admission, migration, or deployment changed. See ADR 0148.

# 2026-12-01 — A278: keep lifecycle ordering in the shared contract

Lifecycle state sets already came from one generated contract, but provider
state/cleanup ordering and owner-training observation/cleanup ordering were
redeclared in three Worker modules. Moved those values into the canonical JSON
contract and generate the maps for Worker and Modal runtimes. Training
terminal, observation, and cleanup state sets now also share that contract;
distinct state domains and transition logic remain separate.

Validation: full Sites suite passes (279 tests); D1 forward-migration
validation, build, Worker graph (98 modules), artifact validation, generated
contract checks, and `git diff --check` pass. All nine exact-head CI checks
pass at `f2eb09b327192a601312f8bfb0ed2e77248a1fe9` (Actions runs
`46571896978`, `46571896985`, `46571896983`). No state schema, provider API,
credential, budget, admission, deployment, or live run changed. See ADR 0147.

# 2026-12-01 — A277: keep delegated provider observations monotonic

The shared delegated-provider observation writer previously overwrote its D1
state and full response with each arrival. Overlapping retries/polls could let
a late `queued` or `running` reply replace terminal state, stronger cleanup
evidence, or a saved result; the MCP call also returned that stale payload.
The writer now chooses a monotonic observation and updates it with a bounded
owner-bound D1 compare-and-set loop. Same-terminal cleanup confirmation may
advance, but conflicting terminal states are rejected. Existing results are
preserved across less complete status responses, newly returned result fields
are added without replacing saved values, and specific provider handles can
upgrade the deterministic Modal transport handle. Submit/status/cancel return
the persisted projection; repeated CAS conflicts fail closed.

Validation: provider observation and delegated lifecycle suites pass (16 tests)
including stale queued/running responses, cleanup upgrades, conflicting
terminal states, retained result data, provider-handle recovery, and bounded
response-overflow rejection. Full Sites suite passes (279 tests); Worker graph
is acyclic across 98 modules; D1 forward-migration validation, build,
provider-plan/artifact validation, and `git diff --check` pass. All nine
exact-head CI checks pass at `80cfb80c4091c91198c04e15fafcc43d83acbf93`
(Actions runs `46570957864`, `46570957866`, `46570957892`). No provider calls,
credentials, budgets, admission, migrations, deployment, or live run changed.
See ADR 0146.

# 2026-12-01 — A276: release the reservation for a definite pre-allocation rejection

Modal owner-training submission reserves the run's approved cost ceiling
before the authenticated adapter call. When the adapter definitively refuses
before creating a dispatch claim because admission is disabled or
authorization expired, the run was marked blocked but its unused reservation
remained in the monthly ledger. The rejection and exact owner/run/fingerprint/
source reservation release now run in one D1 batch. This transition is
conditional on the absence of a provider observation, result, or confirmed
cleanup; a stale rejection returns the persisted run projection without
overwriting newer provider evidence. Uncertain dispatch continues to retain
its reservation. The common status/list projection reports cleanup as
`not_required` for this definite no-allocation outcome.

Validation: focused dispatch-claim and owner-training integration suites pass
(16 tests); full Sites suite passes (277 tests); Worker graph remains acyclic
across 98 modules; `git diff --check` passes. Exact-head CI is pending. No
provider call, credential, budget policy, admission setting, migration,
deployment, or live run changed. See ADR 0145.

# 2026-12-01 — A275: align ZeroGPU cancellation capability with the adapter

Compared the canonical workload registry, public `experiment_capabilities`,
MCP tool guidance, Modal adapter dispatch, and the approved Hugging Face Space
backend. The ZeroGPU backend verifies and calls the revision-pinned `/cancel`
endpoint and then exposes terminal state through `/status`, but the workload
registry told agents that the route was status-only. Corrected the canonical
metadata, regenerated Worker and Modal registry modules, and clarified that
cancellation support varies by workload, status-only routes return
`CANCELLATION_UNSUPPORTED`, and a pending response is not proof of termination.
Added assertions for Kaggle's status-only behavior and ZeroGPU's verified
cancel/status lifecycle.

Validation: focused capability and MCP-contract tests pass (11); full-suite
Sites suite passes (273); Worker graph remains acyclic at 98 reachable
modules; D1 forward migration tests pass; build copies all 98 modules;
provider-plan and artifact validation pass. All nine exact-head CI checks pass
at source `ac52486513f9782c936c2cff6bb1a61b5a7b1eba` (Actions runs
`46568004101`, `46568003851`, `46568003887`). No Hugging Face or Kaggle
requests, experiments, credentials, budgets, admission settings, migrations,
or deployed resources changed.

# 2026-12-01 — A274: distinguish adapter response defects from outages

The public MCP error mapper previously collapsed malformed, mismatched, and
oversized authenticated adapter responses into the generic delegation-failure
code. Added the bounded stable code `PROVIDER_ADAPTER_RESPONSE_INVALID` for
those contract failures. Connection/configuration failures remain
`PROVIDER_ADAPTER_UNAVAILABLE`, authentication remains
`PROVIDER_ADAPTER_AUTH_FAILED`, timeouts remain distinct, and provider execution,
cleanup, and artifact failures keep their existing categories. Regression tests
cover the malformed and oversized response mappings without exposing provider
response text.

Focused mapping and signed adapter transport tests pass (11); full Sites suite
passes (273); Worker graph remains acyclic at 98 reachable modules; D1 forward
migration tests pass; build copies all 98 modules; provider-plan and artifact
validation pass. All nine exact-head CI checks pass at source
`27c841e97759a7f904645b4e11a8a7cac314e098` (Actions runs `46567075260`,
`46567075192`, `46567075149`). This source change improves diagnosis for
future failures; without fresh live diagnostics it does not identify the cause
of any historical `GATEWAY_DELEGATION_FAILED`. No provider, credential, budget,
admission, migration, deployment, or run state changed.

# 2026-12-01 — A273: make owner-training status reconciliation monotonic

Addressed three state-boundary failures in the owner-selected training poll:
nonterminal provider payloads no longer expose checkpoint, artifact, metrics,
or log fields before terminal cleanup is durably confirmed; concurrent polls
cannot regress the persisted execution stage or cleanup evidence; and a stale
poll that loses its compare-and-set returns the latest D1 projection when that
projection has advanced or already reached a terminal state. Terminal results
also preserve stronger prior cleanup evidence and reject conflicting terminal
execution states. Added regression coverage for cleanup-pending recovery,
conflicting concurrent terminal results, private-field suppression, and both
stale nonterminal and terminal polls.

Validation: focused owner-training lifecycle tests pass (13); full Sites suite
passes (273); Worker graph remains acyclic at 98 reachable modules; D1 forward
migration tests pass; build copies all 98 modules; generated provider-plan and
artifact validation pass; `git diff --check` passes. No provider calls,
experiments, credentials, budgets, admission settings, migrations, or deployed
resources changed. All nine exact-head CI checks pass at source
`485e91b2a5a412d31bf41de05949152c49949877` (Actions runs `46566302644`,
`46566302610`, `46566302695`). A3 remains open for cross-provider durable
journal and unattended recovery gaps.

# 2026-12-01 — A272: correct the candidate Worker graph measurement

Re-ran `check-worker-architecture.mjs` in detached worktrees for PR #72 base
`eac60eaa6bfbf0088a5a9392ece840a17afa8810` and PR #81 source
`c15b776a4dc1f0c3048eaa3233e03e571608afb2`. The guard reports 110 modules /
409 edges at the base and 98 modules / 345 edges at the candidate; both are
acyclic. The source diff removes 14 Colab-specific runtime modules and adds
`retired_colab_history.js` plus `training_run_projection.js`, for a net
reduction of 12. Corrected the
architecture map's candidate count and replaced the incorrect “13 removed”
claim with the audited accounting.

Validation: both exact-revision graph checks pass; full Sites suite passes
(269 tests) at the candidate source, D1 forward-migration tests pass, changed
graph/source facts were cross-checked with Git's base-to-candidate diff, and
`git diff --check` passes. No product code, provider, credential, budget,
admission, deployment, migration, or experiment state changed.

# 2026-12-01 — A271: describe explicit multi-provider reconciliation accurately

Corrected the combined delegated-provider/RunPod reconciliation summary. The
`experiment_reconcile` MCP tool is called explicitly by the owner; saying it
was "Scheduled" implied a background scheduler that does not exist. Added a
two-provider regression test asserting the summary describes the explicit
operation without suggesting scheduled or background execution.

Validation: focused lifecycle integration test passes (10 tests); full Sites
suite passes (269 tests), Worker graph remains acyclic (98 modules), D1 forward
migrations pass, and `git diff --check` passes. All nine exact-head CI checks
pass at source `c15b776a` (Actions runs `46563240488`, `46563240277`,
`46563239480`). No provider calls, credentials, budgets, admission, deployment,
migration, or experiment state changed.

# 2026-12-01 — A270: align foundational architecture records with Colab retirement

Audited the foundational lifecycle, state-authority, conversation-first and
selected-repository records after A268. Marked the Colab provider plan as
superseded by ADR 0142, changed the removed journal implementation to
historical/past tense, and corrected the selected-repository status summary.
The four supported provider set and the distinction between Modal's source
implementation and its closed release gates are now explicit. Preserved the
historical PR #70 and journal evidence without treating it as current behavior.

Validation: reviewed each current-sounding Colab claim in the four documents
against ADR 0142 and the current source tree; relative Markdown links resolve;
`git diff --check` passes. No runtime, credentials, migration, deployment, or
provider state changed.

# 2026-12-01 — A269: align current status with PR #81 exact head

Updated the current release snapshot to identify PR #81's exact head
`dba03606f1557191a1c47951e6a3bdb586f8d706`, distinguish its A267 product-code
head from A268 documentation, and record all nine completed CI checks. The
historical production/tool-contract observations remain labelled as the last
recorded state and are not presented as live re-verification. This corrects the
stale `CI pending` entry without implying deployment or acceptance.

Validation: PR check diagnostics report nine successful checks on the exact
head; `git diff --check` passes. No code, runtime setting, provider,
credential, migration, deployment, or experiment state changed.

# 2026-12-01 — A268: correct active architecture references to retired Colab

The repository map claimed that an active Colab OAuth connection consumed the
shared Worker byte codec, and the architecture index described the old hosted
integration as current setup guidance. Corrected the map to list only the
remaining GitHub/MCP OAuth consumers, marked ADR 0010/0011 as superseded and
the implementation details ADRs as historical, and replaced 278 lines of
outdated Colab setup/runtime instructions with a short retirement record. It
retains the reason for retirement, decision links, preserved history/migrations,
and standalone-client boundary. The live production MCP remains separate and
may still expose stale Colab metadata until deployment.

Validation: manual cross-check against the current Worker import graph and
retirement ADR 0142; stale imperative-guide phrase checks, changed-Markdown
relative links, and `git diff --check` pass. Independent review confirmed the
retirement record and superseded ADR headers have no active setup guidance;
the review withdrew a false finding based on another revision. The Sites suite
passes (268); all nine exact-head checks pass at `dba03606` (Actions runs
`46560892782`, `46560892619`, `46560892600`). No code, runtime setting,
provider, credential, migration, deployment, or experiment state changed.

# 2026-12-01 — A267: make legacy Colab result visibility consistent

The retired Colab result decoder now has one owner in
`retired_colab_history.js` and is shared by `experiment_result` and
`experiment_list`. The list reports a saved result as available only when the
historical envelope is valid and cleanup is confirmed. A migrated-D1 fixture
verifies that confirmed and unknown-cleanup runs are listed differently while
preserving the historical row and owner scope.

Validation: focused list/result integration tests pass (17); full Sites suite
passes (268); Worker graph is acyclic across 98 modules; D1 forward-migration
validation, build, artifact validation, and `git diff --check` pass.
Independent read-only review found no issues. All nine exact-head checks pass
at `7abcb7bc` (Actions runs `46558789943`, `46558789971`, `46558789973`). No
provider calls, credentials, budgets, admission, deployments, migrations, or
experiment state changed. See ADR 0144.

# 2026-12-01 — A266: read the historical flattened Colab result envelope

An independent review found that the removed Colab lifecycle had persisted
successful result fields directly inside `machine_state`, while the retired
reader only recognized nested `result` objects. Added a bounded legacy
projection that requires the owner-bound plan's run ID, provider, workload,
terminal state, and cleanup evidence to match; it returns only an explicit
allowlist. A regression fixture uses the exact old envelope shape and verifies
that no provider is contacted and internal/future fields are not returned.

Validation: focused delegated lifecycle tests pass (8); full Sites suite passes
(267); Worker graph is acyclic across 98 runtime modules; D1 forward-migration
validation, build, and artifact validation pass. Independent review and
exact-head CI are pending. No provider calls, credentials, budgets, admission,
deployments, migrations, or experiment state changed. See ADR 0144.

# 2026-12-01 — A262: give training state projection one authority

Moved parsing and precedence for persisted provider results, observations,
and cleanup evidence into pure `projectTrainingRun`. Both `training_status`
and `training_list` consume the same projection; each keeps only its own
non-provider fallback behavior. Added a migrated-D1 regression test comparing
both interfaces through `dispatching`, `running`, `cleanup_pending`, and a
cleanup-confirmed failed result.

Validation: focused owner-training tests pass (11); full Sites suite passes
(265); Worker graph is acyclic across 98 runtime modules; D1 forward-migration
validation, build, artifact validation, and `git diff --check` pass. Independent
read-only review found no significant or moderate issues; it noted that
expiry/dispatch-rejection parity is not separately tested, while those fallback
paths are unchanged. Exact-head CI passes at source commit `df58c05f`
(Actions runs `46554035212`, `46554035238`, `46554035252`). No provider calls, credentials,
budgets, admission, deployments, migrations, or experiment state changed. See
ADR 0143.

# 2026-12-01 — A265: preserve rejected-run reason in status responses

After A264, the list and status state/reason matched, but the status response's
top-level `blocking_reason` still returned null and its human summary was
generic. The exact-submit response had the right reason, so a later status read
lost the agent-facing explanation. Status now returns the saved rejection code
as `blocking_reason` and provides a concise summary for the two server-written
rejection values. The migrated-D1 test checks state, machine reason, top-level
reason, and summary together.

Validation: focused owner-training tests pass (12); full Sites suite passes
(266); Worker graph is acyclic across 98 runtime modules; D1 forward-migration
validation, build, artifact validation, and `git diff --check` pass. Independent
read-only review found no issue. Exact-head CI passes at `411e9acc`
(Actions runs `46556754128`, `46556754106`, `46556754150`). No provider calls,
live-run reads, credentials, budgets, admission, deployments, migrations, or
experiment state changed. See ADR 0143.

# 2026-12-01 — A263: share the terminal training-state set

Kept the terminal-state set private to the persisted-state projection owner
and exposed the `isTerminalTrainingState` predicate for result validation and
observation transitions. This removes the duplicate lifecycle vocabulary
without allowing importers to mutate the set or merging distinct
responsibilities.

Validation so far: full Sites suite passes (265); Worker graph is acyclic across
98 runtime modules; D1 forward-migration validation, build, artifact validation,
and `git diff --check` pass. The first independent review found and prompted
closure of a mutable-export concern. Confirmation review found that the private
Set and boolean predicate preserve the existing state vocabulary and behavior.
Exact-head CI passes at source commit `c88414bd`
(Actions runs `46554705122`, `46554705196`, `46554704944`).
No provider calls, credentials, budgets, admission, deployments, migrations,
or experiment state changed. See ADR 0143.

# 2026-12-01 — A264: keep persisted dispatch rejections consistent in list/status

The first parity test prompted an audit of every owner-status fallback. That
found a concrete mismatch: `training_submit` persists an admission or
authorization rejection in `dispatch_rejection`; `training_status` returned
`blocked`, while `training_list` treated the same claimed row with no provider
observation as `dispatching`. Extended the shared projection to own the full
fallback order (provider evidence, cancellation, rejection, dispatch,
expiration, prepared), and selected the persisted cancellation/expiry/rejection
columns in the owner-filtered list query. The list now includes the bounded
rejection reason for a blocked row.

Validation: focused training tests pass (12); full Sites suite passes (266);
Worker graph is acyclic across 98 runtime modules; D1 forward-migration
validation, build, artifact validation, and `git diff --check` pass.
Independent read-only review found no blocking issues and verified the prior
status precedence, owner filter, and response redaction. Exact-head CI passes
at `7eb41b47` (Actions runs `46555641932`, `46555640599`, `46555640648`). No
provider calls or live-run reads, credentials,
budgets, admission, deployments, migrations, or experiment state changed. See
ADR 0143.

# 2026-12-01 — A261: retire Colab from the operator Skill

Removed active Colab setup and execution instructions from the GPU Control
operator Skill, removed the stale Colab reconciliation claim from its reference,
and replaced assertions that required those instructions with checks that the
Skill explicitly treats new Colab execution as retired. Historical runs remain
readable through owner-scoped tools; no Google account state is changed.

Validation: full Python suite passes (733 passed, 1 skipped, 5 subtests);
operator Skill contract tests pass (5); repository search confirms the retired
setup, execution and reconciliation instructions are absent; `git diff --check`
passes. Independent read-only review found no issues. No provider, Google
account, or runtime state changed.

# 2026-12-01 — A260: align architecture maps with retired Colab route

Updated the owner-selected experiment acceptance criteria to name Modal as the
only owner-selected execution route and explicitly exclude Colab. Removed the
stale fixed Worker-setting count from the repository architecture map; the
configuration inventory remains the authority for ownership and scope.

Validation: stale active-criteria wording is absent; Sites suite 264 passed;
Worker graph is acyclic across 97 runtime modules; D1 forward migration,
build, artifact validation, and `git diff --check` pass. No runtime behavior
changed. Independent read-only review of the two documentation/guard batches
found no issues; it is not a full PR Security Review. `docs/STATUS.md` now
points to the last fully verified candidate revision, with all nine checks
green and the separate Security Review still outstanding.

# 2026-12-01 — A259: retire Colab settings from active ownership

Removed the retired Google Colab OAuth/admission variables from the active
configuration ownership inventory and marked ADR 0022 superseded by ADR 0142.
The architecture check now rejects `GOOGLE_COLAB_*` setting reads in active
Worker modules. Historical migrations and run records remain untouched.

Validation: Sites suite 264 passed; Worker graph is acyclic across 97 runtime
modules; D1 forward migration passed; Sites build and artifact validation pass;
`git diff --check` passes. No live provider, credential, migration, admission,
budget, or deployment state changed.

# 2026-12-01 — A243: make Colab retirement authoritative

Removed the four hidden Colab tool schemas, descriptions, and stale read/write
annotation entries from the MCP contract. The server still rejects cached
legacy tool names and Colab execution requests with `PROVIDER_RETIRED`; old
owner-scoped run and artifact reads remain served by their read-only
compatibility boundary. Updated the architecture backlog so the prior hosted
Colab integration plan and its release gates are explicitly historical, not
future work. See ADR 0142.

Validation: the complete Sites test suite passes (264); the Worker graph is
acyclic across 97 runtime modules; generated registries and contracts pass;
`git diff --check` passes. All nine exact-head checks pass at
`8868a961b7106e4e7c793c1340da0bba799019a4`: Python 3.11/3.12/3.13, Sites
Worker and D1, Trusted reference container, Gateway, Gateway API, Gateway
PostgreSQL, and Project bridge (Actions runs `46547276936`, `46547277061`,
`46547277164`). No Google credential, runtime, session, migration, provider
configuration, budget, or admission setting was changed.

# 2026-12-01 — A242: give Gateway OAuth scopes one owner

Added `gpu_gateway.scopes` as the canonical Python Gateway scope catalog for
read, run, cancel, local `offline_access`, and consent descriptions. OIDC
discovery, local OAuth, MCP tool security metadata, HTTP consent, Sites
delegation, tool/service authorization and API checks now import those values.
A Gateway architecture test rejects duplicate scope literals. Existing OAuth,
MCP and delegated permission contracts are unchanged; the Sites Worker
`experiments:execute` persisted scope remains distinct.

Validation: Gateway suite 605 passed, 26 skipped; Python package-boundary
tests 29 passed; compileall and `git diff --check` pass. The Gateway graph is
acyclic at 60 modules / 176 explicit runtime edges. Source
`edfd4cf9` is pushed to PR #72; exact-head checks pass: CI `46504946763`,
Gateway contracts `46504946841`, Project bridge `46504947450`. No provider,
credential, budget, admission, deployment, or experiment state changed. See
ADR 0125.

# 2026-12-01 — A241: carry required OAuth scope as structured error data

`GatewayError` now carries optional `required_scope` metadata. The principal
authorization guard sets it and the shared HTTP policy emits the OAuth scope
challenge from that field, no longer parsing a human-readable message prefix.
The public code/status/message/body remain unchanged; MCP's tool-linking
challenge continues to use its tool-contract scope.

Validation: Gateway suite 604 passed, 26 skipped; focused HTTP-auth/service
tests passed; package-boundary tests 29 passed; compileall and
`git diff --check` pass. The Gateway graph is acyclic at 59 modules / 169
explicit runtime edges. Source `60ce031ff020a21d577efa06a9c071e278d8108f` is
pushed to PR #72; exact-head checks pass: CI `46503326581`, Gateway
contracts `46503326625`, Project bridge `46503326660`. No provider,
credential, budget, admission, deployment, or experiment state changed. See
ADR 0124.

# 2026-12-01 — A240: give shared Gateway HTTP policies one owner

Moved cross-route security headers, no-store behavior, SQLAlchemy failure
projection, and OAuth protected-resource challenges from `app.py` into
`gpu_gateway.http_policy.install_http_policies`. Application composition now
installs the single policy owner; route and domain error ownership is
unchanged. Added response regressions and an architecture contract.

Validation: Gateway suite 603 passed, 26 skipped; Python package-boundary
tests 29 passed; compileall, Gateway graph and `git diff --check` pass. The
Gateway graph is acyclic at 59 modules / 169 explicit runtime edges. Source
`ce5cfddfabf4092c29fbef1bb80dd16c50026f9a` is pushed to PR #72; exact-head CI
is running (CI `46502053802`, Project bridge `46502053786`, Gateway contracts
`46502053358`). No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0123.

# 2026-12-01 — A239: give browser tool HTTP routes one owner

Moved the local authenticated browser console's tool discovery, tool
invocation, and exact-plan approval endpoints from `app.py` into
`gpu_gateway.tools_http`. This is a real caller boundary:
`gateway/gpu_gateway/static/app.js` uses all three routes. The router delegates
authentication, bounded JSON decoding, canonical tool discovery, and service
operations to their existing owners. Added a route-owner architecture test and
shared the AST route-path scanner across the HTTP ownership checks.

Validation: Gateway suite 601 passed, 26 skipped; Python package-boundary tests
29 passed; compileall and `git diff --check` pass. The Gateway graph is acyclic
at 58 modules / 166 explicit runtime edges. Source
`1efc407013605880be2b5c8e8a805c209d4f1c9e` is pushed to PR #72. Exact-head
checks pass: CI `46500828939`, Gateway contracts `46500828980`, and Project
bridge `46500829074`. No provider, credential, budget, admission, deployment,
or experiment state changed. See ADR 0122.

# 2026-12-01 — A238: give Gateway Sites delegation HTTP one route owner

Moved the signed internal Sites tool endpoint from `app.py` into
`gpu_gateway.sites_http.create_sites_router`. The router owns the ordered HTTP
flow from bounded raw-body decoding through delegation verification,
submit-authorization consumption, principal selection and experiment API
dispatch. Cryptographic signature checks, replay-safe nonce persistence,
owner projection, and exact-plan authorization remain in
`sites_delegation.py`. Added an architecture contract that prevents duplicate
or misplaced route declarations.

Validation: Gateway suite 600 passed, 26 skipped; Python package-boundary tests
29 passed; compileall and `git diff --check` pass. The Gateway graph is acyclic
at 57 modules / 163 explicit runtime edges. Source
`ad07e5c1ef42501a89cb412467f11893b633fa98` is pushed to PR #72. Exact-head
checks pass: CI `46499826537`, Project bridge `46499825529`, and Gateway
contracts `46499825735`. No provider, credential, budget, admission,
deployment, or experiment state changed. See ADR 0121.

# 2026-12-01 — A237: give Gateway authentication HTTP routes one owner

Moved protected-resource metadata, login/setup/callback, local OAuth
discovery/registration/consent/token/revocation, browser session reads, and
logout from application composition into `gpu_gateway.auth_http`. The router
delegates protocol decisions to `Auth` and request decoding to the shared
`RequestBodyReader`; `app.py` composes it and keeps middleware, readiness,
health, MCP, tool, and Sites routes. Existing URL/method/response behavior is
preserved. Added a CI architecture contract requiring the complete auth route
set to have exactly this owner.

Validation: Gateway suite 599 passed, 26 skipped; Python package-boundary tests
pass; compileall and `git diff --check` pass. The Gateway graph is acyclic at
56 modules / 161 explicit runtime edges. Source
`f7433e150fd23ae0e8c597d30295e03c95db40a0` is pushed to PR #72. Exact-head
checks pass: CI `46498729491`, Project bridge `46498730065`, and Gateway
contracts `46498729563`. No provider, credential, budget, admission,
deployment, or experiment state changed. See ADR 0120.

# 2026-12-01 — A236: give Gateway request decoding one owner

Moved bounded request streaming, strict JSON decoding, JSON and form
content-type validation, duplicate form-field rejection, and error mapping
from `app.py` into `gpu_gateway.http_inputs.RequestBodyReader`. All JSON/form
routes now use that reader. MCP transport receives the reader directly instead
of an application-owned callback. Sites delegation obtains its exact signed
bytes and decoded JSON in one reader operation. The body limit, JSON duplicate
key/constant rejection, form uniqueness, error codes, and raw-byte signature
input are preserved. Added focused reader contracts to the explicit Gateway
CI invocation.

Validation: full Gateway suite, focused request-reader/HTTP-auth/ownership
tests, compileall, Gateway/core acyclicity and dependency-direction checks,
and `git diff --check` pass. The Gateway graph is acyclic at 55 modules / 158
explicit runtime edges. Source `4ccadeca7adaaadc5d798120fe0e1f9c95d7d30d` is
pushed to PR #72. After explicitly reloading the PR checks page, exact-head
workflows pass: CI `46497243939`, Project bridge `46497243934`, and Gateway
contracts `46497243960`. No provider, credential, budget, admission,
deployment, or experiment state changed. See ADR 0119.

# 2026-12-01 — A235: isolate Gateway MCP HTTP transport

Moved the Streamable HTTP `/mcp` request path out of `gpu_gateway.app` into
`gpu_gateway.mcp_transport.handle_mcp_request`. The new owner contains origin,
method and Accept checks, body-error mapping, bearer authentication,
ChatGPT-specific tool-linking challenges, protocol-header validation,
JSON-RPC dispatch and response projection. `app.py` now performs its shared
readiness guard and delegates the request. `protocol.py` remains the authority
for JSON-RPC and tool semantics. No public or external helper import changed.

Validation: the full Gateway suite passes; package-boundary acyclicity and
dependency-direction checks, compileall, and `git diff --check` pass. The
Gateway graph is acyclic at 54 modules / 155 explicit runtime edges. Source
`bc03fd892a642485373a5cd005025f4b09527430` is pushed to PR #72. After
explicitly reloading the PR checks page, exact-head workflows pass: CI
`46495952247`, Project bridge `46495952260`, and Gateway contracts
`46495952291`. No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0118.

# 2026-12-01 — A234: isolate Gateway readiness policy

Moved the readiness decision and response projection out of the nested HTTP
route in `gpu_gateway.app` into `gpu_gateway.readiness`. The new owner performs
the same database migration and heartbeat reads, provider/workload validation,
local CPU artifact-storage and admission checks, authentication check, and
response projection. The `/readyz` handler now delegates in one call. Existing
response keys, status codes, heartbeat boundary, error behavior, and
read-only/no-compute semantics are preserved. Tests patch dependencies at the
policy owner, and an AST regression keeps the route as a thin adapter.

Validation: full Gateway tests, focused readiness/ownership tests, compileall,
Gateway/core acyclicity and dependency-direction checks, and `git diff --check`
pass. The Gateway graph is acyclic at 53 modules / 150 explicit runtime edges.
Source `035103ceaf582e22859551d81a451a56587ddeb6` is pushed to PR #72. After
explicitly reloading the PR checks page, exact-head workflows pass: CI
`46494577484`, Project bridge `46494577341`, and Gateway contracts
`46494577561`. No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0117.

# 2026-12-01 — A233: give Gateway workload configuration one owner

Moved the operator-owned `Workload` manifest, registry-source snapshot and
loader out of general service/provider `Settings` into
`gpu_gateway.workload_config`. Migrated production and test callers to that
canonical owner and removed the old definitions without a forwarding module.
The registry's inline/file precedence, default, schema validation,
environment names, Settings behavior, and provider execution contracts are
unchanged. A structural regression guards against restoring the old exports;
the environment-reader guard now names the focused workload-config owner.

Validation: the full Gateway suite passes; the Gateway/core package-boundary
cycle and dependency-direction checks pass; compileall and
`git diff --check` pass. The Gateway graph is acyclic at 52 modules / 148
explicit runtime edges. Source `8d80869da8a4409901065a332a6e6cc3e028bcdc`
is pushed to PR #72. After explicitly reloading the PR and check pages,
exact-head workflows pass: CI `46492692625`, Project bridge `46492692634`,
and Gateway contracts `46492692787`. No provider, credential, budget,
admission, deployment, or experiment changed. See ADR 0116.

# 2026-12-01 — A232: give provider account lease persistence a dedicated owner

Moved provider account lease identity/challenge validation, reservation,
claim-bound reads and transitions, release, and atomic run cleanup/abort
finalization from generic `Store` into `ProviderAccountLeaseStore`. The new
store is composed with the shared engine transaction, run table, control-row
lock, and terminal-slot release operation so the existing cross-table
transaction and lock order remain authoritative. `RunPodAccountLeaseCoordinator`
now receives the dedicated lease store; Worker/recovery and all repository
callers use that owner. Removed the previous `Store` lease methods and
helpers. The schema, role privileges, provider API behavior, and persisted
lease/run-intent formats are unchanged.

Validation: focused lease, intent, recovery, cleanup, Gateway API, PostgreSQL
coordination, and package-boundary tests pass; the full Gateway suite passes
with the CI provider-runtime `PYTHONPATH`; `git diff --check` passes. Gateway
AST graph is acyclic at 51 modules / 143 explicit runtime edges. `Store` is 233
lines; `ProviderAccountLeaseStore` is 741 lines. Source `9962902069c8826493a78fdfc284bf75fe74f3cf`
is pushed to PR #72. After explicit page reloads, exact-head checks pass:
Gateway `46490159641`, Project bridge `46490159771`, and CI `46490159836`.
No provider, credential, budget, admission, deployment, or experiment state
changed. See ADR 0115.

# 2026-12-01 — A231: give paid authorization persistence a dedicated owner

Moved paid authorization envelope identity validation, serialization and
digesting, exact approval-locked persistence, and verified reload from generic
`Store` into `PaidAuthorizationStore`. `PaidAuthorizationCoordinator` now
depends on the two-operation storage contract. The dedicated module receives
the shared transaction factory and run-table definition by injection, avoiding
an import cycle. Existing database schema, role privileges, envelope format,
and run-row locking behavior remain unchanged. Migrated all callers and
removed the old `Store` methods; repository search finds no remaining usage.
Added a boundary regression and included the storage and coordinator test files
in the explicit Gateway CI invocation.

Validation: paid-authorization storage, coordinator, bridge, PostgreSQL-lock,
and database-role tests pass; full Gateway suite passes with CI's provider
runtime `PYTHONPATH`; the repository package-boundary suite passes and reports
an acyclic Gateway graph at 50 modules / 141 explicit runtime edges;
`git diff --check` passes. Source `5c2ebb10` is pushed to PR #72. Exact-head
checks pass: Gateway `46488324096`, Project bridge `46488324147`, and CI
`46488324437`. No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0114.

# 2026-12-01 — A230: give Gateway owner-scoped reads a test owner

Moved the tests for owner-isolated status/result/list/cancel, last backend
observation projection, bounded status logs, and owner-bound list cursors from
`test_experiment_api_lifecycle.py` into
`test_experiment_api_owner_reads.py`. Added the new module to the explicit
Gateway API contract CI command. Assertions and production code are unchanged.

Validation: focused lifecycle and owner-read tests pass (15); the full Gateway
test suite passes; `git diff --check` passes. Source
`3139cdad8c1bc962281d8bfa881dd31794e62769` is pushed to PR #72. Exact-head
GitHub Actions pass: Gateway `46485506336`, Project bridge `46485506347`, and
CI `46485507092`. No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0113.

Documentation follow-up: commit `28afed790c8b73416186902991e0d424491a0c65`
records ADR 0113 and the A230 repository-map/status update. After an explicit
page reload, PR #72 showed that exact head and all three exact-head workflows
passed: Gateway `46486024206`, Project bridge `46486024091`, and CI
`46486024133`. The PR remains open, undeployed, and subject to its review and
comment-resolution gates. No hosted or provider state changed.

# 2026-12-01 — A229: give Gateway artifact readiness tests a focused owner

Moved capability cases for CPU artifact-storage configuration, free-space
headroom, capacity-probe failure, and control-store unavailability from
`test_experiment_api_capabilities.py` into
`test_experiment_api_artifact_readiness.py`. The original module now focuses on
provider/workload capability projection and candidate selection. Kept the
existing cases and assertions intact, and added the new module to the explicit
Gateway API contract CI command. No production code changed.

Validation: full Gateway suite 588 passed, 26 skipped; focused capability and
artifact-readiness modules pass; `git diff --check` passes. Source
`9fac6c4e938baf252a3909f25f4e9e58148f152c` is pushed to PR #72. Its exact-head
GitHub Actions runs pass: Gateway `46483799735`, Project bridge `46483799734`,
and CI `46483800213`. Independent read-only review found no findings in the
test move or CI inclusion. Repository package-boundary checks pass (29 passed).
No provider, credential, budget, admission, deployment, or experiment state
changed. See ADR 0112.

# 2026-12-01 — A222: give Gateway Worker artifacts one lifecycle owner

Moved result artifact shape/size validation, private artifact persistence,
TTL assignment, and periodic expired/orphan pruning into
`WorkerArtifactLifecycle`. Worker scheduling calls `prune_due`; recovery calls
`persist_result_artifacts`. `Worker` no longer imports artifact storage code.
The underlying `ArtifactStore` remains the filesystem boundary, while the new
module owns its Gateway lifecycle integration. Added a cadence test and an AST
boundary test.

Validation: full Python suite passed (730 passed, 1 skipped, 5 subtests); the
focused artifact, recovery, lifecycle, and package-boundary suite passed (47
passed, 1 skipped); Gateway graph is acyclic at 46 modules and 128 explicit
runtime edges; `git diff --check` passes. Source
`fa43faba5431a7cb3472282849d6e8c4be721c85` is pushed to PR #72; exact-head CI,
Provider/Gateway, and Project bridge checks all pass: CI `46472618723`,
Gateway `46472618823`, and Project bridge `46472618839`. No provider,
credential, budget, admission, deployment, or experiment changed. See ADR 0105.

# 2026-12-01 — A221: give RunPod account leases one coordinator

Moved RunPod account lease preparation/reservation, claim-bound reads, ordinary
state transitions, resource activation, and cleanup-context validation into
`RunPodAccountLeaseCoordinator`. The generic Worker and its submission and
recovery stages now delegate these operations; one coordinator constructs the
repeated Store identity fields. The Store remains authoritative for durable
state and atomic cleanup/finalization transactions.

Validation: full Python suite passed (729 passed, 1 skipped, 5 subtests); the
focused RunPod lease, recovery, cleanup, authorization, and package-boundary
suite passed (62 passed); Gateway graph is acyclic at 45 modules and 124
explicit runtime edges; `git diff --check` passes. Source
`bab6278be979f15dd939bc59698b0f7b7c4b9e4a` is pushed to PR #72 and all nine
exact-head checks pass: CI run `46471352183`, Gateway run `46471352164`, and
Project bridge run `46471352178`. No provider, credential, budget, admission,
deployment, or experiment changed. See ADR 0104.

# 2026-12-01 — A220: give provider observations a collector owner

Moved idle RunPod, Kaggle, and Hugging Face capability polling, signing, and
provider-observation persistence into `ProviderEvidenceCollector`.
`Worker` constructs the collector with its existing store, settings, clock, and
role, then delegates observation work only when no job is available. This
removes provider inventory and adapter imports from `worker.py`; it also
removes the unused `Worker.persist_provider_observation` forwarding method.
Supervisor publishing remains denied, and each provider retains its separate
evidence contract.

Validation: full Python suite passed (728 passed, 1 skipped, 5 subtests); the
Gateway graph is acyclic at 44 modules and 120 explicit runtime edges;
`git diff --check` passes. Source `9e13003e8e632b235403cdc268a13ccf1fde43fa`
is pushed to PR #72 and all nine exact-head checks pass: CI run `46469775759`,
Gateway run `46469775622`, and Project bridge run `46469775567`. No provider,
credential, budget, admission, deployment, or experiment changed. See ADR 0103.

# 2026-12-01 — A219: separate Gateway submission and recovery stages

Moved the queued-plan validation and provider-dispatch path from
`Worker.tick()` into `worker_submission.submit_queued_job`, and moved claimed
run reconciliation, observation, result persistence, and cleanup into
`worker_recovery.recover_claimed_job`. `Worker.tick()` remains the scheduler
composition root and preserves backend-missing behavior. The two stage modules
depend on the `Worker` type only under `TYPE_CHECKING`, so the runtime import
graph stays acyclic. Moved the SQL NULL/JSON-null predicate into `store.py`, its
persistence owner. Existing tests now patch the module that owns workload
loading, and an AST boundary test keeps `tick()` delegated to both stages.

Validation: full Python suite passed (727 tests, 1 skipped); focused Gateway
contract, admission, lifecycle, recovery and package-boundary suite passed (76
passed, 1 skipped); Gateway graph is acyclic at 43 modules and 117 explicit
runtime edges; `git diff --check` passes. No provider, credentials, budgets,
admission, deployment, or experiments changed. Source
`9c306bc31cc1b9f45b145cfbec1f20e8a52df32e` is pushed to PR #72 and all nine
exact-head checks pass: CI run `46468362656`, Gateway run `46468362708`, and
Project bridge run `46468362706`. See ADR 0102.

# 2026-12-01 — A218: share RunPod object-shape validation

Moved the identical mapping-type check used by REST v1/v2, account inventory,
and reconciliation into `object_contracts.require_mapping`. Each RunPod
boundary still supplies its canonical `RunPodError`, preserving the
established error type and message. Added a package-boundary guard against
restoring local validators and regressions for malformed Pod, mount, and
inventory objects.

Validation: focused REST v1/v2 and package-boundary tests pass; full Python
suite 726 passed, 1 skipped, 5 subtests passed; core graph is acyclic at 53
modules and 203 explicit edges; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed. Source
`9a4d191d439fd98160e2713e8ebd5fc3b0d9afcf` and follow-up
`134150b4ed2a5e7c69a13dfad183ea07e2c6430b` are pushed to PR #72. The initial
source passes CI `46464758793`, provider/Gateway `46464759093`, and Project
bridge `46464758824`; the follow-up passes CI `46465654917`, provider/Gateway
`46465654998`, and Project bridge `46465654930`. See ADR 0101.

# 2026-12-01 — A217: give RunPod catalog offer normalization one owner

Moved repeated request/profile validation and RunPod GPU-row selection,
VRAM, cloud offer, positive price, one-GPU capacity, and catalog datacenter
shape parsing into `runpod_catalog_offer.py`. The catalog-pricing lane retains
its GPU-wide HIGH and any-HIGH-datacenter checks; current pricing retains its
exact Network Volume datacenter HIGH-stock check. Those evidence policies
remain separate. Added a package-boundary regression requiring both pricing
lanes to use the shared normalizer.

Validation: focused RunPod pricing and package-boundary tests pass; the full
Python suite passes (725 passed, 1 skipped); core graph is acyclic at 53
modules and 199 explicit edges; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed. Source
`65cc8c445b6cd6962a0485389f43a442d237a04e` is pushed to PR #72 and passes
exact-head CI `46462120917`, provider/Gateway `46462120845`, and Project bridge
`46462120855`. See ADR 0100.

# 2026-12-01 — A216: restore one current release-status authority in MCP docs

GitHub confirms PR #70 is merged, while the public Sites README and client
quickstart still described it as an unmerged PR/source-only feature and named
an old migration boundary. Updated both to distinguish source merge from Site
deployment and to refer changing route/migration/acceptance facts to
`docs/STATUS.md`. No hosted Site or provider state was accessed or changed.

Validation: checked the changed source-status statements against merged PR #70,
open PR #72, `policies/repository-state.yaml`, and the current release section
of `docs/STATUS.md`; `git diff --check` passes. Documentation commit
`522eaa6a73c5a41d52f0af144d0daee4b9d7f845` passes exact-head CI `46460776947`,
provider/Gateway `46460776864`, and Project bridge `46460776834`. No hosted Site
or provider state was read or changed.

# 2026-12-01 — A215: give normalized RunPod inventory probes one owner

Moved the duplicated REST v1/v2 occupancy and reconciliation probe logic into
`runpod_inventory_probe.py`, which consumes the complete normalized
`{"pods": [...]}` client contract. The existing v1/v2 probe exports now point
to the same two implementations. The shared owner rejects missing or malformed
inventory lists before building occupancy or reconciliation evidence.

Validation: focused probe, adapter, clock-owner and package-boundary tests
pass; full Python suite 724 passed, 1 skipped; core graph acyclic at 52 modules
and 195 explicit edges; `git diff --check` passes. No provider, credential,
budget, admission, deployment, or experiment changed. Exact-head checks are
passing: source `8870205024b9050804f1e337ff59fdba3ffa359e` has CI
`46458861873`, provider/Gateway `46458861416`, and Project bridge `46458861756`;
documentation `598bbf3b7dfaea2f90c047303fc0cb821d3a2b3b` has CI
`46458880336`, provider/Gateway `46458880499`, and Project bridge `46458880321`.
See ADR 0099.

# 2026-12-01 — A214: validate normalized Pods at the versioned adapter boundary

Added a lifecycle validation hook used for create responses, ambiguous-create
recovery, and status observations. REST v2 retains its network mount contract;
REST v1 validates the normalized `networkVolumeId`, datacenter, and mount path
against trusted volume evidence. A valid v1 submit/status path and a mismatched
volume rejection regression pass.

Validation: focused RunPod adapter and package-boundary tests pass; full Python
suite 722 passed, 1 skipped; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed. Source
`c56cfdd3978d0c8a805b7c0085c4b3a2c96229e9` passes exact-head CI
`46457281083`, provider/Gateway `46457280554`, and Project bridge `46457280535`.
Documentation `deeecf77f1a8aa36e6ca70aa9f7f30f593bb95bb` passes CI
`46457298351`, provider/Gateway `46457298488`, and Project bridge `46457298475`.
See ADR 0098.

Follow-up `087cce4c537ac4ae92cdc046c02b5b5e391ef199` preserves the provider
error mapping at the new hook boundary. The full Python suite remains 722
passed, 1 skipped; exact-head checks are pending.

# 2026-12-01 — A213: separate catalog price evidence from REST v2 operations

`runpod_pricing.py` no longer imports or owns REST v2 Pod creation and response
validation. `runpod_v2_pricing.py` composes the catalog evidence with the v2
wire contract, and the shared adapter calls that explicit transport boundary.
The existing pricing-module function imports remain as lazy compatibility
entry points. A package-boundary guard prevents the versioned dependency from
returning; parity checks preserve the public behavior.

Validation: full Python suite 720 passed, 1 skipped (the existing Python 3.11
decoder-recursion case); core import graph acyclic at 51 modules and 193
explicit edges; `git diff --check` passes. No provider, credential, budget,
admission, deployment, or experiment changed. Source commit
`2df9edb5fb31d329e8f518e13acd271db7cc38d1` passes exact-head CI
`46456169776`, provider/Gateway `46456169747`, and Project bridge `46456169708`.
Documentation `40bbc6b67f8cd86bca67178749a12b78a39d122e` passes CI
`46456309258`, provider/Gateway `46456309025`, and Project bridge `46456309348`.
See ADR 0097.

# 2026-11-30 — A186: verify RunPod terminal evidence and job identity

Added SQLite-backed lifecycle cases for a provider-reported `FAILED` job and a
terminal observation whose job ID belongs to another run. The matching FAILED
observation now has explicit evidence that Sites records the provider terminal
receipt before releasing the account lease, without another cancel. The
mismatched identity is rejected while the same run remains running, cleanup
pending, and its lease active; no replacement job is submitted. These are
deterministic source tests, not live RunPod evidence.

Validation: focused RunPod lifecycle suite 15/15; full Sites suite 287/287;
Worker architecture acyclic across 105 runtime modules; D1 migration replay,
Worker build, artifact validation, and `git diff --check` pass. No provider,
credential, budget, admission, deployment, or experiment changed. Source commit
`0a29003df9da4e4bd0360e1d34f0d300ccd56417` is pushed to PR #72. All nine
checks passed at documentation candidate
`0aacfb71135ca347d7a234e2bb5c72b21154b678`: CI `46408089246`, provider/Gateway
contracts `46408089350`, and Project bridge `46408089279`. No independent
review is claimed for this batch.

# 2026-11-30 — A185: enforce one writer per provider D1 journal

Generalized the Worker architecture guard to reject journal-table mutations
outside each provider's existing transition owner: RunPod
`provider_account_leases` → `provider_account_lease.js`, Modal GPU
`modal_gpu_active_lease` → `delegated_experiment_lifecycle.js`, and Colab
`google_colab_run_operations` → `google_colab_operation_store.js`. This keeps
provider-specific state machines distinct while preventing hidden alternate
writers from bypassing their fences and compare-and-set rules.

Validation: full Sites suite 285/285; architecture guard passes across 105
runtime modules; D1 migration replay, Worker build, artifact validation, and
`git diff --check` pass. No provider, credential, budget, admission,
deployment, or experiment changed. Source commit
`4984fef5e6b21d0a9d80923473db332e7f18d7cb` is pushed to PR #72. All nine
checks passed at documentation candidate
`d0179e7e0e39da12dff6077c9c9930e9a5f3741e`: CI `46407184423`, provider/Gateway
contracts `46407184465`, and Project bridge `46407184476`. No independent
review is claimed for this batch.

# 2026-11-30 — A184: enforce the Colab operation-store write boundary

The architecture guard now rejects `INSERT`, `UPDATE`, or `DELETE` statements
against `google_colab_run_operations` outside `google_colab_operation_store.js`.
This keeps runtime create/session/execution/cleanup recovery on its validated
owner- and fingerprint-bound compare-and-set transitions. The schema-inspection
route remains read-only. This guard prevents a second writer from silently
bypassing the journal transition contract; it does not prove live Colab
behavior or recover a deleted journal.

Validation: the full Sites suite passes (285/285); Worker architecture remains
acyclic across 105 modules; D1 migration replay, Worker build, artifact
validation, and `git diff --check` pass. No provider, credential, budget,
admission, deployment, or experiment changed. Source commit
`9f752a66ddf4fce3b5697a264f18cf11f3c22a56` is pushed to PR #72. All nine
checks passed at documentation candidate
`7acfa202607fb6c4f4e9900a82d67384c8ecef17`: CI `46406510437`, provider/Gateway
contracts `46406510379`, and Project bridge `46406511204`. No independent
review is claimed for this batch.

# 2026-11-30 — A183: give RunPod terminal lease cleanup one owner

Moved RunPod terminal-record persistence, receipt-bound account-lease release,
and interrupted terminal-lease recovery to `worker/runpod_terminal_lease.js`.
Cancellation, provider-reported terminal outcomes, and ambiguous-submit TTL
expiry now share one sequencing boundary: persist the owner run's terminal
receipt, transition the fenced lease through `cleanup_pending`, then release it.
The owner-selected RunPod lifecycle retains pre-create outcomes that release a
lease directly because no provider resource was created. D1 shape, evidence
types, idempotency, errors, and MCP contracts are unchanged.

Validation: RunPod lifecycle and account-lease tests pass (16/16); the complete
Sites suite passes (285/285); Worker architecture is acyclic across 105 runtime
modules; D1 migration replay, Worker build, artifact validation, and
`git diff --check` pass. No provider, credential, budget, admission,
deployment, or experiment changed.

Source commit `0323731f313e5d2d55642c2d0cbf12ebb8be23e5` is the measured
architecture-map source; it contains 105 reachable Worker modules and 392
static import edges. PR #72 candidate `86210dbe59c2520c03aa244a59906c8b91b9c3fa`
passed all nine exact-head checks (CI run `46405546733`, provider/Gateway
contracts `46405546977`, Project bridge `46405546982`). No independent review
is claimed for this batch.

# 2026-11-30 — A182: give GitHub App installation API one owner

Moved App installation verification, contents-read installation-token minting,
and bounded repository pagination into `github_app_installation_api.js`. The
module consumes the validated JWT authority and shared bounded GitHub JSON
decoder. Owner-bound installation-state transitions and the intersection of
GitHub-user access with App-selected repositories remain in
`github_app_connection.js`. GitHub App ID, slug and private-key configuration
now have a single guarded reader in `github_app_jwt.js`; connection and API
modules consume its validated functions. Existing exported connection methods
are preserved as re-exports.

Validation: full Sites suite 285/285; focused GitHub connection, OAuth routes,
MCP OAuth and owner-selected source tests pass; Worker graph is acyclic and all
104 runtime modules are reachable across 388 edges; Worker build, artifact
validation, D1 migration replay and `git diff --check` pass. No provider,
credential, budget, admission, deployment, or experiment changed.

Source commit `8265a292d41bd3121463ea5339b227a5b7d61179` is pushed to PR #72.
All nine exact-head checks pass: CI `46403909328`, provider/Gateway contracts
`46403909331`, and Project bridge `46403909353`. No independent review is
claimed for this batch.

# 2026-11-30 — A181: give GitHub user OAuth protocol one owner

Moved validation and projection of the GitHub App user-OAuth client settings,
authorization-code exchange, refresh-token flow, and authenticated user
identity reads into `github_user_oauth.js`. The owner/installation connection
module continues to own OAuth state binding and database lifecycle, using the
new client module through its existing public exports. Shared bounded GitHub
JSON response decoding now has one implementation in `github_json.js`; the
refresh path retains its smaller 16 KiB response ceiling and existing failure
mapping. The architecture guard now assigns client ID, client secret and
callback environment bindings to the OAuth module.

Validation: full Sites suite 285/285; focused GitHub connection, OAuth routes,
MCP OAuth, and owner-selected source tests pass; Worker graph is acyclic and all
103 runtime modules are reachable across 384 edges; Worker build, artifact
validation, D1 migration replay, and `git diff --check` pass. No provider,
credential, budget, admission, deployment, or experiment changed.

Source commit `7592da84d67c3e37ffb20b3599dc5f9f8edf77f1` is pushed to PR #72.
All nine exact-head checks pass: CI `46402881235`, provider/Gateway contracts
`46402881197`, and Project bridge `46402881339`. No independent review is
claimed for this batch.

# 2026-11-30 — A180: give GitHub App JWT signing one owner

Moved DER length/wrapping, PEM parsing for PKCS#8 and PKCS#1 keys, and bounded
RS256 JWT construction into `github_app_jwt.js`. The established
`createGithubAppJwt(env, now)` boundary remains responsible for validating the
app configuration and supplies app ID/private key explicitly to the signer;
the new module does not read environment bindings. JWT claims, signing
algorithm, key formats and lifetime remain unchanged.

Validation: full Sites suite 285/285; focused GitHub App, OAuth route, and
owner-selected source integration tests pass; Worker graph acyclic and all 101
runtime modules reachable across 380 edges; Worker build copies the complete
graph; artifact validation, D1 migration replay and `git diff --check` pass.
No provider, credential, budget, admission, deployment, or experiment changed.

Source commit `a991cde059cbfc59499f4d3bccbaf036a408eaf3` is pushed to PR #72.
All nine checks pass at documentation head
`19fa305542f5bbf7bb4df4c7076dcf963424077b`: CI `46401455077`, provider/Gateway
contracts `46401455038`, and Project bridge `46401455065`. No independent
review is claimed for this batch.

# 2026-11-30 — A179: give GitHub user-token encryption one owner

Moved GitHub user-token key parsing, AES-GCM seal/open operations, owner and
GitHub-subject associated data, ciphertext-envelope validation, and encryption
key readiness into `github_user_token_vault.js`. The connection module keeps its
existing exported readiness function and database field contract; token
ciphertext format, associated-data version, and storage columns did not change.
The configuration ownership guard now names the vault as the sole reader of the
encryption key. Added direct tests for round-trip storage, owner/subject/type
binding, malformed key/envelope rejection, and invalid token inputs.

Validation: full Sites suite 285/285; Worker graph acyclic and all 100 runtime
modules reachable across 378 edges; Worker build copies the complete module
graph; artifact validation, D1 migration replay, and `git diff --check` pass.
No provider, credential, budget, admission, deployment, or experiment changed.

Source commit `fba1c4ba821c8b0ec9557b8336cd9088e221f54a` is pushed to PR #72.
All nine exact-head checks pass: CI `46400323334`, provider/Gateway contracts
`46400323226`, and Project bridge `46400323419`. PR #72 remains open,
unmerged, and review-required with zero submitted reviews or requested
reviewers. No independent review is claimed for this batch.

# 2026-11-30 — A178: follow simple aliases in workload import checks

Extended A177's AST check by one assignment level so simple aliases of
`importlib`, `import_module`, and `builtins.__import__` do not hide a literal
control-plane import. The synthetic fixture covers module, function, and
builtin aliases. The analyzer stays local and syntactic; it does not attempt
interprocedural or arbitrary data-flow analysis.

Local validation: the package-boundary suite passes 18/18 and
`git diff --check` passes. All nine exact-head checks pass: CI `46399325229`,
provider/Gateway contracts `46399325207`, and Project bridge `46399325143`.
No provider, credential, budget, admission, deployment, or experiment changed.

Source commit `0f6617bf92fa7f55cc4bfe95d13c1bc398e7f515` is pushed to PR #72.
No independent review is claimed for this batch.

# 2026-11-30 — A177: detect literal dynamic imports across workload boundary

A173's AST guard caught import statements but missed constant module names
loaded through `importlib.import_module` and `__import__`. Extended the same
control-plane import inventory to resolve common aliases and positional or
`name=` literal arguments, while ignoring non-control dependencies such as
`torch`. A regression fixture covers each form. This is a source-level
architecture guard, not a security sandbox; dynamically constructed names and
runtime execution remain outside its proof boundary.

Local validation: the package-boundary suite passes 18/18 and
`git diff --check` passes. All nine exact-head checks pass: CI `46397762265`,
provider/Gateway contracts `46397762288`, and Project bridge `46397762209`.
No provider, credential, budget, admission, deployment, or experiment changed.

Source commit `93d6bb998336744c31b4f50b4b9a416fbe57ff91` is pushed to PR #72.
No independent review is claimed for this batch.

# 2026-11-30 — A176: refresh the measured runtime dependency graph

Re-measured the reusable Python core, Gateway, and Sites Worker graphs at PR
head `d23eb3b2` using the existing package-boundary AST graph builder and
`worker-module-graph.mjs`. Counts remain 44/166, 40/101, and 99/374
modules/edges, respectively; the Worker graph is fully reachable. All three
graphs remain acyclic. Updated the repository map's source attribution so its
structural snapshot points at the current verified tree rather than the older
`b79e6fbc` snapshot.

Validation: the graph builder reports no cycle for either Python package, the
Worker graph reports 99/99 reachable modules, the Sites suite passes 282/282,
and `git diff --check` passes. This documentation refresh does not assert live
deployment or provider readiness.

# 2026-11-30 — A175: validate cleanup claims at the provider boundary

`Observation` now verifies that non-null results are dictionaries and that any
present `cleanup_state` belongs to the generated public cleanup vocabulary.
Missing cleanup claims remain valid for observations that do not assert
cleanup. Unknown and null claims fail closed. Tests exercise every generated
cleanup state and malformed values; provider-specific receipt construction
remains adapter-owned.

Local validation: provider-runtime and packaging suites pass 28/28; the full
Sites suite passes 282/282, including generated-contract freshness and the
99-module Worker architecture check; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed.

Source commit `a918d079cb1e999dbee5c46154ec757fbe6cc8d9` is pushed to PR #72.
All nine exact-head checks pass: CI `46396243937`, provider/Gateway contracts
`46396243824`, and Project bridge `46396243797`. PR #72 remains open,
unmerged, and review-required; no independent review is claimed for this batch.

# 2026-11-30 — A174: use generated lifecycle states in provider-runtime validation

The provider-runtime `Observation` constructor had its own hard-coded set of
four accepted lifecycle states, separate from the generated state contract used
by the Modal adapter and Worker. Extended
`generate_provider_lifecycle_contract.mjs` to emit a binding inside the
packaged `provider_runtime`, then made `Observation` validate against that
generated binding. Expanded the runtime test to instantiate every state from
the contract. ADR 0080 records why the generated package-local binding is
needed instead of importing the adapter composition layer.

Local validation: provider-runtime and packaging suites pass 28/28; the full
Sites test suite passes 282/282, including generated-contract freshness and the
99-module Worker architecture check; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed.

Source commit `a56161f14be799bf4108bfa19692dc2c881392d2` is pushed to PR #72.
All nine exact-head checks pass: CI `46395366747`, provider/Gateway contracts
`46395366879`, and Project bridge `46395366737`. PR #72 remains open,
unmerged, and review-required; no independent review is claimed for this batch.

# 2026-11-30 — A173: enforce control-plane/workload import isolation

Added an AST boundary check to `tests/test_package_boundaries.py` for Python
source beneath both registered workload payload roots. Workload code may depend
on its model/provider libraries, but cannot import the trusted control-plane
packages `gpu_control`, `gpu_gateway`, or `gpu_control_sites`. A focused
synthetic case confirms that absolute imports and package-relative imports are
rejected; current workload source passes. This protects the rule that workload
payloads are untrusted data/code and cannot inherit control-plane policy by
importing host internals.

Local validation: the Python package-boundary suite passes 17/17, including its
existing import-cycle and dependency-direction checks; `git diff --check`
passes. No provider, credential, budget, admission, deployment, or experiment
changed.

# 2026-11-30 — A172: route Gateway consumers to the canonical provider runtime

Migrated the Gateway registry, quota inventory, and worker from historical
`gpu_gateway.*` Kaggle/Hugging Face import paths to the canonical
`gpu_gateway._provider_runtime.*` namespace. The five identity-preserving
compatibility shims remain because external importers cannot be observed from
this repository. Extended the provider-runtime compatibility contract to fail
if production Gateway modules regress to those shims; existing tests continue
to prove the compatibility paths resolve to the exact canonical module objects.
This was the historical A172 boundary. ADR 0313 later superseded the shim
retention decision after repository-wide callsite and contract inventory found
no required caller; the aliases were removed in the current integration.
Source commit:
`b79e6fbc01ee5515663857d02a291de72ceb9ba7`.

Local validation: provider-runtime compatibility, registry, quota inventory,
and capability suites pass 30/30; changed modules compile; Gateway's AST import
graph remains acyclic and falls from 104 to 101 explicit edges across 40
modules; `git diff --check` passes. No provider, credential, budget, admission,
deployment, or experiment changed.

# 2026-11-30 — A171: give MCP tool-surface tests a protocol owner

Moved the canonical tool listing/legacy alias contract, scope-based tool
visibility, and protocol-version output negotiation tests from
`test_experiment_api_capabilities.py` into `test_tool_surface.py`. These
assertions describe the public MCP protocol surface; capability tests now focus
on provider/resource readiness and selection projections. Added the new module
to the same Gateway API contract CI selection. No assertions or runtime
behavior changed.

Local validation: the new module, remaining capability suite, and duplicate
test-definition guard pass 19/19; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A170: centralize RunPod cleanup receipt construction

Added `worker/runpod_cleanup_receipt.js` as the one owner of RunPod cleanup
receipt variants and migrated RunPod lifecycle plus pre-submit/queued
cancellation paths to it. The helper validates outcome type, job identity, and
timestamp; newly created RunPod receipts now share provider identity and the
`provider_managed` marker. Existing receipt JSON stays readable; there is no
data migration. Modal, Colab, and D1 cleanup semantics remain distinct. ADR
0076 records this boundary.

Local validation: focused RunPod lifecycle, local cancellation, and receipt
tests pass 22/22; full Sites suite passes 282/282; Worker graph is acyclic and
reachable at 99 modules/374 edges; `git diff --check` passes. No provider,
credential, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A169: colocate Kaggle subprocess boundary tests

Moved the Kaggle runner's exact child-environment projection, credential
exclusion, temporary `HOME`, and malformed-token tests from the Gateway
compatibility suite to `modal/test_provider_runtime.py`, beside the canonical
implementation. The Gateway CI job already runs this provider-runtime suite,
so CI coverage is retained while the legacy compatibility tests no longer own
Modal behavior. Updated the configuration inventory to name the actual test
owner. No runtime implementation changed.

Local validation: provider runtime tests pass 14/14; `git diff --check` passes.
The Gateway Kaggle suite could not be collected locally because this checkout's
Python lacks `jwt` and `pydantic`; the existing Gateway CI job selects both
the moved provider-runtime suite and the remaining Gateway backend suite. No
provider, credential, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A168: remove an unused Modal provider payload abstraction

Removed `ArtifactPayload` and `Observation.artifacts` from the provider-only
Modal runtime API. Search of all repository call sites found no producer or
consumer in that package; provider backends carry artifact metadata through
their result contracts. The similarly named Gateway payload remains because
Gateway stores and serves those bytes. ADR 0075 records the distinction.

Local validation: provider runtime, adapter core and packaging tests pass
45/45; `git diff --check` passes; repository search confirms the Modal package
has no remaining references to the removed API. No provider, credential,
budget, admission, deployment, or experiment changed.

# 2026-11-30 — A167: share provider observation acceptance cases

Added a shared fixture for valid provider states, all recognized cleanup
claims, matching nested run identity, and rejection of unsupported state,
unknown cleanup claim, and mismatched nested run identity. The Worker runs the
cases before persistence; Modal runs them when translating provider results.
Both retain their own boundary validation. Modal still owns the live cleanup
operation and resource-absence confirmation; the shared cases do not treat a
provider cleanup claim as proof of cleanup. ADR 0074 records these boundaries.

Local validation: Sites suite 280/280; Modal provider adapter core 23/23;
Worker architecture graph acyclic at 98 modules; Worker build and artifact
validation pass; `git diff --check` passes. Complete Modal pytest collection is
not available in this environment because the `modal` package is absent. No
provider, credential, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A166: align Worker checks with registered plan policy

Extended the shared plan conformance cases beyond object shape. Worker now
checks the provider, repository, commit, manifest, image digest, owner-binding
digest format, fallback policy, runtime, cost classification and parameters
against the registered workload and its existing prepare validator. The
Modal adapter runs the same cases through its owner-bound, fingerprinted
submit-plan validator. This closes a validation-depth gap without duplicating
the adapter's live Modal provider-evidence checks in the Worker.
The same cases found that prepare accepted zero-cost strings with up to six
decimal places while submit accepted only `"0"`; both validators now accept
the same bounded zero representations, so prepare and submit agree.

Local validation: Sites suite 279/279; focused Modal adapter/runtime/packaging/
submission tests 54/54; Worker graph acyclic/reachable at 98 modules/372 edges;
Worker build and artifact validation pass; `git diff --check` passes. No live
provider, credentials, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A165: compare adapter plan shape with shared cases

Added one shared conformance fixture for a valid version-2 plan and rejection
of an unknown top-level field, a missing field, and an unsupported version.
Worker validates each plan at its MCP boundary; Modal validates the same
mutated plan with a freshly recomputed fingerprint and valid short-lived test
authorization. This checks parity at the plan-validation seam without
substituting Worker validation for the Modal adapter's authoritative submit
checks or conflating provider-specific evidence rules.

Local validation: Sites suite 279/279; focused Modal adapter/runtime/packaging/
submission tests 54/54; Worker graph acyclic/reachable at 98 modules/372 edges;
Worker build and artifact validation pass; `git diff --check` passes. No live
provider, credentials, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A164: give the provider-adapter plan envelope one owner

Added `contracts/provider-adapter-plan.json` as the authority for the
version-2 owner-bound adapter-plan field set. The generator emits Worker and
Modal bindings; both boundaries now reject a plan with a missing or unknown
top-level field. Added strict Worker regression coverage and replaced partial
test-only plan objects with one canonical-shape test fixture. ADR 0073 records
why the field envelope is shared while runtime-specific value validation stays
with each runtime. This does not complete nested/provider-specific plan parity;
that work remains in A10.

Local validation: Sites suite 279/279; focused Modal adapter/runtime/packaging/
submission tests 54/54; Worker graph acyclic/reachable at 98 modules/372 edges;
Worker build and artifact validation pass; `git diff --check` passes. No live
provider, credentials, budget, admission, deployment, or experiment changed.

# 2026-11-30 — A163: refresh the measured architecture map and A10 status

Recomputed implementation import graphs at source `ab38df0a` using the same
static graph builders documented by the architecture map: Python core remains
44 modules/166 edges, Gateway 40/104, and the Sites Worker is now 97/371 with
all runtime files reachable from `worker/index.js`. Updated the map's measured
snapshot and added the shared private-artifact contract owner. Reconciled A10:
artifact-reference conformance is now implemented for its listed boundaries;
provider-plan, full observation, cleanup-receipt and richer capability schemas
remain open. The graph-boundary suite passes 12/12. No runtime code or hosted
state changed.

# 2026-11-30 — A162: bind separately deployed artifact-contract copies

Extended A161's generator to emit the private ZeroGPU `parameter_schema` into
both legacy Gateway workload manifests, preserving their unrelated deployment
settings. The normal Sites freshness check now detects drift in those files.
Added a conformance test that compares both Gateway schemas and the separately
pinned ZeroGPU Space's local validation patterns/field names with the shared
contract, including newline, case, width, and traversal inputs. The Space
source remains self-contained because it is deployed at an independent
immutable revision; it is not silently changed by this repository build.

Sites tests pass 277/277; focused Modal adapter/runtime/packaging/submission
tests pass 53/53; Gateway provider-runtime compatibility tests pass 46/46. The
Worker graph is acyclic/reachable across 97 modules; build, packaged-artifact
validation, and `git diff --check` pass. Exact-head checks pass at
`ab38df0ac3279b7b12cffb1805fc015b2ad81ffb`: CI `46382406071`, provider and
Gateway contracts `46382406033`, and Project bridge `46382406067`. No
independent review is claimed. No provider call, credential, budget, admission,
deployment, or experiment changed.

# 2026-11-30 — A161: make the private artifact reference one contract

Added `sites/gpu-control-sites/contracts/provider-artifact-reference.json` as
the authority for the ZeroGPU artifact parameter names, immutable revision,
run-scoped path, repository ID, and SHA-256 shapes. A generator emits Worker
and Modal Python bindings and is checked by normal Sites tests/builds. The
published MCP schema, prepare validation, Kaggle artifact publication, private
Hub artifact reading, ZeroGPU request validation, and delegated result/artifact
selection now consume those generated bindings. Shared Worker/Modal prepare
vectors cover newline, malformed width, traversal, and uppercase digest cases.
The generic Hub `publish()` path remains generic; the fixed ZeroGPU contract is
enforced only at its read/consumer boundary.

Sites tests pass 277/277; focused Modal adapter/runtime/packaging/submission
tests pass 52/52; Gateway provider-runtime compatibility tests pass 46/46. The
Worker graph is acyclic/reachable across 97 modules; build, packaged-artifact
validation, and `git diff --check` pass. Exact-head checks pass at source head
`c74616fb33d09c6b29a7aa9db1163afc0d0fa942`: CI `46381255677`, provider and
Gateway contracts `46381255706`, and Project bridge `46381255782`. No
independent review is claimed. No provider call, credential, budget, admission,
deployment, or experiment changed. At the time of A161, the separately pinned
ZeroGPU Space and legacy Gateway workload schema still contained corresponding
boundary copies; A162 records how those boundaries were resolved.

# 2026-11-30 — A160: use one provider catalog across Worker and Modal

Extended the workload/catalog generator to emit the provider catalog for Modal
Python as well as Sites Worker. Modal capability output now derives its hosted
provider order, configured backend flags, paid-fallback values, and adapter
workload IDs from the same provider catalog and workload registry used by the
Worker. Consolidated Modal submit, ambiguous-submit reconciliation, and observe
backend selection behind one adapter method. Response ordering and fields stay
compatible. Sites tests pass 276/276; focused Modal core/submission/packaging
tests pass 43/43; the 96-module Worker graph is acyclic; build, artifact
validation, and `git diff --check` pass. Exact-head CI passes all nine checks
at documentation head `49634c9bc5bb671a357b73548a07050e882f5df8`: CI
`46378860311`, provider and Gateway contracts `46378860641`, and Project bridge
`46378860302`. No review is claimed. No provider call, credential, budget,
admission, or deployment changed.

# 2026-11-30 — A159: bind provider-adapter HTTP errors across runtimes

Added `contracts/provider-adapter-http-errors.json` as the sole list of stable
HTTP error codes and allowed status values for the authenticated Modal adapter.
The generator emits Worker and Modal bindings. Modal maps any unrecognized
internal code/status pair to the stable generic 503 response; the Worker accepts
only a listed code paired with its permitted HTTP status, preserving existing
`GATEWAY_DELEGATION_*` mappings for valid errors. Worker regression cases cover
unknown codes and mismatched status; a Modal packaging check cross-checks every
literal adapter error callsite against the fixture. Sites tests pass 276/276;
focused Modal packaging/core/submission tests pass 42/42; the 96-module graph is
acyclic; build, artifact validation, and `git diff --check` pass. Exact-head CI
passes all nine checks at documentation head
`011a77bdc4c5e7db45609d06c07ac57475532126`: CI `46377945682`, provider and
Gateway contracts `46377945664`, and Project bridge `46377945668`. No review is
claimed. No provider call, credential, budget, admission, or deployment changed.

# 2026-11-30 — A158: bind cleanup evidence and provider results to lifecycle contracts

Extended the generated lifecycle contract with the public cleanup-state
vocabulary while preserving the distinct meanings of `pending`, `confirmed`,
`unknown`, `unconfirmed`, and `not_required`. Modal rejects unknown cleanup
claims and result run IDs that do not match the requested run; Sites applies the
same checks before persisting provider observations. Sites tests pass 275/275,
Modal core and packaging tests pass 31/31, the 95-module Worker graph is
acyclic, and build, artifact validation, and `git diff --check` pass. Exact-head
CI passes all nine jobs: CI `46375067524`, Project bridge `46375067385`, and
provider/Gateway contracts `46375067412`. No independent review is claimed.
No provider call, credential, budget, admission, or deployment changed.

# 2026-11-30 — A157: normalize provider lifecycle states across runtimes

Added `contracts/provider-lifecycle-states.json` as the authority for the
public run-state vocabulary and the narrower provider-observation vocabulary.
Generated Worker and Modal Python bindings from it; MCP schema publication and
Worker input validation now share the public states. The Modal adapter rejects
unknown provider states, and Sites persists observations only when both the
state and provider handle are bound to the requested run ID. Sites tests pass
275/275, Modal provider-core tests pass 18/18, packaging tests pass 13/13, the
95-module Worker graph is acyclic, and build, artifact validation, and
`git diff --check` pass. Exact-head CI passes all nine jobs: CI `46373635612`,
Project bridge `46373635697`, and provider/Gateway contracts `46373635605`.
No independent review is claimed for this batch. Cross-runtime cleanup,
artifact, capability, typed-error, and plan contracts remain open under A10.
No provider call, credential, budget, admission, or deployment changed.

# 2026-11-30 — A156: make JSON Schema the only envelope definition

Removed duplicated top-level version, status, required-field and
additional-properties metadata from the A152 fixture. The fixture is now the
JSON Schema itself; the generator derives runtime constants and generated
schema directly from that one object. Worker and Modal tests consume the schema
fields rather than mirrored metadata. Sites tests pass 273/273, Modal core
tests pass 17/17, the 94-module graph is acyclic, and build/artifact validation
pass. Exact-head CI is pending; typed lifecycle and provider-specific plan
contracts remain open A10 work.

# 2026-11-30 — A155: share provider-prepare conformance cases

Added `contracts/provider-adapter-prepare-cases.json` and run the same
Kaggle/Hugging Face valid and invalid payloads through the Sites Worker
`validGatewayPrepare` and Modal Python `_validate_prepare`. The independent
validators remain at both trust boundaries; the common cases now reveal
contract drift without coupling runtimes or weakening adapter-side checks.
Sites tests pass 273/273; Modal core tests pass 17/17; the 94-module Worker
graph is acyclic; build and artifact validation pass. Exact-head CI is pending.
Modal account-evidence rules and provider-specific plan schemas are not part of
these free-route cases and remain separate follow-up work.

# 2026-11-30 — A154: publish the generated result envelope schema

The complete MCP result envelope JSON Schema now lives in the shared fixture
and is emitted as `MCP_RESULT_OUTPUT_SCHEMA`. `mcp_tool_contract.js` consumes
that generated schema directly instead of rebuilding the same field/type
definition. Generator checks bind schema version, statuses, required fields,
and extension policy; a Worker contract test compares the published schema to
the normative fixture. Sites tests pass 272/272, Modal core/packaging/submission
tests pass 39/39, build and artifact checks pass, and the 94-module graph is
acyclic. Exact PR CI is pending. The scanner could not bind the worktree for an
independent diff review; no review conclusion is claimed.

# 2026-11-30 — A153: generate MCP result contract bindings from one fixture

The A152 fixture is now the actual authority: `generate_mcp_result_contract.mjs`
produces Worker constants and the published output JSON Schema, plus an
immutable Modal Python status tuple; `npm test` rejects stale generated copies.
Runtime validators and tool publication consume those generated values; Modal packaging copies the
Python module with its directory. This removes duplicate Worker status/version
and public-schema definitions while keeping provider lifecycle shapes distinct.
Sites tests pass 272/272; Modal core, packaging and submission tests pass
39/39; the 94-module Worker graph is acyclic; build and artifact validation
pass. CI at predecessor `f3bb861` passes 9/9. The Codex Security diff-scan
launcher rejected the local worktree path as not a resolvable non-bare worktree;
`git rev-parse` confirms it is a non-bare worktree and the exact range resolves.
No independent security review is claimed. Typed error, plan, observation,
cleanup, artifact and capability contracts remain broader A10 work.

# 2026-11-30 — A152: share the MCP result envelope contract across runtimes

Added `modal/contracts/mcp-result-envelope.json` as a cross-runtime conformance
fixture for the public result schema version, allowed status values, required
fields and open extension-field policy. Worker contract tests compare the
published `OUTPUT_SCHEMA` with this fixture; Modal core reads it and rejects
unknown statuses. Submission lifecycle envelopes now use the same version
constant. The fixture stays inside the Modal image's copied directory and
remains a test-time Worker input rather than a Worker runtime import, so the
packaged module graph stays closed. Sites tests pass 272/272, the 93-module
graph is acyclic, build and artifact validation pass, and the focused Modal
core, packaging and submission adapter suites pass 39/39. Full Python
collection is blocked in this
environment by the installed Modal SDK lacking `modal.exception` imported by
`test_map_training_backend.py`; this occurs before the suite runs. Exact-head
CI and independent review are pending. Plan, observation, cleanup and artifact
schemas remain open under A10.

# 2026-11-30 — A151: refresh the compact release snapshot

Replaced the stale A144 current-head summary and duplicated historical test
chronology in `docs/STATUS.md` with the verified PR #72 head, current review
state, exact-head checks, current local validation, and dated deployment/provider
limits. Historical details remain in the append-only architecture progress
record. No live provider or deployment settings were changed or re-inferred.

# 2026-11-30 — A150: derive result schema statuses from the envelope owner

`OUTPUT_SCHEMA` now imports its status enum from
`worker/mcp_result_envelope.js`, which owns runtime status validation. Added a
contract test confirming that the public MCP output schema is derived from the
same list. This removes the remaining duplicate status declaration on the
Worker side. The Sites suite passes 272/272; the Worker graph remains acyclic
with all 93 runtime modules reachable; build and artifact validation pass.
Read-only Security Review found no actionable issue. All nine exact-head CI
checks pass at source commit `e42ad141b09e58876d9226d2745d5f23804396fe`:
CI `46367570432`, Project bridge `46367570476`, and provider runtime
`46367570513`. Python adapter parity remains open under A10.

# 2026-11-30 — A149: give the Worker result envelope one owner

Extracted the common envelope rule and local defaulting behavior into
`worker/mcp_result_envelope.js`. `mcp_tool_result.js` and
`provider_adapter_client.js` now consume the same validator; remote delegated
`experiment_*` responses require the complete shape, while local domain
results can still omit action/blocker defaults. Array values are wrapped so
`machine_state` conforms to the public object schema. The full Sites suite
passes 271/271; Worker build and artifact validation pass; the static graph is
acyclic with all 93 runtime modules reachable. Read-only Security Review found
no actionable issue. All nine exact-head CI checks pass at source commit
`5bc99049922440048a7c186fabc779747ac54849`: CI `46366705736`, Project bridge
`46366705696`, and provider runtime `46366705666`. ADR 0071 records the
boundary. Python adapter parity remains open.

# 2026-11-30 — A148: validate authenticated adapter success envelopes

`worker/provider_adapter_client.js` now rejects malformed HTTP 2xx responses
for delegated `experiment_*` tools before the permissive local MCP result
normalizer can convert them into apparent success. The boundary checks only
the shared versioned outer envelope; provider-specific state remains inside
`machine_state`. RunPod relay receipts and training provider-state results keep
their distinct contracts. Added malformed-envelope and provider-state
preservation cases. The full Sites suite passes 271/271; Worker build and
artifact validation pass; the Worker graph is acyclic across 92 runtime
modules. Read-only Security Review found no actionable issue. All nine exact-
head checks pass at source commit `0238b7610c5ca2ff2a0578042311ed9f929f583b`:
CI `46365653641`, Project bridge `46365653585`, and provider runtime
`46365653589`. This is a partial A10 step, not cross-runtime schema parity or
deployed-service proof.

# 2026-11-30 — A134: partition worker recovery tests by lifecycle contract

**Finding:** `gateway/tests/test_worker_recovery.py` combined result/cleanup
recovery, lease fencing, timeout/cancellation recovery, and artifact storage
failure. It imported the plan builder from another test module, and the suite
was absent from Gateway CI.

**Change:** kept result/cleanup recovery in the existing module and split
worker fencing and timeout/cancellation into separate modules. Migrated the
plan builder import to `local_admission_test_support`; added all three suites
to Gateway API contract CI. ADR 0057 records the test boundary.

**Validation:** all seven original test-function ASTs match exactly. The
recovery suites and duplicate-name guard pass locally (8 cases); changed files
compile. All nine exact-head CI jobs pass at `ce9f7b8929fd0cc80558421795d0a40af958b931`
(CI `46352535336`, Project bridge `46352535268`, Gateway contracts
`46352535394`). No provider API, credentials, hosted configuration, admission,
budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A133: partition local-admission tests by execution contract

**Finding:** `gateway/tests/test_local_admission.py` mixed policy validation,
plan identity, worker-time policy/registry rechecks, and artifact/result
binding. This 541-line security boundary suite was absent from Gateway CI.

**Change:** kept pure policy admission in the original module and split plan,
worker revalidation, and result-binding tests into separate modules. Shared
plan/policy builders now have one support owner. Gateway API contract CI runs
all four modules. ADR 0056 records the contract boundary.

**Validation:** all 18 original test-function ASTs and both builder ASTs match
exactly. The four suites and duplicate-name guard pass locally (23 cases).
Exact-head CI is pending. No provider API, credentials, hosted configuration,
admission, budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A132 follow-up: restore OAuth hashing test import

The first exact-head Gateway API contract run (`46351643651`) caught that the
authorization module still uses `hashlib` to inspect token fingerprints after
the suite split. Restored the module-level import without changing any test
body. The four OAuth suites and duplicate-name guard pass locally (12 cases).
The corrected head `c692f3266ec44adabea9663e488069b0e144c4a4` passes all nine CI
jobs (CI `46352023909`, Project bridge `46352023887`, Gateway contracts
`46352023903`). No provider or hosted state changed.

# 2026-11-30 — A132: partition local OAuth tests by lifecycle contract

**Finding:** `gateway/tests/test_local_oauth.py` mixed PKCE authorization,
refresh rotation and revocation, dynamic client registration, and source/global
abuse limits. The 623-line suite was absent from Gateway CI.

**Change:** kept authorization/login in the original module and moved refresh,
registration, and rate-limit cases into separate suites. The PKCE challenge
builder now has a shared test-support owner. Gateway API contract CI runs all
four modules. ADR 0055 records the boundary.

**Validation:** all 11 original test-function ASTs and the shared challenge
builder AST match exactly. The test-module uniqueness guard passes locally;
the exact-head follow-up passes all nine CI jobs after restoring the `hashlib`
import (CI `46352023909`, Project bridge `46352023887`, Gateway contracts
`46352023903`). No provider API, credentials, hosted configuration, admission,
budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A131: partition PostgreSQL runtime-role tests by contract

**Finding:** `gateway/tests/test_database_runtime_roles.py` combined ACL and
ownership configuration, effective API/worker Store operations, and a
read-only schema check. Its four tests were not invoked by the PostgreSQL CI
job.

**Change:** kept ACL/ownership checks in the existing path and moved Store-path
and read-only checks to dedicated modules. A shared role-scoped transaction
helper owns the common setup. All three suites are added to the disposable
PostgreSQL CI job. ADR 0054 records the boundary.

**Validation:** all four original test-function ASTs match exactly across the
new modules; changed tests compile and the Gateway test-module uniqueness guard
is run locally. Database behavior is exercised by the exact-head PostgreSQL CI
job. All nine exact-head CI jobs pass at `ed43991837c200d6587065dc746fc248b319a121`
(CI `46351367613`, Project bridge `46351367607`, Gateway contracts
`46351367625`). No local or hosted project database, provider API, credentials,
admission, budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A130: partition provider-account lease tests by lifecycle contract

**Finding:** `gateway/tests/test_provider_account_leases.py` mixed lease
reservation/schema evolution, submission-intent cancellation races, worker
recovery fencing, and cleanup completion. Gateway CI did not invoke this
suite, leaving critical owner/resource coordination tests outside required
checks.

**Change:** retained the original module for lease state and migrations;
created dedicated submission-intent, recovery, and cleanup modules. The shared
persisted-run builder now has one test-support owner. Gateway API contract CI
runs all four modules. ADR 0053 records the boundary.

**Validation:** all 17 original test-function ASTs and the shared builder AST
match their moved versions. The four suites pass locally (17 tests). No
provider API, credentials, hosted configuration, admission, budget, deployment,
or experiment was accessed or changed. All nine exact-head CI jobs pass at
`6a7dd778423ef7d1837f33e3f50111046b04be4a` (CI `46351097944`, Project bridge
`46351097976`, Gateway contracts `46351097942`).

# 2026-11-30 — A129: partition capacity-event tests by contract

**Finding:** `gateway/tests/test_capacity_event_state.py` was an 812-line module
mixing persisted state, journald cursor recovery, delivery retries, and CLI
behavior. The module was not included in Gateway CI's selected test commands.

**Change:** retained the existing state-test path and moved the other cases to
journal, delivery, and CLI modules. A non-test helper owns the common event
builder and three fakes; no test module imports another. Gateway CI now invokes
all four suites. ADR 0052 records the contract boundary.

**Validation:** all 36 original test-function ASTs (including decorators and
bodies) match exactly across the four new modules. The four suites and the
Gateway duplicate-test guard pass locally (41 cases). Full Gateway collection
could not run in this checkout because its virtualenv lacks Gateway runtime
dependencies. At exact head `62addb45e19559dd10ba443678703d0e200cd3e8`, all
nine CI jobs pass: CI `46350439698`, Project bridge `46350439759`, and Gateway
contracts `46350439785`, including the new dependency-installed API contract
selection. No provider API, credentials, hosted configuration, admission,
budget, deployment, or experiment was accessed or changed.

# Architecture refactoring progress

This is the execution log for the architecture task pool in
[`refactoring-backlog.md`](refactoring-backlog.md). Each entry records source
work separately from merge, deployment, provider configuration and live
experiment acceptance.

**2026-11-30 — A147: refresh the measured architecture map.** Recomputed the
current static graphs instead of carrying forward the A90 snapshot: Python
core has 44 implementation modules/166 runtime edges, Gateway 40/104, and Sites
Worker 92/356, with no cycles and all Worker modules reachable. The map now
records the current A146 five-suite Gateway experiment API split and remeasured
large-module sizes (`gateway/gpu_gateway/worker.py` 1,097 lines and
`src/gpu_control/execution.py` 500 lines). Measurements are reproducible from
the Python AST graph builder in `tests/test_package_boundaries.py` and the
Worker graph builder in `sites/gpu-control-sites/scripts/worker-module-graph.mjs`.
No runtime source or dependency boundary changed. Local graph and link checks
pass. Exact-head CI passes at map commit `6a6cbfb5272db435d13bdced1b4900f1b66db328`:
CI `46364579824`, provider/Gateway contracts `46364579798`, and Project bridge
`46364579808`.

**2026-11-30 — A146: isolate RunPod candidate authorization tests.** Moved
the two RunPod candidate worker tests out of
`test_experiment_api_provider_cleanup.py` into
`test_experiment_api_runpod_authorization.py`. Their ASTs are unchanged and
the new module is selected by Gateway CI. The original module now contains
only free-candidate result/cleanup and provider-lease cleanup/recovery cases.
Focused tests pass 8/8 including the test-module contract guard; both modules
compile and `git diff --check` passes. At exact implementation head
`9d666af0836971824d99dc4448c882f615f0a0fe`, all nine GitHub checks pass:
CI `46363621023`, provider/Gateway contracts `46363621082`, and Project bridge
`46363621022`.

**2026-11-30 — A145: clarify provider capability authorities.** Corrected the
malformed A5 backlog entry and replaced its overly broad “one contract” framing
with an evidence-backed boundary: the generated catalog owns stable
provider/route metadata, Sites D1 owns mutable budget ledgers,
`provider_capabilities.js` assembles current readiness into the agent read
model, and Python's time-bounded pricing/quota evidence remains a distinct
contract. ADR 0068 records this boundary; existing capability and budget
contract tests enforce its main rules.
No runtime behavior, provider settings, credentials, deployment or experiment
was changed by this documentation batch. The existing capability and budget
contracts already enforce the A5 boundary: full Sites suite 269/269, Worker
graph acyclic across 92 modules, generated registry check and changed-document
links pass locally. At exact head `65129ab7d205b6d0c208df35321061bcbf79a439`,
all nine GitHub checks pass: CI `46362786330`, provider/Gateway contracts
`46362786314`, and Project bridge `46362786378`.

# 2026-11-30 — A144: fix the owner-selected wheel-download environment

**Finding:** `custom_training_dependencies.download_locked_wheels()` copied
`PATH` from Modal's ambient process into its pip child environment, although
the dependency-download boundary had no need to depend on deployment PATH.
This was an unowned dynamic projection that weakened reproducibility.

**Change:** the download subprocess now receives a fixed `PATH` and the exact
existing PIP/runtime controls; no ambient environment is copied. The ownership
registry now assigns `PATH` only to the Kaggle subprocess, where inherited
PATH is an explicit allowlisted behavior. The exact-environment test runs in
both Python provider CI workflows (ADR 0067).

**Validation:** eight focused Modal suites pass locally (57 tests); compilation
and `git diff --check` pass. All nine exact-head jobs pass at source commit
`86700a7435940216cb742e9387a1d58cf327bc33` (CI `46360861086`, Project bridge
`46360861131`, provider/Gateway contracts `46360861109`). No provider API,
credential, admission, budget, deployment or experiment changed.

**Review:** an independent read-only Security Review found no issue in this
source batch. The Codex Security diff-scan launcher still cannot resolve the
linked worktree HEAD, so no tool-generated scan result is claimed.

# 2026-11-30 — A143: give asynchronous provider submission one owner

**Finding:** `provider_adapter.py` combined the HTTP/Modal composition root
with the durable asynchronous submission state machine. Claim idempotency,
worker failure classification, ambiguous-outcome recovery, and provider
observation had no direct unit contract independent of Modal initialization.

**Change:** `ProviderSubmissionLifecycle` in
`provider_adapter_submission.py` now owns submit claims, worker execution,
timeout/uncertainty transitions, same-run reconciliation, and provider
observation. The composition root injects its durable store, service factory,
Modal worker, mounted volume, and clock. The adapter source shrank from 679 to
443 lines, while the same lifecycle remains an explicit deep module (ADR 0066).

**Validation:** nine focused Modal suites pass locally (83 tests); the import
graph is acyclic and `git diff --check` passes. All nine exact-head GitHub jobs
pass at source commit `086dc8e` (CI `46359762153`, Project bridge
`46359762081`, provider/Gateway contracts `46359762133`). A Codex Security
diff scan could not start because the launcher reported that it could not
resolve the linked worktree HEAD;
manual review covered the exact source change, but no tool-generated scan is
claimed. No provider state, credential, admission, budget, deployment or
experiment changed.

# 2026-11-30 — A142: isolate delegated adapter authentication

**Finding:** `provider_adapter.py` mixed Modal/FastAPI composition with HMAC
key parsing, canonical signed-envelope validation, owner/tool/time checks, and
nonce replay claims. That security boundary had no direct Modal-free unit
contract. The existing version check also accepted JSON `true` as version `1`
because Python bool is an integer subclass.

**Change:** `provider_adapter_auth.py` now owns the full bounded verification
operation with injected replay store/environment/time. The composition root
delegates to it. A boolean protocol version is rejected while the signed
request format, cryptographic input, public error categories, and limits are
preserved. CI now runs the auth contract in both Python provider workflows
(ADR 0065).

**Validation:** seven focused Modal suites pass locally (59 tests); source
modules compile and `git diff --check` passes. All nine exact-head GitHub jobs
pass at `b25b1ee` (CI `46358372683`, Project bridge `46358372809`, provider/
Gateway contracts `46358372770`). The Codex Security diff-scan launcher could
not resolve this linked worktree's HEAD, so no tool-generated scan result is
claimed; the exact changed source and documentation were reviewed locally.
No provider state, credential, admission, budget, deployment or experiment
changed.

# 2026-11-30 — A141: derive owner-training App name from provider identity

**Finding:** owner-training plan validation owned the full provider resource
ID, but the Modal adapter repeated its App-name prefix for App registration
and Sandbox recovery.

**Change:** `custom_training_plan.py` now exposes the canonical resource ID;
`provider_adapter.py` derives its App name from that ID. The contract test
ties the configured value to plan validation, App registration and Sandbox
lookup (ADR 0064).

**Validation:** five focused Modal suites pass locally (32 tests), and
`git diff --check` passes. All nine exact-head GitHub CI jobs pass at
`dee07bd4d244536c67dc2fabf11a6080b9adf15b` (CI `46357469864`, Project bridge
`46357469815`, provider/Gateway contracts `46357469797`). No provider state,
credential, admission, budget, deployment or experiment changed.

# 2026-11-30 — A140: derive Modal canary route from workload registry

**Finding:** the Modal GPU canary's provider resource ID appeared in the
workload registry and was repeated as App/function literals in the adapter
backend. The separately packaged canary source also declares the actual Modal
App and function name.

**Change:** the adapter core now exposes the registered provider resource ID;
the backend derives its lookup from that value. A source-level regression
contract checks the isolated canary deployment declaration against it. The
canary image remains free of control-plane registry imports (ADR 0063).

**Validation:** the focused Modal GPU backend, provider core and packaging
suites pass locally (33 tests), and `git diff --check` passes. All nine
exact-head GitHub CI jobs pass at
`7f2a4fd40d14519500289a3eb204eca00e686f7b` (CI `46356950283`, Project bridge
`46356950227`, provider/Gateway contracts `46356950206`). No provider state,
credential, admission, budget, deployment or experiment changed.

# 2026-11-30 — A139: centralize MAP Modal provider identity

**Finding:** the MAP App name and training function identity were repeated in
the app declaration, backend dispatch and fixed-plan validation. The
checkpoint reader function name was repeated at both lookup sites.

**Change:** `map_training_configuration.py` now owns the App, training and
checkpoint reader function names plus the derived training provider resource
ID. App/backend/job consumers use those values. A source-level contract checks
that the canonical names match the two Python functions exposed by the app
(ADR 0062).

**Validation:** the five focused Modal suites pass locally (31 tests), and
`git diff --check` passes. All nine exact-head GitHub CI jobs pass at
`b3134bce385f803c9430d64976877ec1d7f3ac87` (CI `46356432435`, Project bridge
`46356432481`, provider/Gateway contracts `46356432338`). No provider state,
credential, admission, budget, deployment or experiment changed.

# 2026-11-30 — A138: centralize the MAP checkpoint Volume identity

**Finding:** the MAP Modal app attached the checkpoint Volume by a literal,
while the backend independently repeated that name when resolving a download
URL. A future rename could split the write and read paths.

**Change:** `map_training_configuration.py` now owns
`MAP_CHECKPOINT_VOLUME_NAME`; both the app and backend consume it. A focused
regression contract checks the single source. The corpus Volume remains local
to its only consumer (ADR 0061).

**Validation:** the five focused Modal suites pass locally (30 tests), and
`git diff --check` passes. All nine exact-head GitHub CI jobs pass at
`84eab03a5a187f0570fb8c1239fa2a39291a7ea0` (CI `46355900605`, Project bridge
`46355900796`, provider/Gateway contracts `46355900612`). No provider state,
credential, admission, budget, deployment, or experiment changed.

# 2026-11-30 — A137: pin Kaggle subprocess environment projection

**Finding:** the Kaggle runner had an explicit environment allowlist, but its
runtime test only checked that selected secrets were absent. A change could
silently broaden or narrow the inherited process keys without an exact
contract failure. The Modal owner scanner also did not count static keys
copied through `os.environ.items()`.

**Change:** named the allowlist
`KAGGLE_SUBPROCESS_ENVIRONMENT_KEYS`, extended the Modal AST ownership scan to
discover literal set members used to filter `os.environ.items()`, and added
those readers to the owner registry. The Gateway runner test now isolates the
ambient environment and asserts the child receives exactly the allowlist,
`KAGGLE_API_TOKEN`, and a fresh `HOME` (ADR 0060).

**Validation:** the six focused Modal suites pass locally (42 tests), and the
Gateway Kaggle backend suite passes locally (27 tests). All nine exact-head CI
jobs pass at `c3bf002180f9b91f7608e0e9c7d3407c5e783107` (CI `46355286023`,
Project bridge `46355285999`, provider/Gateway contracts `46355286135`). No
provider state, credential, admission, budget, deployment, or experiment
changed.

# 2026-11-30 — A136: move adapter profile projections to setting owners

**Finding:** the Modal adapter decorator repeated the MAP and owner-selected
profile environment key lists, apart from the modules that parse and validate
those profiles. A setting could be added to a parser but omitted or drift in
the adapter function environment.

**Change:** `map_training_configuration.py` and `custom_training_plan.py` now
own their respective adapter environment projections. `provider_adapter.py`
composes those two bounded projections and the duplicate cross-domain key list
is removed. The Modal ownership contract checks the returned key sets against
the reader registry and verifies that adapter composition uses both owners
(ADR 0059).

**Validation:** the focused Modal ownership, adapter packaging, MAP/owner
training, sandbox, and environment suites pass locally (42 tests). All nine
exact-head CI jobs pass at `555c78be4c9e95fa9e7ac88867224849bbbd9abc` (CI
`46354777823`, Project bridge `46354777799`, provider/Gateway contracts
`46354777753`). No provider state, credential, admission, budget, deployment,
or experiment changed.

# 2026-11-30 — A135: guard all statically named Modal environment reads

**Finding:** the Modal owner test covered only selected deployment and
credential settings. Run-scoped staging/sandbox inputs and Kaggle/Hugging Face
workload settings could gain new direct readers without appearing in the owner
map.

**Change:** expanded `SETTING_OWNERS` to all statically named environment reads
found in Modal runtime Python modules, including per-run and provider-workload
inputs. The AST scanner reports literal keys independently of the owner map,
so a new key fails the exact observed-versus-declared comparison. The Kaggle
credential's two intentional readers remain explicit. Dynamic keys and
`os.environ.items()` allowlist projections remain distinct documented
boundaries (ADR 0058).

**Validation:** the focused Modal ownership, adapter packaging, owner-training,
sandbox, and environment suites pass locally (28 tests). The first exact-head
run exposed filesystem traversal-order dependence; the follow-up canonicalized
both observed and declared reader paths. A later scanner follow-up added
coverage for imported/assigned OS aliases, `pop`, `setdefault`, and membership
checks. All nine exact-head jobs pass at `0455c679c2bbacfdbaa6b49674946f523035511e`
(CI `46353807216`, Project bridge `46353807287`, provider/Gateway contracts
`46353807324`). No runtime behavior, provider state, credentials, admission,
budget, deployment, or experiment changed.

# 2026-11-30 — A123: share the repository-owned CPU container hardening policy

**Finding:** the Legacy Gateway and Project CI lanes carried identical
`container_hardening_args()` implementations in separate host packages, so
their security baselines could drift independently.

**Change:** moved the single implementation to `gpu_control.container_runtime`,
updated both callers, made the directly invoked Project runner add the
repository `src` path, deleted the duplicate host modules, and added an
architecture guard requiring both callers to use the canonical owner. ADR
0046 records why the core module owns this dependency-free policy. The trusted
container CI fixture and lane-specific lifecycle/admission rules remain
separate.

**Validation:** package-boundary and Project runner tests pass locally (29
tests, 38 subtests); Gateway local-backend tests pass locally (13 tests). All
nine exact-head CI checks pass at `5361b5d` (CI `46347422742`, provider and
Gateway `46347422714`, Project bridge `46347422783`). No provider API,
credential value, hosted configuration, admission, budget, deployment, or
experiment was accessed or changed.

# 2026-11-30 — A124: give result payload validation one owner

**Finding:** result manifest/artifact parsing and provider result-capture
parsing had identical exact-key and bounded-text validator implementations.
The provider finalization module already depended on `gpu_control.results` for
the shared result error and data contracts.

**Change:** promoted those helpers to named result-contract functions in
`gpu_control.results`; provider finalization now imports the shared text
validator, and its duplicate text/key implementations are removed. A126 later
moved exact-key validation into `gpu_control.object_contracts` after the same
rule was identified in execution and lifecycle payloads. Existing
field-specific limits, error messages, and outer payload-size/JSON validation
remain intact. ADRs 0047 and 0049 record the ownership boundary.

**Validation:** focused result, provider-finalization and package-boundary
tests pass locally (34 tests). All nine exact-head CI checks pass at `6ddc092`
(CI `46347737478`, provider and Gateway `46347737493`, Project bridge
`46347737595`). No provider API, credential value, hosted configuration,
admission, budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A125: give RunPod positive-decimal parsing one owner

**Finding:** RunPod REST v1, REST v2, catalog pricing, and current pricing each
converted values with identical `Decimal(str(value))` parsing and positivity
checks. All four paths use the same `RunPodV2Error` contract.

**Change:** added `parse_positive_decimal()` to the provider-independent core
pricing module and migrated all four RunPod paths. Callers supply the existing
RunPod error class, preserving public failure types and field-specific text.
An architecture test rejects new direct `Decimal(str(...))` parsers in RunPod
provider modules; ADR 0048 records the owner.

**Validation:** focused pricing, four RunPod routes, and package-boundary tests
pass locally (73 tests). Exact-head CI is pending. No provider API, credential
value, hosted configuration, admission, budget, deployment, or experiment was
accessed or changed.

# 2026-11-30 — A126: give versioned object contracts one exact-key validator

**Finding:** approved execution plans, lifecycle receipts/observations, result
manifests/artifacts, and provider result captures duplicated the same
missing/unknown-key comparison and error formatting.

**Change:** added `gpu_control.object_contracts.require_exact_keys()` and
migrated all four domains. Callers pass their existing exception class and
retain domain labels; schema key sets, serialized shapes, and public exception
types remain unchanged. Result-specific bounded-text validation stays in
`gpu_control.results`. ADR 0049 records the cross-domain boundary.

**Validation:** exact-key, execution, lifecycle, result, provider-finalization,
and package-boundary selection passes locally (95 tests); the full root suite
passes (685 passed, 1 skipped, 5 subtests). All nine exact-head CI checks pass
at `7fd294b` (CI `46348602647`, provider and Gateway `46348602618`, Project
bridge `46348602634`). No provider API, credential value, hosted
configuration, admission, budget, deployment, or experiment was accessed or
changed.

# 2026-11-30 — A127: give serialized positive-decimal parsing one owner

**Finding:** execution plans and lifecycle receipts independently parsed
strict positive decimal strings with identical type, conversion, finite-value,
and positivity checks. Only the domain exception type differed.

**Change:** added `parse_positive_decimal_string()` to `gpu_control.pricing`
and migrated both contracts, passing their existing exception classes. The
more permissive provider-value parser remains a separate function because it
accepts provider numeric values via `Decimal(str(value))`.

**Validation:** pricing, execution, lifecycle and package-boundary selection
passes locally (88 tests); the full root suite passes (687 passed, 1 skipped,
5 subtests). All nine exact-head CI checks pass at `a4aeb9c` (CI
`46348837535`, provider and Gateway `46348837371`, Project bridge
`46348837377`). No provider API, credential value, hosted configuration,
admission, budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A128: give provider timestamp formatting one error mapper

**Finding:** provider lifecycle control and provider result finalization each
wrapped the canonical UTC formatter with the same `ProviderContractError`
mapping for invalid datetimes and non-UTC values.

**Change:** moved the provider-boundary formatting adapter next to
`ProviderContractError` in `providers.base` and migrated both consumers. The
core timestamp codec remains responsible for UTC formatting; provider paths
retain the existing error type, field context and messages. Added a package
boundary guard and direct tests for valid and rejected inputs.

**Validation:** provider-contract, result-finalization, lifecycle, result, and
package-boundary selection passes locally (75 tests); the full root suite
passes (689 passed, 1 skipped, 5 subtests). All nine exact-head CI checks pass
at `dd167ce` (CI `46349279261`, provider and Gateway `46349279391`, Project
bridge `46349279188`). No provider API, credential value, hosted
configuration, admission, budget, deployment, or experiment was accessed or
changed.

# 2026-11-30 — A122: remove the unreferenced legacy Tiny-LM copy

**Finding:** the three files under `gateway/workloads/tiny-lm/` duplicated the
canonical root-level `workloads/tiny-lm/`; only a workflow in `docs/archive/`
and historical acceptance notes referenced the old path. No active Gateway,
Sites, packaging, or CI configuration called it.

**Change:** removed the duplicate Python workload and both Dockerfiles. The
canonical `workloads/tiny-lm/` and archived history remain intact. This is
source-tree cleanup only; no public execution path was migrated.

**Validation:** the full root Python suite passes (one skipped); the Gateway
local-backend and test-module contract selection passes (14 tests). An active
source/workflow reference scan finds no use of the deleted path. Exact-head CI
is pending. No provider API, credential value, hosted configuration,
admission, budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A121: give host Docker commands one environment builder

**Finding:** Docker operations used `LocalContainerBackend._docker_env()`, but
the bounded-output helper duplicated a smaller fallback environment. Its only
production caller already passed the canonical environment, leaving an
unnecessary second policy path.

**Change:** made `_bounded_output()` require an explicit environment and added
an exact-key test for `_docker_env()`, including supported Docker controls and
exclusion of ambient GitHub/AWS/database credentials. ADR 0044 records the
boundary. The container's separate five-value workload environment remains
unchanged.

**Validation:** the focused Gateway local-backend and test-module contract
selection passes locally (14 tests). Exact-head CI is pending. No provider API,
credential value, hosted configuration, admission, budget, deployment, or
experiment was accessed or changed.

# 2026-11-30 — A120: normalize SPDX package license metadata

**Finding:** the verified wheel build emitted setuptools' deprecation warning
for the table form of `project.license`, with a stated 2027 removal timeline.
The repository uses the standard MIT license.

**Change:** replaced the deprecated table with the `MIT` SPDX expression and
declared `LICENSE` through `project.license-files`.

**Validation:** the pinned-constraint sdist and wheel build succeeds; captured
build output contains no `project.license` deprecation warning. Exact-head CI is
pending. No provider API, credential value, hosted configuration, admission,
budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A119: generate package policy resources from normative sources

**Finding:** GPU request limits, result/artifact handling limits, and
paid-execution identity were each stored twice: once in normative `policies/`
files and again as installable package resources. Existing tests compared
parsed data but did not provide a clear edit-source declaration or a
deterministic refresh command.

**Change:** added one generator/checker with a fixed three-file mapping, a test
for byte freshness and synchronization in a temporary tree, and guidance in
the operating/contributor architecture docs. ADR 0043 distinguishes the three
policy meanings while making the root files the authority.

**Validation:** the focused policy-resource, GPU policy, result-policy, and
paid-authorization selection passes locally (55 tests). The sync checker reports
all three package resources current; the pinned-constraint wheel build succeeds
without the license deprecation warning, and all three resources are byte-equal
to their normative sources inside the wheel. Exact-head CI is pending for the
corrected three-resource mapping. No provider API, credential value, hosted
configuration, admission, budget, deployment, or experiment was accessed or
changed.

# 2026-11-30 — A118: give the local CPU container one environment contract

**Finding:** the legacy Gateway local backend projected five run values into
the CPU container and its supervisor rebuilt an allowlisted child environment,
but tests did not verify either exact key set. An unrelated inherited
credential could have reached the smoke program without a failing contract.

**Change:** strengthened `gateway/tests/test_local_backend.py` to check the
container's environment argument set and to execute the supervisor with a fake
child process, asserting that only the same five run fields are passed onward.
The configuration inventory and ADR 0042 document the two stages; the
independently owned local admission-policy path remains distinct.

**Validation:** the focused Gateway local-backend suite passes locally (12
tests); the Gateway test-module contract also passes locally. All nine
exact-head checks pass at `d7b3d66b4511a2d8275c4050962ef4def235948f` (CI
`46344726143`, Gateway `46344726196`, Project bridge `46344726126`). No
provider API, credential value, hosted configuration, admission, budget,
deployment, or experiment was accessed or changed.

# 2026-11-30 — A117: lock the RunPod completion-key environment boundary

**Finding:** the serverless handler and root-owned signer already constructed
explicit child environments, but tests did not require exact key sets at both
process boundaries. An added inherited credential or accidental projection
could therefore reach the user GPU probe without failing the contract.

**Change:** expanded the RunPod handler test to require the exact signer
environment and argv boundary, then added a signer test that verifies the
unprivileged GPU process receives only `PATH` and the two Python controls, with
neither HMAC material nor inherited GitHub/AWS credentials. The ownership
inventory and ADR 0041 record the two distinct stages.

**Validation:** the focused RunPod handler, v2, pricing and policy selection
passes locally (42 tests). All nine exact-head checks pass at
`5e99a8f014e17c608712f1a9b69836de624fe8df` (CI `46344241812`, Gateway
`46344241825`, Project bridge `46344241839`). No provider API, credential
value, hosted configuration, admission, budget, deployment, or experiment was
accessed or changed.

# 2026-11-30 — A116: assign one local CLI GitHub-token reader

**Finding:** the remaining local CLI inventory named `GITHUB_TOKEN` without
recording its exact owner or its limited purpose. That obscured the boundary
between optional public-source API rate-limit relief and credentials that
could change repository access.

**Change:** recorded `src/gpu_control/source.py` as the sole reader, documented
that it only improves public GitHub API rate limits without enabling private
repository access or weakening exact-commit validation, and added an AST
ownership regression test for common literal environment access forms. ADR
0040 records the boundary; the existing workflow-security contract continues
to enforce that CI injects the token only into source verification.

**Validation:** the focused ownership and workflow-security selection passes
locally (8 tests). All nine exact-head checks pass at
`874825b2cf0d53d511f38bf53a3331f44e7c7bae` (CI `46343676234`, Gateway
`46343676225`, Project bridge `46343676228`). No provider API, credential
value, hosted configuration, admission, budget, deployment, or experiment was
accessed or changed.

# 2026-11-30 — A115: cover common Modal environment access syntax

**Finding:** the Modal owner scanner recognized `.get()` and literal
`os.environ[...]`, but did not record `os.getenv(...)` or its imported/local
aliases. A future duplicate credential read could therefore evade the A113
owner map by changing access syntax.

**Change:** extended static AST discovery for direct and aliased `os.getenv`,
`from os import getenv`, local `os.environ` aliases, `.get()` reads, and literal
subscripts. Added one synthetic source test covering each supported form, and
documented the exact scanner contract in ADR 0039.

**Validation:** the combined offline Modal configuration/adapter-package suite
passes locally (41 tests). All nine exact-head checks pass at
`150e289e9a6c472741ca4763378efd561cc30735` (CI run `46343106718`, provider
and Gateway contracts run `46343106662`, Project bridge run
`46343106647`). No secret values, hosted configuration, provider API,
admission, budget, deployment, or experiment was accessed or changed.

# 2026-11-30 — A114: preserve Modal owner-map consumer compatibility

**Finding:** the first A113 push made every owner value a tuple. The separate
adapter-packaging guard consumes the shared map and expected a string for
single-reader settings, causing the Gateway provider-contract workflow to fail
even though the Modal configuration suite passed.

**Change:** kept single-reader keys in their established string form and uses
a tuple only for the two-reader Kaggle token contract. Updated the adapter
packaging guard to handle both forms and added a focused test that accepts only
the two declared Kaggle token readers. ADR 0038 records this representation
rule.

**Validation:** the combined offline Modal configuration and adapter-package
selection passes locally (40 tests). All nine exact-head checks pass at the
follow-up commit `2b593e620b67270895c4c133d9854e2916c8ac69` (CI run
`46342545471`, provider and Gateway contracts run `46342545453`, Project
bridge run `46342545454`). The initial A113 commit's Gateway provider-contract
job failed only at the shared-map representation consumer; the corrected
follow-up passes the same contract. No provider API, credentials, admission,
budget, deployment, or experiment was touched.

# 2026-11-30 — A113: guard Modal provider credential reader locations

**Finding:** credential stages and their different consumers were documented,
but the executable `SETTING_OWNERS` contract covered only MAP and owner-selected
profile settings. Provider-adapter signing, Hugging Face, RunPod, and Kaggle
credential reads could move or gain an unreviewed duplicate without failing
that guard.

**Change:** expanded the shared owner map to selected provider credentials and
recorded exact module paths. The Kaggle token intentionally has two readers:
adapter route-availability construction and subprocess credential projection.
All other declared provider secrets have one reader. Updated the configuration
inventory and ADR 0038.

**Validation:** the exact Modal CI selection passes locally (27 tests),
including the expanded reader-path contract. On initial exact-head CI, the
Python matrix and Project bridge passed, while the provider/Gateway workflow
found a shared-map consumer expecting the previous string representation; A114
records and fixes that compatibility issue, and its follow-up source commit
passes all nine exact-head checks. The credential and profile tests are
offline; no secret values or hosted settings were read.

# 2026-11-30 — A112: give the baked MAP image source identity one parser

**Finding:** `map_training_app.py` directly read and compared the Docker-baked
`MAP_IMAGE_SOURCE_SHA`, while the MAP training profile and control-plane
identity already flowed through `map_training_configuration.py`. This left one
MAP runtime value outside the configuration ownership guard.

**Change:** added a fail-closed canonical source-SHA reader to
`map_training_configuration.py`, routed the app check through it, and extended
the shared Modal AST owner map. Added coverage for valid, missing, malformed,
and noncanonical values. Updated the configuration inventory and ADR 0037; the
Docker build argument and runtime equality check remain unchanged.

**Validation:** the exact Modal CI selection passes locally (27 tests),
including the single-reader AST contract and MAP profile failure cases.
`map_training_app.py` and its configuration module compile. All nine exact-head
checks pass at `9dac9702654bc192a1b8bd061527de43149df034` (CI run
`46341156119`, provider and Gateway contracts run `46341156033`, Project
bridge run `46341156094`). No hosted configuration, provider API, credentials,
admission, budget, deployment, or experiment was touched.

# 2026-11-30 — A111: make Worker module discovery enforce graph integrity

**Finding:** the architecture check had its own cycle-detection traversal, but
the shared module discovery used by the packager did not reject cycles. The
dependency parser also did not reject CommonJS `require()` or classic
`importScripts()` loaders, which are outside its static ESM graph.

**Change:** moved cycle validation into `discoverWorkerModules()`, the shared
graph owner used by both the architecture guard and runtime packager. Discovery
now fails closed on dynamic imports, CommonJS/classic loaders, external or
unresolved imports, and cycles. Expanded focused tests from three to seven and
recorded the boundary in ADR 0036 and the repository map.

**Validation:** the graph test suite passes 7/7, the production architecture
guard confirms an acyclic 92-module Worker graph, the Sites suite passes
269/269, and Worker packaging copies the expected 92-module closure.
`git diff --check` passes. All nine exact-head GitHub checks pass at
`a141dd8ecbc1912678e2130026bc8af6dd01e53a` (CI run `46340171276`, provider
and Gateway contracts run `46340171498`, Project bridge run
`46340171230`). No provider API, credentials, admission, budget, deployment,
or experiment was touched.

# 2026-11-30 — A110: give RunPod direct REST calls one bounded transport owner

**Finding:** `RunpodV2Client.request()` and `managementRequest()` duplicated the
timeout, manual-redirect, expected-status, bounded retry-after, bounded JSON,
and network-error paths. Their separate origins and endpoint contracts were
legitimate; their common HTTP safety behavior was not.

**Change:** added `fetchProviderJson()` in `runpod_provider.js` as the single
owner of direct RunPod REST response/timeout normalization. Queue and
management call sites still select their own URL, method, body, and expected
success status. Signed adapter relay traffic remains separate. Added parity
coverage for rate-limit status and bounded `Retry-After` on both origins, plus
management redirect rejection. Recorded the boundary in ADR 0035 and the
repository map.

**Validation:** `runpod_provider.test.js` passes 13 tests locally, including
the unchanged relay tests and the new direct-origin parity case. `git diff
--check` passes. No provider API was called and no retry, cost, or admission
policy changed.

# 2026-11-30 — A109: inventory platform resource references

**Finding:** configuration ownership documented environment keys but did not
separate repository-level Modal resource references, CI publish credentials,
and platform-injected Sites bindings from hosted account state.

**Change:** added a source-only inventory for Modal Secrets, Volumes and Dicts,
their function attachments, the workflow-scoped GitHub token used for GHCR
publishing, and the Sites D1/R2 binding names. Confirmed this checkout contains
no Wrangler deployment manifest. The inventory explicitly does not infer
resource existence, secret values, retention, or hosted environment revisions.

**Validation:** cross-checked resource names and attachments against
`provider_adapter.py`, `map_training_app.py`, and the two image-publishing
workflows; cross-checked `DB`/`BUCKET` against the Site README and Worker
bindings. No secrets or hosted account state were read. `git diff --check`
passes.

# 2026-11-30 — A108: keep the local CPU policy path behind admission

**Finding:** policy consumers correctly called `load_local_cpu_policy()`, but
the `GATEWAY_LOCAL_CPU_POLICY_FILE` environment read had no automated guard to
prevent a future runtime module from bypassing that owner.

**Change:** extended the shared AST scanner contract to require the policy path
environment key to be read only in `admission.py`. Updated the ownership
inventory to distinguish this runtime file selection from the deployment
settings owned by `Settings.from_env()`.

**Validation:** `gateway/tests/test_configuration_ownership.py` passes 6 tests
locally, including production ownership scans and scanner-form coverage.
`git diff --check` passes. This batch changes tests and architecture records
only; provider state, credentials, admission behavior and deployment remain
untouched.

# 2026-11-30 — A107: enforce Legacy Gateway parser ownership

**Finding:** the Gateway's workload-registry inputs had an AST ownership
contract, but the larger `Settings.from_env()` parser had no guard against a
runtime module independently reading one of its deployment settings.

**Change:** extended the Gateway configuration ownership test to derive the
parser's environment setting names from `Settings.from_env()` and require every
direct production read to remain in `config.py`. The scanner recognizes
`os.getenv`, `os.environ.get`, aliases of `os.environ`, and literal
`os.environ[...]` access. Added focused coverage for the scanner forms and kept
the captured workload-registry source contract separate. Documented
`GATEWAY_LOCAL_CPU_POLICY_FILE` and child-process `PATH`/`HOME`/`LANG` as
distinct runtime inputs rather than duplicating them into deployment settings.

**Validation:** `gateway/tests/test_configuration_ownership.py` passes 5 tests
locally. The check already runs in the Gateway API contract CI job. This is a
source/test/docs-only change; no runtime setting, provider credential,
admission, deployment or experiment was changed.

# 2026-11-30 — A98: give MAP admission and control-plane identity one reader

**Finding:** the MAP admission switch and immutable control-plane SHA were
interpreted in the adapter and provider backend, while the owner-selected
training profile separately read the same control-plane value. This spread a
security-sensitive configuration contract across three runtime modules.

**Change:** centralized the MAP admission and control-plane SHA readers in
`map_training_configuration.py`. The profile consumer receives the parsed
control-plane identity instead of rereading the environment. Added a fail-closed
parser contract and an AST ownership guard that rejects direct reads of either
setting outside the owner module. The distinct owner-training admission gate
remains owned by `custom_training_plan.py`.

**Validation:** the exact CI Modal selection passes (19 cases across MAP backend,
owner-profile, and configuration-ownership suites). The offline provider adapter
packaging/core and Modal GPU backend selection passes (31 cases). Exact-head CI
passes all nine checks at `0939b16170e900a9904af6cf5a1ac2231e1d8962`. PR #72
remains open with review required; the existing review summary predates this
head. No provider calls, credential reads or changes, admission changes,
deployment, or experiments occurred. This closes only two settings in A11's
Modal inventory.

# 2026-11-30 — A99: remove the duplicate owner-training image read

**Finding:** the Modal owner-training profile parser owned the runtime image ID,
but the backend factory independently read the same environment setting. Its
readiness and construction paths could therefore drift.

**Change:** the backend factory now consumes `owner_training_profile_settings`
instead of reading the image ID directly. The Python AST ownership test
requires the image ID read to stay in that parser. Existing owner-training
admission and MAP control-plane identity remain separate inputs.

**Validation:** the focused Modal ownership and owner-profile tests plus offline
adapter contracts pass (19 and 31 cases, respectively). The previous PR head
`85101be` had all nine required checks passing before A99. Exact-head CI after
A99/A100 passes all nine checks at `afe804208f58e5b2d144c17b726b3e5598c191bf`.
No provider calls, credential reads or changes, admission changes, deployment,
or experiments occurred. This closes one field only; the rest of A11 remains
open.

# 2026-11-30 — A100: guard the full owner-training profile field set

**Finding:** A99's guard covered the duplicate image read, but the remaining
owner-training settings were declared as strings passed to a shared numeric
parser and therefore were not in the ownership map. The admission and
owner-selected quote/budget fields could still acquire duplicate readers.

**Change:** expanded the AST ownership contract to cover every owner-training
profile field and its admission gate. Numeric fields parsed through the local
`integer` helper remain assigned to `custom_training_plan.py`. MAP's fixed
training admission and control-plane identity retain their separate owner.

**Validation:** the expanded Modal owner-profile and ownership selection passes
(19 cases); offline adapter packaging/core and Modal GPU contracts pass (31
cases). Exact-head CI passes all nine checks at `afe804208f58e5b2d144c17b726b3e5598c191bf`.
No provider calls, credential reads or changes, admission changes, deployment,
or experiments occurred. A11 remains open for other Modal settings, Gateway,
CLI, per-run environment and deployment manifests.

# 2026-11-30 — A101: record Modal provider credential stages

**Finding:** the configuration inventory named Modal secrets and settings but
did not document which runtime boundary reads each provider credential. The
Kaggle token appears in both service readiness construction and the subprocess
runner, which could be mistaken for redundant provider policy.

**Change:** added a source-grounded credential-stage table for adapter HMAC,
Kaggle, Hugging Face, RunPod, and sandbox-only `GPU_CONTROL_*` inputs. It
records the separate Kaggle readiness and subprocess-isolation roles and
explicitly avoids claiming that any account Secret is configured.

**Validation:** cross-checked every entry against the named source readers,
validators, and consumers; no credential values or Modal account state were
read. No runtime behavior changed. A11 remains open for the complete Modal,
Gateway, CLI, deployment-manifest, and environment-projection inventory.

# 2026-11-30 — A102: give the Gateway workload registry one source snapshot

**Finding:** `config.load_workloads()` interpreted the inline JSON/file
settings while `worker._current_local_registry_status()` independently checked
whether either setting was configured. The worker then reread the environment
to load the registry, leaving availability and contents on separate reads.

**Change:** added immutable `WorkloadRegistrySource` with one environment
resolver and one loader. The worker uses one captured source for both its
configured check and exact current-registry comparison. The existing
no-argument `load_workloads()` call and inline-JSON-over-file precedence remain
unchanged. Added parser and AST ownership coverage and retained the Gateway CI
contract boundary.

**Validation:** focused Gateway configuration/local-admission tests pass (25
cases), and the Gateway API/ownership contract selection passes (29 cases). The
previous PR head `c66a4a5` passed all nine checks before A102. A102 head
`a5285c2` now passes all nine exact-head checks: Python 3.11–3.13, Sites Worker
and D1, trusted reference container, Gateway, Gateway API and PostgreSQL
contracts, and Project bridge. No external provider, credential, deployment,
cloud-database, or paid-compute operations occurred. Other Gateway, Modal, CLI,
and deployment settings remain in A11.

# 2026-11-30 — A103: make Modal Python configuration ownership authoritative

**Finding:** Modal's MAP profile/security settings and owner-selected training
settings were represented in two independent test maps. The parser completeness
guard and the adapter cross-module read guard could therefore disagree about
which runtime settings were governed. The image-baked `MAP_IMAGE_SOURCE_SHA` is
a different trust input, sourced from the workload Docker build argument, and
must stay distinct from deployment environment configuration.

**Change:** made `SETTING_OWNERS` in
`sites/gpu-control-sites/modal/test_configuration_ownership.py` the shared
test-time owner registry. The configuration completeness check derives its
setting set from it, and the provider-adapter AST check consumes the same map.
Updated the architecture inventory to document the baked image revision and
the remaining per-run `GPU_CONTROL_*` projection audit.

**Validation:** the focused Modal selection covering configuration ownership,
adapter packaging, MAP training backend, and owner-training plan passes 31
tests. `git diff --check` passes. This batch changes only test contracts and
architecture records; it does not change runtime configuration or start an
experiment. The combined A103–A105 source head `76a0696` passes all nine
exact-head checks.

# 2026-11-30 — A104: align owner-training sandbox environment contracts

**Finding:** source staging and user-code execution have intentionally different
Modal trust boundaries: only the bounded CPU staging sandbox can receive the
short-lived repository token, while the GPU sandbox runs with network access
blocked. The producer's explicit environment allowlists were tested, but the
entrypoint reader sets were not mechanically compared with those projections.

**Change:** added AST-backed contract checks requiring the exact stage and GPU
sandbox projected keys to match their respective entrypoint readers. Retained
explicit expected key sets and the assertion that no source token is projected
to user code. Updated the configuration inventory with the source and
consumer of each group, and kept the fixed CPU workload/provider-runtime
containers distinct. A follow-up CI wiring change includes the contract test in
the Python 3.12 Modal configuration job.

**Validation:** the focused Modal sandbox, staging, and custom-job selection
passes 15 tests. `git diff --check` passes. No runtime code, credentials,
provider configuration, or experiments changed. The combined A103–A105 source
head `76a0696` passes all nine exact-head checks, including the new Python 3.12
contract-test selection.

# 2026-11-30 — A105: stop projecting unused Modal CPU image metadata

**Finding:** the fixed CPU adapter validated the request's image fingerprint,
but also copied that fingerprint into the isolated workload environment even
though the pinned inference process never read it. That duplicated transport
state outside the control-plane boundary.

**Change:** removed the unused child-process environment value while retaining
image-fingerprint validation and response reporting in `modal/app.py`. Added
an AST contract comparing the adapter's projected `GPU_CONTROL_*` keys with
the fixed workload's environment reads, and included it in the Python 3.12 CI
job. Updated the environment ownership inventory.

**Validation:** the combined Modal configuration, adapter packaging, MAP and
owner-training plan, sandbox, staging, custom-job, and fixed-CPU environment
selection passes 47 tests locally. Exact-head CI for the combined latest head is
green at `76a0696` across all nine jobs. `git diff --check` passes.

# 2026-11-30 — A106: inventory provider-workload environment ownership

**Finding:** provider credentials and artifact settings cross distinct
runtime boundaries. The Kaggle CLI subprocess, Kaggle kernel filesystem, and
Hugging Face ZeroGPU Space do not share the Modal adapter's deployment
environment. In particular, the Space's `HF_READ_TOKEN` serves artifact reads
inside the Space, while `HF_SPACE_READ_TOKEN` is used by the adapter to call
the Space API.

**Change:** documented the source and consumer of the Kaggle subprocess token,
the Kaggle output directory, and the ZeroGPU Space artifact repository/read
token. Kept similarly named but differently scoped HF credentials separate,
and marked the record as source-level evidence rather than hosted account
state.

**Validation:** cross-checked the table against the adapter's token projection,
Kaggle workload source, ZeroGPU Space source and README. No hosted provider
settings or secrets were read. `git diff --check` passes.

# 2026-11-30 — A97: give named Sites Worker settings one ownership map

**Finding:** configuration ownership checks had accumulated as separate
binding lists. They did not make completeness obvious, and the Google Colab
guard omitted its OAuth client ID and secret. Modal account evidence used a
generic computed key without declaring the exact two permitted settings.

**Change:** replaced the duplicated Worker configuration guard lists with one
57-setting owner map. The architecture check now discovers statically named
Worker reads and rejects both unowned settings and reads outside the declared
owner across dot, optional-chain, bracket, and destructuring syntax. The two
account-evidence names use one explicit allowlist and the sole computed-key
reader. Registered RunPod preparation now consumes the profile parser instead
of indexing the environment by a generated registry field. Added
`configuration-ownership.md` to record setting type, provider/stage, default
behavior, validation owner, and the remaining Modal Python, legacy Gateway,
CLI, and run-scoped inventory scope. No credentials or configuration values
were read or changed.

**Validation:** the complete Sites suite passes (268/268), including the
architecture owner scan, 92-module acyclic/reachable check, generated registry
freshness, and the RunPod prepare/account-evidence regressions. Exact-head CI,
review, and source/release status are tracked separately. No provider calls,
admission changes, deployment, or experiment occurred.

## 2026-11-30 — A96: reconcile the architecture map with Gateway CI ownership

**Finding:** after A94/A95 added Gateway API and PostgreSQL jobs,
`repository-map.md` still said Gateway CI only exercised provider-runtime
compatibility code. Its graph counts also lacked an explicit note that A94/A95
left runtime modules unchanged.

**Change:** updated the CI ownership row and labeled the graph counts as the A90
runtime snapshot, stating the later test/CI batches did not change that graph.
No code or runtime contract changed.

**Validation:** cross-checked the statements against the current
`gateway-ci.yml`, the A94/A95 exact-head workflow results, and their recorded
diff scopes. This entry changes documentation only.

## 2026-11-30 — A95: give PostgreSQL integration contracts explicit owners

**Finding:** `gateway/tests/test_postgresql.py` mixed four transaction and
lease-concurrency cases, four schema-migration cases, and four OAuth refresh
rotation race/rollback cases in one module. All 12 cases skipped whenever the
Gateway PostgreSQL URL was not configured, and the current CI workflow no
longer provisioned the database this module's docstring described.

**Change:** split the cases into coordination, migrations, and OAuth refresh
rotation suites. Added a dedicated Gateway CI job using a digest-pinned
PostgreSQL 16 service and the existing database URL contract. Updated Gateway
CI documentation. No production module or test assertion changed.

**Validation:** the 12 test functions and one process helper match the parent
source byte-for-byte. All 12 tests passed against a new local PostgreSQL 16
container pinned to the same image digest as CI; the container was removed
after the run. Exact-head GitHub workflow `46328959349` passed both Gateway
jobs and all nine required PR checks at `656c800`.


## 2026-11-30 — A94: partition Gateway experiment API contracts by lifecycle

**Finding:** `gateway/tests/test_experiment_api.py` combined 42 test functions
across public tool/capability behavior, GPU admission evidence, prepare/submit
authorization, owner-scoped status/results, and provider cleanup/lease recovery.
The shared fixture-building helpers were embedded beside all these scenarios.

**Change:** moved the original scenarios into four modules:
`test_experiment_api_capabilities.py`, `test_experiment_api_admission.py`,
`test_experiment_api_lifecycle.py`, and
`test_experiment_api_provider_cleanup.py`. Moved the four evidence/artifact
helpers and shared source constants once into
`experiment_api_test_support.py`. Added a dedicated offline Gateway API
contract job so the existing provider-runtime job can keep its intentionally
disabled `conftest.py` setup. No production module changed.

**Validation:** compared all 42 test function bodies, including their
`pytest.mark.parametrize` decorators, and all four helper bodies byte-for-byte
with the parent source. All 49 expanded parameterized test cases pass across
the four suites. Exact-head CI and the broader Gateway offline selection are
tracked separately. The extraction initially omitted decorators; the focused
run caught five missing parameter fixtures, and the corrected migration now
preserves and passes them. The first exact-head CI attempt also caught that
`requirements-test.txt` must be installed from `gateway/` so its editable root
dependency resolves to this repository; the dedicated job now uses that
working directory. At exact head `7452186`, both Gateway jobs and all other
required PR checks passed; the isolated API job was run in workflow
`46328006228`.

## 2026-11-30 — A93: stop duplicate Gateway tests from shadowing coverage

**Finding:** an AST inventory found three pairs of same-name, byte-identical
top-level test functions in `gateway/tests/test_postgresql.py`. Python binds
only the later function in a module, so the earlier definitions were silently
overwritten. The files had not expressed this failure as a test-module rule.

**Change:** removed the three redundant shadowed definitions and added
`gateway/tests/test_test_module_contracts.py`, which scans Gateway test modules
and rejects duplicate top-level `test_*` names with file and line locations.
Added that guard to the offline Gateway CI selection so the discovered rule is
continuously enforced.

**Validation:** the new guard and PostgreSQL test module collect/run as 1 pass
and 12 database-dependent skips in the current environment. The exact offline
Gateway CI test selection, including the new guard, exits successfully. All
remaining duplicate test bodies in `test_postgresql.py` were compared before
removal and were byte-identical, so no unique assertion was lost. The hosted
Gateway CI check is tracked at the pushed head; no database or provider service
was used.

## 2026-11-30 — A92: separate owner connections from read-only projections

**Finding:** `index_auth_capabilities.integration.test.js` combined GitHub App
and Colab account-connection routes with public status, provider-call budget,
owner-profile, and capability projections. These tests exercise two distinct
contracts: owner-scoped connection state and read-only product-state
projection.

**Change:** moved the original two connection cases to
`owner_connections.integration.test.js` and the other five cases to
`capabilities_and_public_status.integration.test.js`. Both suites continue to
use the existing `test-support` fixture, MCP call helper, and migrated D1
database setup. Removed the mixed suite after migrating every test body.

**Validation:** compared all seven test bodies byte-for-byte with the parent
source and ran both new suites (7/7 pass). The full Sites `npm test` command
passes 267/267 tests, the Worker graph guard reports 92 acyclic/reachable
modules, and the generated workload registry is current. This test-only batch
does not alter runtime behavior, schemas, migrations, or provider policy.
Exact-head CI and review are recorded separately from local test evidence.

## 2026-11-30 — A91: split prepare and execution tool contract suites

**Finding:** `experiment_tools.integration.test.js` mixed eight
`experiment_prepare` cases with three `experiment_submit` authorization cases
and one retired-Runner-route case. A contributor tracing fixed-plan defaults,
source-artifact binding, validation and idempotency had to scan the same suite
as the exact-plan authorization path.

**Change:** moved the existing assertions into
`experiment_prepare.integration.test.js` (8 cases) and
`experiment_execution_tools.integration.test.js` (4 cases). Kept the shared
Worker fixture and MCP call helper as the single test-support owners. Removed
the mixed suite after migrating every test block without changing assertion
content.

**Validation:** compared all 12 extracted test blocks byte-for-byte with the
blocks in the parent source and ran both new files (12/12 pass). The complete
Sites command `npm test` passes 267/267 tests, the Worker graph guard passes
for 92 acyclic/reachable modules, and registry freshness passes. No runtime,
database migration, public MCP schema or provider behavior changed. Exact-head
CI for the pushed test-only candidate is tracked separately in Project status.

## 2026-11-30 — A90: refresh the architecture map and close the dispatch audit

**Finding:** the repository map's lead stated that the Python package-boundary
guard did not cover Gateway even though A75 had added Gateway acyclicity. Its
large-file inventory still described the PR #70 source checkpoint and named
the old monolithic training test. The A7 task also remained open after A87
moved prepare routing and the remaining dispatcher had become policy-free
routing over exact approved plans.

**Change:** refreshed the map's current structural snapshot to the measured
candidate: Python core 42 modules/158 runtime import edges, Gateway 41/105,
Sites Worker 92/355, with each graph acyclic under its static guard and all
Worker modules reachable. Replaced stale hotspot counts with measurements of
the current Worker dispatcher, lifecycle, contract, and split integration
tests. Marked A7 implemented with its explicit scope and retained caveats.

**Validation:** `node scripts/check-worker-architecture.mjs` reports 92
acyclic/reachable Worker modules. The existing Python graph helper reports 42
core modules/158 edges and 41 Gateway modules/105 edges, with no cycles.
`gateway/.venv/bin/python -m pytest -q tests/test_package_boundaries.py`
passes (9 tests); the system Python does not have pytest installed.
`git diff --check` passes. This batch changes documentation only; it does not
claim dynamic-import analysis, full service behavior, review, merge, deploy,
or live provider acceptance. The graph boundaries and current source SHA are
stated in `repository-map.md`.

## 2026-11-30 — A86: complete the backlog/history separation

**Finding:** an audit after A85 showed its initial extraction had moved 37
standalone progress paragraphs but left 30 list-form progress notes embedded in
task descriptions. The task pool and evidence log were still split across two
locations, so A85 had not met its stated acceptance condition.

**Change:** moved the remaining 30 list notes and rebuilt the progress-log
appendix from the source backlog in original order. All 67 original progress
notes are now preserved verbatim in one location. The backlog has no inline
progress notes and is 582 lines shorter than the pre-A85 version.

**Validation:** extracted all 67 notes from the pre-A85 commit and verified
each exact block is present in the progress appendix. A source scan confirms
no `Progress` entries remain in the task pool; `git diff --check` passes. This
documentation-only correction does not require runtime tests.

## 2026-11-30 — A87: give experiment preparation routing a domain owner

**Finding:** the authenticated MCP dispatcher mixed transport dispatch with
provider-specific preparation policy: Colab selection, registered workload
default resolution, cleanup-bound Kaggle artifact selection, and routing to
RunPod, the delegated provider adapter, or Modal CPU. This made the public
prepare path's ownership less clear than the neighboring submit and lifecycle
domains.

**Change:** introduced `worker/experiment_prepare_dispatch.js` with one
owner-bound `prepareExperiment` interface. It owns the existing preparation
branches and passes only the source-token and Modal account-evidence ports it
needs. The MCP dispatcher now hands off preparation while retaining auth,
argument validation, response/error projection, and the other tool routes.
Public MCP inputs, plan behavior, provider boundaries and authorization rules
are unchanged.

**Validation:** the full Sites suite passes 267/267. The Worker dependency
graph remains acyclic and reachable across 92 runtime modules. Worker build,
artifact validation, generated registry freshness, and `git diff --check` pass.
No provider calls, budget/admission or credential changes, hosted data changes,
or deployments occurred. Exact-head CI follows the source/docs commit.

## 2026-11-30 — A89: refresh the release snapshot after source/test batches

**Finding:** `docs/STATUS.md` still identified A83 as the latest runtime source
after A87 changed the prepare-routing composition and A88 reorganized the
training integration tests. Its exact-head CI note was also behind the live
PR.

**Change:** refreshed the top status snapshot from GitHub's PR metadata,
workflow runs, submitted reviews and review threads. It now distinguishes A87
runtime code from A88 test-only changes, records A88's observed check state,
and retains the 2026-11-29 Site/provider observation as dated historical live
state.

**Validation:** cross-checked the PR head, open/unmerged state, review count,
inline thread count and each A88 workflow against GitHub. `git diff --check`
passes. No source code, provider configuration, credential, budget, hosted
database, or deployment changed; GitHub checks for this documentation commit
are pending.

## 2026-11-30 — A88: split owner-selected training tests by contract

**Finding:** `training_registration.integration.test.js` held three distinct
end-to-end contracts in one 639-line file: registration ownership and
repeatability, GitHub-selected immutable source inspection, and MAP plan
authorization/budget/cleanup. They share a domain fixture but have separate
failure modes and dependencies.

**Change:** kept the registration case in its existing file and moved GitHub
source selection and MAP plan authorization to dedicated integration test
files. Each file now imports only the operations and fixture it exercises; the
shared migration-backed D1 fixture remains the common setup owner. Assertions
and MCP contracts were moved without rewriting behavior.

**Validation:** all three focused integration cases pass, and the complete
Sites suite passes 267/267. Worker build and artifact validation pass; the
92-module graph is acyclic/reachable and `git diff --check` passes. Exact-head
CI follows the commit. No provider calls or hosted changes occurred.

## 2026-11-30 — A85: separate the task pool from completed-batch evidence

**Finding:** `refactoring-backlog.md` mixed its active task pool with 67 detailed
implementation notes. A84 had established `refactoring-progress.md` as the
authority for batch findings, changes, and validation, but the backlog still
duplicated that history and made remaining work harder to scan.

**Change:** the initial migration moved 37 standalone progress paragraphs into
this log. It did not move the 30 progress notes formatted as list items; that
gap is corrected in A86. Original wording remains available in source history.

**Validation:** the initial script checked its extracted standalone paragraphs
and `git diff --check`, but did not detect list-form progress notes. The
post-commit audit found the omission; see A86 for complete validation.

## 2026-11-30 — A84: separate current release state from architecture history

**Finding:** the opening section of `docs/STATUS.md` repeated exact-head CI and
per-batch architecture details already owned by this progress log. It also
mixed current release facts with that historical sequence.

**Change:** condensed the opening status section to the current PR/source,
latest local validation, GitHub review state, dated live-state observation and
release gates. Kept detailed A65–A83 batch evidence here and retained the
dated product snapshots later in `STATUS.md` as explicitly historical. ADR
0034 records the documentation ownership rule; the architecture index points
to the current-state and evidence authorities.

**Validation:** manually checked that the current PR head/source SHAs, A83
test counts, review counts, last live-state date and open release gates remain
represented. Historical checkpoint sections were not edited. `git diff
--check` passes; exact-head CI follows the documentation commit. No runtime,
provider, credential, budget, database, admission, or deployment operation
occurred.

## 2026-11-30 — A83: give HTTP JSON decoding one owner

**Finding:** bounded request and response readers separately implemented
strict UTF-8 decoding and JSON syntax parsing. Their stream collection and
error/shape contracts differ, but these codec operations do not.

**Change:** added `json_codec.js` as the Worker owner of fatal UTF-8 decoding
and JSON syntax parsing. Request parsing retains arbitrary JSON values and
native parser errors; response parsing retains object-only validation and
caller-specific error mapping. Existing size bounds, abort/cancel behavior,
empty-body policy, and form decoding stay in their respective HTTP boundaries.
The architecture guard rejects local JSON or fatal UTF-8 decoding in either
boundary. ADR 0033 records this division and the duplicate-key limitation.

**Validation:** full Sites suite passes 267/267, including codec, request,
response, and architecture-guard coverage. The Worker dependency graph is
acyclic and reachable across 91 runtime modules. `npm run build`, artifact
validation, and `git diff --check` pass. No
provider, credential, budget, admission, deployment, or experiment operation
occurred. Exact-head checks pass: CI `46321750080`, Project bridge
`46321750165`, and Sites provider runtime `46321750091`. A read-only
independent Security Review found no concrete issue in this batch; this is not
a full-PR Security Review.

## 2026-11-29 — A82: give bounded provider JSON responses one decoder

**Finding:** Modal CPU, RunPod, and authenticated provider-adapter clients
already shared bounded response byte collection but each implemented fatal
UTF-8 decoding, `JSON.parse`, and JSON-object shape validation locally. Their
limits, abort behavior, and public errors are distinct and must remain local.

**Change:** `http_response_body.js` now exposes
`readBoundedJsonObject(response, options)`, composed on its existing bounded
byte reader. The three provider clients delegate decoding and shape validation
to it while retaining their response bounds, HTTP policy, cancellation, and
public errors. The Worker architecture check prevents these clients from
reintroducing the direct byte-decoder pattern.

**Validation:** full Sites suite passes 265/265, including the architecture
check and new helper cases for valid objects, arrays, malformed JSON, and
invalid UTF-8. Worker module graph remains acyclic and reachable across 90
runtime modules. Exact-head CI `46271176697`, Project bridge `46271176761`, and
Sites provider runtime `46271176786` pass. No provider, credential, budget,
admission, deployment, or live experiment operation occurred. Independent
batch review remains pending.

## 2026-11-29 — A81: share JSON byte decoding across RunPod API versions

**Finding:** RunPod v1 and v2 independently decoded bounded HTTP response
bytes, accepted duplicate keys, and translated malformed JSON to provider
errors. Their outer contracts differ: v1 List Pods returns an array, while v2
responses require objects; v2 also has a secret-bearing error-detail rule.

**Change:** `gpu_control.json_object.load_json_value` now owns bounded UTF-8
and JSON decoding with duplicate-key rejection, while `load_json_object`
applies the object-shape contract on top. Both RunPod clients use the shared
decoder for success and error payloads. Version-specific shape validation,
error wording, status policy and secret redaction remain at their boundaries.
The package-boundary guard now prevents direct `json.loads` in both API
clients.

**Validation:** root suite passes 675 tests, with one skipped and five
subtests; focused decoder/RunPod/package-boundary tests pass. The core graph is
acyclic at 42 modules/158 explicit runtime edges; Gateway remains 41/105.
Exact-head CI `46270704261`, Project bridge `46270704258`, and Sites provider
runtime `46270704329` pass. No provider, credential, budget, admission,
deployment, or live experiment operation occurred. Independent batch review
remains pending.

## 2026-11-29 — A80: share the JSON object decoder for authenticated bytes

**Finding:** persisted contracts used `gpu_control.json_object`, but RunPod
log-result verification and Orbitune acceptance each carried another
UTF-8/de-duplicate/JSON/object-shape implementation. Those authentication and
schema boundaries are distinct; the underlying object decoder is not.

**Change:** `gpu_control.json_object.load_json_object` now accepts bytes as
well as text, performs bounded UTF-8 decoding, and exposes structured parser
failure reasons. RunPod and Orbitune keep their marker checks, size limits,
authentication, schema validation, error classes and exact user-facing errors.
The AST architecture guard prevents direct `json.loads` in the two byte
contracts and existing persisted contracts. ADR 0030 records the broader
ownership boundary.

**Validation:** root Python suite passes 671 tests, with one skipped and five
subtests passing. Gateway suite passes 578 tests, with 26 skipped and one
existing Starlette deprecation warning. The core graph contains 42 modules and
156 explicit runtime edges and remains acyclic; the Gateway graph remains 41
modules and 105 edges. Focused decoder, RunPod result, Orbitune acceptance, and
package-boundary tests pass 85, with one skipped. No provider, credential,
budget, admission, deployment, or live experiment operation occurred.
The exact source commit `d2fd4feb19e485c8a218cfe431d4166ddd9d82e4` passes CI
run `46270030173`, Project bridge run `46270030076`, and Sites provider runtime
run `46270030105`. Independent batch review remains pending.

## 2026-11-29 — A79: give Python UTC timestamp syntax one owner

**Finding:** execution, pricing, human authorization, lifecycle, result,
provider-finalization, controller, selection, RunPod and Gateway modules had
parallel ISO parsing or canonical `Z` formatting code. Whitespace acceptance
and public errors legitimately differ by contract, but the underlying codec
had no single owner.

**Change:** `gpu_control.utc_timestamp` now owns ISO UTC parsing, timezone
validation/normalization, and canonical `Z` formatting. Domain modules retain
their existing type validation, whitespace behavior, exception classes,
messages, and error ordering. `providers.runpod_time` maps the common codec to
RunPod-specific errors. Selection and Gateway timestamp producers use the same
formatter; Docker's timestamp-to-epoch conversion uses the generic ISO parser,
preserving explicit offsets. The AST guard rejects duplicate direct
parser/formatter implementations across core and Gateway runtime modules. ADR
0031 records the boundary and its limits; ADR 0029 now points to this shared
owner.

**Validation:** the root Python suite passes 667 tests, with one skipped and
five subtests passing. The Gateway suite passes 578, with 26 skipped and one
existing Starlette deprecation warning. The reusable core graph contains 42
modules and 154 explicit runtime edges and remains acyclic under the guard's
scope; the Gateway graph remains 41 modules and 105 edges. Focused timestamp,
package-boundary, execution, pricing, lifecycle, result, authorization,
finalization, RunPod, and Gateway tests pass. No provider, credential, budget,
admission, deployment, or live experiment operation occurred. Source commit
`bf88e5dfadc57c9b88b2444735407e12844ab401` is pushed to PR #72. Its exact-head
CI `46269019731`, Project bridge `46269019751`, and Sites provider runtime
`46269019716` all pass.

## 2026-11-29 — A78: bound approved execution-plan JSON

**Finding:** approved-plan strings had field-level validation, but their
persisted JSON decoder had no whole-input ceiling. The exact schema and
per-field limits keep every valid plan comfortably below 64 KiB.

**Change:** the shared `gpu_control.json_object` decoder now enforces a 64 KiB
limit at the execution-plan boundary. An oversized but otherwise valid JSON
input is rejected before parsing. ADR 0030 records the bound.

**Validation:** focused JSON and execution-contract tests pass, and the full
root suite passes locally with `PYTHONPATH=src` (659 passing, one skipped, five
subtests). Source commit `79248cc` is pushed to PR #72; exact-head CI
`46267356809`, Project bridge `46267356771`, and Sites provider runtime
`46267356750` all pass.

## 2026-11-29 — A77: centralize persisted contract JSON decoding

**Finding:** execution plans, lifecycle receipts/observations, result manifests,
and provider result captures each implemented JSON object decoding with
duplicate-key rejection. Their size ceilings and public errors differ, but the
core parser had been copied four times.

**Change:** `gpu_control.json_object` now owns JSON decoding, duplicate-key
rejection, object-shape validation, and optional UTF-8 byte bounds. The four
domain modules retain their own size policy and translate the shared error into
their existing public error classes. An AST architecture test prevents direct
`json.loads` calls in those contract modules. ADR 0030 records the boundary.

**Validation:** focused JSON, package-boundary, execution, lifecycle, result,
and provider-capture tests pass 97/97. The full root suite passes locally with
`PYTHONPATH=src`; 659 tests are collected (one skipped). The reusable core graph
contains 41 modules and 144 explicit runtime edges and is acyclic under the
guard's scope. Source commit `b9d2a91` is pushed to PR #72; exact-head CI
`46267027030`, Project bridge `46267027008`, and Sites provider runtime
`46267027058` all pass.

## 2026-11-29 — A76: give RunPod evidence timestamps one owner

**Finding:** catalog pricing, current pricing, account occupancy, and Pod
reconciliation each implemented UTC parsing or formatting. Their whitespace
rules and error messages differed implicitly, and occupancy also parsed
timestamps inline.

**Change:** `providers/runpod_time.py` now owns timezone validation, ISO
parsing, and UTC `Z` formatting. Callers pass their established error messages
and retain their input contract. An AST architecture test prevents direct
timestamp parsing or duplicate `Z` formatting in other RunPod modules. ADR
0029 records the ownership decision and guard limits.

**Validation:** the focused package-boundary and RunPod timestamp, pricing,
occupancy, and reconciliation tests pass 44/44. The full root suite passes
locally with `PYTHONPATH=src`; the reusable core graph contains 40 modules and
140 explicit runtime edges and is acyclic under the guard's scope. No provider,
credential, budget, admission, or deployment action occurred. Source commit
`2b31faf` is pushed to PR #72; exact-head CI `46266140700`, Project bridge
`46266140683`, and Sites provider runtime `46266140703` all pass.

## 2026-11-29 — A75: remove Gateway OAuth and Store import cycle

**Finding:** `local_oauth.py` imported `GatewayError` from the service layer
and table metadata from `store.py`; migrations imported OAuth table objects
from `local_oauth.py`; provider selection imported `Store` only for type
annotations. These edges formed the remaining Gateway implementation cycle.

**Change:** moved `GatewayError` to the leaf `errors.py`; `service.py` imports
the same class, preserving its historical import path, while route and auth
modules import the contract owner. Moved OAuth table definitions into
`oauth_schema.py` with an independent `MetaData`; local OAuth imports the same
table objects, while migrations and the owner-migration utility depend on the
schema owner. `Store.initialize` creates this metadata explicitly. The
provider-selection `Store` import is type-only. Root package-boundary tests
now enforce acyclic explicit runtime imports across Gateway implementation
modules.

**Validation:** root Python suite passes 650 tests (one skipped, five
subtests); Gateway suite passes 577 tests (26 skipped). The Gateway graph has
41 implementation modules and 105 explicit runtime edges, acyclic under the
guard's stated scope. Exact-head checks for source commit
`70ff6895fba4304658f72c5b004beb59add5ad6d` pass: CI `46264648671`, Project
bridge `46264648661`, and Sites provider runtime `46264648674`. The `review`
skill requires selecting Bugbot or Security Review before running one; that
selection is pending. This is not a full-PR security review.

## 2026-11-29 — A74: isolate provider contracts and worker composition

**Finding:** `local_backend.py` imported result/data contracts through
`backends.py`, while `backends.py` lazily imported the provider registry to
construct worker adapters. The registry also imports adapter implementations,
forming an implementation/registry cycle. `worker.py` directly combined
contracts with composition.

**Change:** moved shared provider payloads and protocols to
`backend_contracts.py`; adapter implementations re-export the same contract
objects for existing type imports. Moved `build_backends` into
`backend_factory.py` and updated all repository call sites. Worker and local
container adapter now depend on the contracts/factory boundaries. Added
package-boundary assertions for those directions. The separate OAuth/store
cycle remains for A75; Gateway is not yet globally acyclic.

**Validation:** root Python suite passes 649 tests, with one skipped and five
subtests passing. Full Gateway suite passes 576, with 26 skipped. The explicit
Gateway implementation graph has 39 modules and 100 runtime import edges; the
provider adapter/registry cycle is removed, while the OAuth/store SCC remains.
Source commit `9a4c1e4f52468fed7b9e1369c538847c32068753` and follow-up
architecture-test commit `bf06be0f5641870b0a819873f7bce8ce875d896b` are pushed
to PR #72. The latest exact-head checks pass: CI `46264033244`, Project bridge
`46264033269`, and Sites provider runtime `46264033295`.
ADR 0027 records the boundary and explicitly leaves the OAuth/store SCC for a
separate batch.

## 2026-11-29 — A73: move provider contract error to its owner

**Finding:** `ProviderContractError` described the provider adapter contract
but lived in `providers/controller.py`. The lower-level finalization module
imported this shared contract through orchestration, reversing the intended
dependency direction.

**Change:** moved the class definition to `providers/base.py`; the controller
imports and re-exports the identical class object, preserving existing import
paths and exception identity. Finalization now depends directly on the base
contract. Added an AST-based package-boundary check that reports a concrete
cycle among explicit runtime imports of reusable core implementation modules.
The guard intentionally excludes `__init__.py` API aggregators and
`TYPE_CHECKING` imports, and does not cover Gateway or dynamic imports. ADR
0026 documents the owner and these limits.

**Validation:** the full root Python suite passes 648 tests, with one skipped
and five subtests passing; `PYTHONPATH=src` is required in this isolated
worktree because the package is not installed into its virtual environment.
The core implementation graph is acyclic under the guard's documented scope.
Independent read-only review found no concrete regression; it did not run
tests. Source commit `b4de05ae26e61b447e1569861bab8fe0582bdc6f` is pushed to
PR #72; exact-head CI run `46263332844`, Project bridge run `46263332679`, and
Sites provider runtime run `46263332686` all pass.

## 2026-11-29 — A69: make RunPod transport selection authoritative

**Finding:** the configuration reader selected relay only when adapter
settings were valid, while the provider client re-read the raw relay flag and
selected relay even when those settings were missing or malformed. A valid
direct API key could therefore make capabilities report RunPod configured
although construction of the explicitly selected relay client failed.

**Change:** `inspectRunpodConfiguration` now owns transport selection, adapter
readiness, and the pinned profile in one immutable outcome. Capabilities and
the RunPod client consume that outcome. Explicit relay selection fails closed
instead of falling back to a direct key, while the existing relay-specific
errors and `readRunpodConfiguration` projection remain compatible. The Worker
architecture check now confines `RUNPOD_USE_PROVIDER_ADAPTER` to the
configuration owner. ADR 0023 records the contract.

**Validation:** all 264 Sites tests pass; the Worker architecture guard passes
with an acyclic, reachable 90-module graph; D1 forward migration preserves
legacy rows and verifies cancellation/terminal history; Worker build and
artifact validation pass; `git diff --check` passes. Independent read-only
review found no concrete regression. The containing PR documentation head
`f2fcc51a64e50886418b3eb0363ce8625d4b09a6` passes exact-head CI run
`46261212447`, Project bridge run `46261212438`, and Sites provider runtime run
`46261212454`. No provider, credential, budget, admission, hosted database, or
deployment operation occurred.

## 2026-11-29 — A70: close common syntax escapes in configuration guards

**Finding:** environment-ownership checks used only a direct `env.NAME` regex.
The established single-owner rules could be bypassed by bracket notation or
direct object destructuring without changing runtime semantics.

**Change:** the shared Worker guard now detects dot access, optional-chain dot
access, string-literal bracket access, and direct destructuring from `env`.
Each detector self-checks representative syntax using a binding enforced by
the guard. ADR 0024 records the limits: this is a lightweight source check and
does not claim to analyze aliases or general JavaScript data flow.

**Validation:** all 264 Sites tests pass; the Worker guard passes with an
acyclic, reachable 90-module graph; D1 forward migration preserves legacy
rows and verifies cancellation/terminal history; Worker build and artifact
validation pass; `git diff --check` passes. Independent read-only review found
no concrete regression. No provider, credential, budget, admission, hosted
database, or deployment operation is part of this batch.
Source commit `6369d343c80213ed0ce981910cec5b23be5cb18e` is pushed to PR #72;
its exact-head CI run `46261732897`, Project bridge run `46261732869`, and
Sites provider runtime run `46261732992` all pass.

## 2026-11-29 — A71: remove the unused RunPod readiness facade

**Finding:** after A69 made `inspectRunpodConfiguration` the shared readiness
and transport authority, the exported `runpodConfigured` boolean wrapper had
no production caller. Keeping it created a second internal projection that
could drift from the structured configuration result.

**Change:** removed the unused wrapper and migrated its tests to assert the
configuration owner's `configuration`/`blocker` result directly. The public
MCP response and provider errors remain unchanged. ADR 0023 now records this
cleanup.

**Validation:** focused RunPod tests pass 12/12; all 264 Sites tests pass; the
Worker architecture guard and 90-module graph pass; D1 migration replay,
Worker build, artifact validation, and `git diff --check` pass. Repository-wide
search confirms no production caller remains, and independent read-only review
found no concrete regression. Source commit
`b2f0908a745e76ded5f26c928bed10ce8e2cb73c` is pushed to PR #72; its
exact-head CI run `46262030574`, Project bridge run `46262030553`, and Sites
provider runtime run `46262030558` all pass. No provider or account action
occurred.

## 2026-11-29 — A72: share provider configuration per Capabilities response

**Finding:** `getExperimentCapabilities` validated Modal CPU and RunPod
configuration to decide route readiness, then parsed both profiles again to
populate workload details. One response therefore repeated the same
environment interpretation.

**Change:** pass the validated Modal CPU and RunPod snapshots into the
workload-entry projection. It now only combines normalized values and does not
re-read those provider profiles. ADR 0025 records this request-local snapshot
boundary.

**Validation:** capability integration and RunPod provider suites pass 19/19;
all 264 Sites tests pass; the Worker architecture guard and 90-module graph
pass; D1 migration replay, Worker build, artifact validation, and
`git diff --check` pass. Independent read-only review found no concrete
regression; its suggestion to remove the now-unused environment parameter was
applied before commit. No provider or account action occurred.
Source commit `431a731534612a8f31f9795262b1e6ad2ae082d4` is pushed to PR #72;
its exact-head CI `46262459718`, Project bridge `46262459724`, and Sites
provider runtime `46262459744` all pass.

## 2026-11-29 — A57: share canonical bytes for signed Gateway authorizations

**Finding:** the paid-execution and provider-credit authorization bridges
contained separate copies of the same canonical JSON encoding. Because these
bytes are signed, a serialization difference could make valid signatures
incompatible or create a second interpretation of the signed payload.

**Change:** both bridges now use `gpu_control.canonical_json` after their
existing exact-dict, scalar-type, per-field, and total-byte validation. The
bridge-specific exceptions and size ceilings remain local. Gateway CI now
runs both signed-envelope contract suites, and the root canonical JSON test
guards that each bridge calls the shared implementation.

**Validation:** the focused Python suite passes 58 tests, including both
signature verification suites and the architecture guard. Exact-head GitHub
CI run 1187, Project bridge run 983, and Sites provider runtime run 726 all
pass at source commit
`c519927ca7cab010732dc6faeb3627171c35ca82`. A Codex Security diff scan was
attempted but could not resolve the current linked worktree as a non-bare Git
worktree with a resolvable HEAD; no scan was created and independent security
review remains outstanding. No provider or external service was contacted by
the code change.

## 2026-11-29 — A58: centralize Gateway plan and request digests

**Finding:** Gateway `plan_fingerprint()` and service `digest()` independently
encoded JSON and calculated raw SHA-256 values, while the reusable core already
owned canonical JSON and namespaced fingerprints. This duplicated a persisted
identity rule across the core and the retained Gateway.

**Change:** added `sha256_digest()` to the core canonical JSON module;
`sha256_fingerprint()` now derives its existing `sha256:` representation from
it. Gateway plan fingerprints and request hashes call the raw-hex helper,
preserving their 64-character persisted values. A root architecture guard
enforces this boundary, and the Gateway CI selection now includes its v2 plan
contract suite.

**Validation:** 126 focused tests pass, including the legacy plan fingerprint
vector and Gateway experiment API behaviors. Exact-head GitHub CI run 1189,
Project bridge run 985, and Sites provider runtime run 728 all pass at source
commit `8bdb550b44f4f652bebf1cf744fc85f3f453b638`. Independent security review
remains outstanding because the Codex Security scanner could not resolve this
linked worktree; no scan was created. No provider or external service state
changed.

## 2026-11-29 — A56: centralize Modal CPU source and image identity

**Finding:** the same fixed Modal CPU repository, source SHA, registered image
digest, and image fingerprint were parsed independently by plan validation,
prepare, capability projection, health checks, submission, and lifecycle
result verification. Configuration drift could make these routes disagree
about the source or runtime image that a plan actually binds.

**Change:** added `worker/modal_cpu_configuration.js` as the normalized
configuration authority. Consumers now use its immutable, fail-closed profile;
the architecture check rejects direct reads of these environment bindings
outside the new boundary. Added focused tests for valid, malformed, and absent
configuration. Public tool schemas, persisted plan fields, and provider
payloads remain unchanged.

**Validation:** all 255 Sites tests pass; the Worker architecture graph is
acyclic and reachable across 89 runtime modules; D1 forward migration replay,
Worker build, artifact validation, and `git diff --check` pass. Artifact
validation was rerun after build completion because the two commands share
the generated directory. Source commit `1e37018623fbd6e5c50fa94a1f60463b20dc927d`
is pushed to PR #72. GitHub reports no exact-head run/status yet. No provider,
credential, budget, admission, database, or deployment state changed.

## 2026-11-29 — A55: split Worker integration contracts by domain

**Finding:** `worker/index.test.js` had grown to 1,873 lines and mixed owner
authentication/capabilities, Modal GPU policy, Modal CPU lifecycle, generic
experiment tools, and delegated-run recovery in one editing and review unit.
This made focused parallel work collide on one file and obscured which contract
each scenario protected.

**Change:** moved the 38 existing scenarios into five focused integration
files: authentication/capabilities, Modal GPU policy, Modal CPU lifecycle,
experiment tools, and delegated lifecycle. Extracted the shared fake
environment and plan builders into
`test-support/worker_integration_fixtures.js`; migration-backed database
setup continues to use the existing shared D1 fixture. No scenario or runtime
contract was intentionally changed.

**Validation:** all 253 Sites tests pass; the Worker architecture check remains
acyclic and reachable across 88 runtime modules; registry freshness, migration
replay, Worker build, artifact validation, and `git diff --check` pass. The
original file had 38 test declarations and the five replacements contain the
same 38. Source commit `ca83b4d9d267a12663ad328cc328d60da6ca0fb6` is pushed to
PR #72. Exact-head CI run 1182 and Project bridge run 978 both pass; all six
exact-head checks are green. No provider, credential, budget, admission,
deployment, or live database state changed.

## 2026-11-29 — A49: share the migrated D1 adapter in Colab lifecycle tests

**Finding:** `google_colab_lifecycle.integration.test.js` rebuilt the full
ordered Sites migration schema and a partial D1 `prepare/bind/first/all/run`
adapter already owned by `test-support/migrated_sites_database.js`. The test
also had its own SQLite close path. This let the Colab lifecycle fixture drift
from the other migration-backed integration tests.

**Change:** switched the lifecycle integration test to the shared migrated
database adapter. Provider-response simulation, encrypted-token setup, plan
seeding, and lifecycle assertions remain local because they express this
test's recovery contract.

**Validation:** focused lifecycle test passes 1/1; `npm test` passes all
253 Worker tests and the 88-module graph remains acyclic/reachable. D1 forward
migration replay, Worker build, artifact validation, and `git diff --check`
pass. Source commit
`4ff258538348ef416ab6dfadec7fe4a3b0c87118` is pushed to PR #72; exact-head CI
run 46245930673 and Project bridge run 46245930661 both pass. The test-support
module remains outside the packaged Worker runtime. No provider, credential,
budget, admission, deployment, or live database state changed.

## 2026-11-29 — A50–A52: normalize owner-connection D1 test fixtures

**Finding:** GitHub App connection, MCP OAuth, Colab connection, training
authorization, and the hosted Colab MCP client each carried their own
SQLite/D1 adapter or ordered subset of migration loading. These duplicated the
full-schema setup already owned by `test-support/migrated_sites_database.js`.

**Change:** moved these suites onto the shared current-schema adapter. OAuth
protocol setup, encrypted-token handling, owner selection, plan seeding, and
provider response simulation remain in their respective tests. The migration
subset switches in MCP OAuth tests were removed because both paths now use the
same ordered current schema.

**Validation:** 23 focused GitHub/MCP OAuth tests, six focused Colab connection
and training authorization tests, and five focused Colab MCP client tests
pass. The full Sites suite passes 253/253; D1 forward migration replay, the
88-module architecture check, Worker build, artifact validation, and
`git diff --check` pass. Source commits
`ca31a3deb0aec0e5c78f8c56cc426d9daad6e0a3`,
`1acfc6b820eefe2cb724c48f06730fb254d441d9`, and
`bc1be368b87a76786331966aab822882e3749cac` are pushed to PR #72; exact-head
CI/project-bridge pairs 1174/970, 1175/971, and 1176/972 all pass. No runtime,
provider, credential, admission, budget, or deployment behavior changed.

## 2026-11-29 — A53: finish Sites SQLite fixture normalization

**Finding:** two remaining integration locations still created `DatabaseSync`
directly. The read-model suite duplicated a real-migration `all()` adapter;
`index.test.js` repeated GitHub and Colab connection schemas and DB bindings.

**Change:** moved both onto `test-support/migrated_sites_database.js`. The
remaining hand-written query-result fakes stay because they deliberately
isolate read projections and SQL contracts rather than SQLite behavior.

**Validation:** all 253 Sites tests pass; migration replay, Worker build and
artifact validation pass. The 88-module graph remains acyclic/reachable.
Commit `c4d534abbbe02211c1d08780d80262ef87dc3a02` is pushed to PR #72; exact-
head CI 1178 and Project bridge 974 pass.

## 2026-11-29 — A54: guard one SQLite fixture owner

**Finding:** after migration, no test needs to import `node:sqlite` outside
the shared database fixture. Without an architecture guard, a future test
could silently reintroduce a partial schema or divergent D1 adapter.

**Change:** `check-worker-architecture.mjs` now rejects direct `node:sqlite`
imports from Worker tests and additional test-support modules, while allowing
the single `migrated_sites_database.js` owner.

**Validation:** the architecture script passes across 88 runtime modules and
its three graph tests pass. Exact-head CI 1179 and Project bridge 975 pass on
`c6a88abc71757b239e0a027bf97a105111f6cb9c`. No product code, dependencies,
provider, budget, authentication, or deployment behavior changed.

## 2026-11-29 — A45: give MCP integration tests one request contract

**Finding:** five Worker integration-test files each constructed the same
authenticated `tools/call` request envelope, including the Sites identity
header and JSON-RPC shape. A change to that test transport could drift across
the run list, cancellation, provider health, registration and general Worker
contract suites.

**Change:** added `sites/gpu-control-sites/test-support/mcp_tools_call.js`
and migrated those five suites to its shared helper. This is test-only support;
it is outside the packaged Worker runtime graph. Each test still chooses the
identity, tool, arguments and assertions locally. No product protocol or
runtime behavior changed.

**Validation:** 63 focused Worker integration tests pass; the 86-module Worker
runtime graph remains acyclic; the Worker build copies the same 86 modules and
the Site artifact validates. The full Sites suite passes 247/247, migration
replay passes, and `git diff --check` is clean. Read-only Security Review found
no actionable issue in the change. Commit `3ca5111bacbaf1c6d0539687a8f58bf56a14373b`
is pushed to PR #72; exact-head CI run 46234665637 and Project bridge run
46234665634 both pass. No provider, credential, budget, admission or deployment
action was performed.

## 2026-11-29 — A46: finish centralizing Site-owner tools/call test requests

**Finding:** `index.test.js` still built the capabilities and malformed-input
requests directly, and the artifact integration test had a second custom
request builder. Those requests used the same Site-owner MCP transport shape
as A45.

**Change:** routed those remaining requests through
`test-support/mcp_tools_call.js`, preserving explicit JSON-RPC IDs for each
case. OAuth bearer and protocol-negotiation tests retain their own request
construction because their authentication/transport contracts differ. No
production code or runtime behavior changed.

**Validation:** all 247 Sites Worker tests pass; D1 migration replay, the
86-module acyclic architecture check, Worker build, artifact validation and
`git diff --check` pass. Read-only Security Review found no actionable issue.
Commit `4147ee5891285edaf64616b5166d1aa756ab33ad` is pushed to PR #72;
exact-head CI run 46235132007 and Project bridge run 46235132009 both pass.
No provider, credential, budget, admission or deployment action was performed.

## 2026-11-29 — A47: split training registration integration contracts

**Finding:** one 707-line integration test combined basic owner-scoped
registration, GitHub App repository selection and source inspection, and MAP
plan authorization/budget/cleanup behavior. Its shared in-memory D1 schema,
environment and MCP transport fixture were embedded in the same test body, so
each scenario inherited unrelated setup and state.

**Change:** extracted the focused D1/MCP fixture to
`sites/gpu-control-sites/test-support/training_registration_fixture.js` and
split the test into three independently understandable contracts: registration
and owner scope, selected GitHub source, and MAP plan lifecycle. Each contract
gets a fresh database and closes it after the case. The fixture remains outside
the Worker runtime package.

**Validation:** the focused file passes 3/3 cases; the complete Sites suite
passes 249/249 tests and its 86-module Worker graph remains acyclic. D1 forward
migration replay, Worker build, artifact validation, and `git diff --check`
pass. No runtime behavior, provider state, credentials, admission, budgets or
deployment changed. This is a local candidate until committed and pushed.

## 2026-11-29 — A48: refresh measured architecture snapshot after A47

**Finding:** `repository-map.md` still reported A36 line counts for the
training registration and broad Worker integration test, and still pointed at
PR #70 as the current source/release checkpoint. Those measurements no longer
described the A47 source candidate or current PR #72.

**Change:** refreshed the map's candidate reference and measured test/module
structure from the A47 source batch. Kept the map's scope explicit: line counts
describe source shape and do not prove deployment or runtime acceptance.

**Validation:** compared each recorded line count with `wc -l` on the same
checkout and confirmed the Worker runtime count remains 86. Documentation-only;
no application code or runtime state changed.

## 2026-11-29 — A44: give Worker reachability one contract owner

**Finding:** packaging and the graph fixture separately compared the runtime
module list with the static import closure. Adding the same check to the
architecture guard would create a third implementation of one invariant.

**Change:** `assertWorkerRuntimeReachable` now owns this invariant. Both the
runtime copier and architecture guard call it; a synthetic orphan fixture
asserts the shared error contract. The current 86-module Worker graph has no
orphaned runtime modules, so the change preserves the packaged module set.

**Validation:** focused graph fixtures, Worker architecture check, and
runtime packaging pass. Exact-head CI run 1133 and Project bridge run 929 pass
on implementation commit `c93d4fd1a02241b2c799351d43fc667f236fe679`. No
runtime behavior, dependencies, provider state, secrets, or deployment
changed.

## 2026-11-29 — A43: make missing GitHub setup actionable from chat

**Finding:** live `experiment_capabilities` knew the GitHub App was not
configured but returned `github_connection_status` as its next action. The
status tool then returned the same blocker with no setup link. Following the
advertised action therefore repeated a read without moving the owner toward
source access.

**Change:** the authoritative setup-guide URL now lives with the GitHub App
connection contract. Capabilities returns it with `GITHUB_APP_NOT_CONFIGURED`
and exposes no retry action. GitHub status, start, and repository-list
responses return the same one-time administrator setup link and blocker;
partial OAuth/encryption configuration is reported as blocked rather than
`ok`. Tool descriptions, the operator Skill, and setup documentation instruct
agents to stop retrying status/start and continue only after server setup is
complete. Owner GitHub authorization remains one-time and repository scoped.

**Validation:** focused Worker tests pass 42/42; the full Sites Worker suite
passes 247/247, its 86-module dependency graph is acyclic, Worker build and
artifact validation pass, and `git diff --check` passes. Tests cover absent App
configuration and partial App-only configuration. No credentials, hosted
settings, provider state, deployment, or experiment changed.

**Release boundary:** pushed in PR #72 as source commit
`32955b4c4ab9e0eacd49fc9c0c43596e365bb570`; exact-head CI run 1127 and Project
bridge run 923 pass. The subsequent docs-only status refresh is commit
`ba8dccc1643775eebe77ba251fc6fe074e72c570`; exact-head CI run 1128 and Project
bridge run 924 pass. A second docs-only clarification is commit
`f86ae728c3264fb00b5930de464bba161f409511`; exact-head CI run 1129 and Project
bridge run 925 pass. No exact-head independent security review is submitted,
and the source is not deployed. The live Site still reports
`GITHUB_APP_NOT_CONFIGURED`; this contract fix does not configure the GitHub
App or create GitHub credentials.

## 2026-11-29 — A0/A1: refresh the authenticated ChatGPT use boundary

**Finding:** a fresh owner-authenticated `experiment_capabilities` call
confirmed that the current ChatGPT identity is authorized, and that registered
Kaggle/Hugging Face GPU workloads remain exposed. The owner-selected source
route still reports `GITHUB_APP_NOT_CONFIGURED`; a separate GitHub connection
status call reports `configured=false` and `connected=false`. The same live
capability response contradicts itself about Modal GPU admission and budget
availability: the provider is disabled, the nested budget row says admission
enabled, the owner-selected budget view says unavailable, and the top-level
policy says ready. Source-side A42 removes duplicate adapter budget authority,
but the live response proves that correction is not yet deployed.

**Product consequence:** the owner can use registered free GPU workloads from
the authenticated ChatGPT MCP, but cannot yet select and run a new GitHub model
repository through the intended owner-bound flow. A public Site URL remains
compatible with the product only while execution is bound to the authenticated
owner; the current check confirms this owner's authorization, not denial from a
separate signed-in account.

**Validation:** PR #72 includes source commit
`1e97590e644b2176e00840a681834514eb124154`; its exact-commit CI run 1131 and
Project bridge run 927 succeeded. The PR remains open and unmerged, with no
submitted GitHub reviews. The Codex Security diff-scan setup accepted the
exact range but the scanner failed to start with
`Review changes requires a non-bare Git worktree with a resolvable HEAD`; this
is not a completed security review. No provider health, prepare, submit,
credential, budget, admission, migration, or deployment action was taken.

**Next:** finish the owner-bound GitHub App configuration, obtain the exact-head
independent security review and protected-branch approval, deploy only the
reviewed source plus required migrations, then verify a conversational
owner-selected run and cleanup. Verify denial from a different signed-in
ChatGPT identity before claiming full cross-account isolation. Keep the task
active until both practical owner usability and the unauthorized-use boundary
have current evidence.

## 2026-11-29 — A37: keep unconfirmed provider cleanup non-terminal

**Finding:** the training Worker accepted a provider's `succeeded`, `failed`,
or `cancelled` execution state before checking cleanup confirmation. A success
response could therefore offer checkpoint/artifact retrieval while the D1 run
remained `dispatching`, creating conflicting lifecycle signals.

**Change:** terminal provider execution without confirmed cleanup now projects
as `cleanup_pending`, retains the original execution state separately, exposes
only `training_status` for the same run, is not persisted as a terminal result,
and direct checkpoint/artifact calls are rejected until cleanup is confirmed.
The MCP contract and operator Skill state the same rule. Added an integration
regression asserting that success plus unknown cleanup cannot produce a
terminal D1 record or retrieve result data.

**Validation:** the full Sites suite passes 240/240, the Worker import graph
remains acyclic across 86 modules, and the Worker build, artifact validation
and `git diff --check` pass. No provider was contacted; no admission,
credential, or deployment setting was changed.

**Release note:** one-owner allowlisting is implemented, but the live Sites
identity-header provenance and a denial from a genuinely separate signed-in
ChatGPT account are not proven by this code test. Do not treat this source
change as a completed owner-only production security acceptance.

## 2026-11-29 — A34: render MCP OAuth consent through the shared Site boundary

**Finding:** `mcp_oauth.js` owned both OAuth authorization state and a private
HTML renderer/escape helper, while `index.js` already provided the common Site
renderer with CSP, frame, cache and content-type headers. The second rendering
path could drift on security headers and duplicated presentation behavior in
the domain module.

**Change:** consent creation now returns a bounded view model (client name,
validated scopes, CSRF value and expiry). `mcp_oauth_routes.js` renders the
view through the common HTML renderer, escapes dynamic content, and attaches
the same short-lived HttpOnly/Secure/SameSite consent cookie. OAuth protocol,
scope, storage and authorization semantics are unchanged.

**Validation:** all 239 Sites Worker tests pass, including hostile client-name
escaping, CSP and X-Frame-Options assertions; the Worker dependency graph is
acyclic across 86 runtime modules; registry freshness, Worker build, artifact
validation and `git diff --check` pass. No credentials, providers, admission,
deployment, or live run state changed.

## 2026-11-29 — A35: align release and architecture snapshots with live evidence

**Finding:** `docs/STATUS.md` and the architecture map still named earlier
source heads, test counts and module measurements. The currently connected
ChatGPT MCP also exposes a stricter deployed input contract than the PR #70
source intends, and its latest capability response omits the owner-allowlist
projection. Without separating these observations, source readiness could be
mistaken for the usable production experience.

**Change:** refreshed the source checkpoint and structural measurements,
recorded current connected-tool inputs and paid Modal CPU admission as live
observations, and stated that they do not prove the candidate is deployed or
that the allowlist is configured. Recorded an anonymous production MCP request
returning HTTP 401, while leaving separate signed-in account denial and
revocation as unverified. The PR description now carries the same evidence.

**Validation:** the recorded 239/239 Worker tests, 86-module acyclic graph,
build, artifact check and seven exact-head CI passes are tied to source head
`742d1d9`. Documentation only; no production migration, deployment, provider
configuration, credential operation, health probe or experiment was performed.
The Codex Security diff-scan connector rejected the worktree before creating a
scan; an exact-head GitHub Security Review was requested and remains pending.

## 2026-11-29 — A36: show the unverified OAuth code destination

**Finding:** the external MCP OAuth consent page showed a client-provided name
and requested scopes but not the registered redirect origin. Since public
dynamic registration permits any client name and HTTPS redirect, a phishing
client could claim to be an official ChatGPT integration while receiving the
owner's authorization code and resulting scoped token.

**Change:** the consent view model now carries the exact validated redirect URI.
The route displays only its origin as an unverified registered destination,
states that client names/destinations are not endorsed by GPU Control, and
advises the owner to stop if they do not recognize it. The origin is escaped
plain text, not a clickable link. Existing CSRF, PKCE, scope, redirect matching,
rate limits, token ownership and revocation behavior are unchanged.

**Validation:** the OAuth HTTP test registers the misleading name
`Official ChatGPT MCP <img src=x>` with `https://attacker.example/…` and asserts
that the page shows the unverified origin, emits no attacker link, and escapes
the client name. Focused OAuth tests pass 9/9; the full Sites suite passes
239/239, the Worker graph is acyclic across 86 modules, and build plus artifact
validation pass. Independent Security Review identified this as P2 and a fresh
exact-head review is required after the fix. No production OAuth, credential,
provider or execution state changed.

## 2026-11-29 — A33: give OAuth flows one Base64URL codec

**Finding:** GitHub App OAuth, MCP OAuth and Google Colab connection each
implemented the same unpadded Base64URL byte encoder. GitHub and Colab also
duplicated strict alphabet decoding. A change to token, PKCE or encrypted-state
encoding could therefore drift across authentication protocols.

**Change:** `worker/base64url.js` is now the single encoder/decoder for unpadded
RFC 4648 Base64URL bytes. GitHub and Colab adapters map codec failures to their
existing domain errors; token format, owner binding, encryption AAD, OAuth
state transitions and persisted encodings remain in their original owners.
Added unit coverage for round trips, URL-safe alphabet, padding and malformed
input. The architecture guard rejects reintroduced inline Base64URL alphabet
conversion.

**Validation:** full Sites Worker suite passes (239); focused GitHub/MCP OAuth,
Colab and codec tests pass (31); Worker architecture guard passes with an
acyclic graph of 86 runtime modules; registry freshness, Worker build, Site
artifact validation and `git diff --check` pass. No schema, persisted format,
credential, provider, admission or deployment state changed.

## 2026-11-29 — A0/A1: record the live ChatGPT tool-schema drift

**Finding:** the authenticated ChatGPT plugin's current tool declarations still
require `commit` for `training_register`, and require `idempotency_key`,
`max_cost_microusd`, and `runtime_seconds` for `training_prepare`. The PR #70
source contract differs: registration requires only the repository, while
training prepare has no required inputs and the Worker generates a retry key
or resolves server-owned defaults for registered sources. Therefore source
tests and a green PR cannot by themselves give the connected ChatGPT agent the
low-friction input contract.

**Decision:** retain the source contract and its MCP schema tests as the target
API. Do not reintroduce user-supplied commits, retry IDs or policy defaults to
match stale published metadata. Update the Sites release artifact after the
protected source release, then inspect the actual connected ChatGPT tool list
and verify the required fields against this target. Treat this mismatch as a
deployment/client-schema gate, not as a second server implementation.

**Validation:** compared current connected tool declarations from the
authenticated `GPU Control — ChatGPT実験管理` MCP integration with
`worker/mcp_tool_contract.js`, `worker/training_input_contract.js`, and the
contract tests at PR head `59dcd51`. Those source tests assert repository-only
registration and optional training prepare inputs. No registration, plan,
provider operation, credential, deployment or production state was changed.

## 2026-11-29 — A0/A1: make the owner-only first run and release boundary explicit

**Finding:** the ChatGPT setup guide showed a discovery prompt and a path to
training, but did not place a live-capability gate next to the quick-start
instructions. An owner could read registration as proof that a source was
executable or infer that an open candidate was already released. The backlog's
active cleanup list also stopped at A28 even though the progress log had A29–A32;
it did not distinguish the superseded daily quota from the current outstanding
consent limit.

**Change:** `docs/CHATGPT_SETUP.md` now gives an ordinary-chat discovery prompt,
requires current enabled/unblocked capability and successful source preview or
prepare before execution, prohibits fallback to a demo/different provider when
the requested route is disabled, and states that public Site visibility does
not itself grant execution. The architecture backlog now tracks A29–A32,
marks A28's daily-counter version superseded, and orders owner-only release and
end-to-end acceptance ahead of generic cleanup.

**Validation:** reviewed current PR #70 tool contracts and owner-training
skill, called the authenticated `experiment_capabilities` and
`training_list` tools, and confirmed the live product response reports
owner-selected training disabled and existing MAP registration
`pending_review`/`executable=false`. `git diff --check` passes. No execution,
credential, provider configuration, deployment or production state was
changed. The change is documentation-only on a branch based on current PR #70
head; its CI and review state have not yet been evaluated.

## 2026-11-29 — A32: make public OAuth capacity recoverable

**Finding:** Security Review identified that the A28 daily authorization
allowance could be consumed by unauthenticated callers using many valid public
OAuth clients and edge IPs. Existing grants remained usable, but a new owner
connection could be denied until the next UTC day. Daily counters therefore
protected storage growth while creating an unnecessarily persistent
availability failure.

**Change:** the authoritative limit is now the number of outstanding consent
requests: 20 per hashed edge IP, 50 per client, and 200 globally. The D1 insert
trigger enforces all three limits against unconsumed, unexpired requests in the
same atomic insert. Requests expire after ten minutes and completed requests
release their slot immediately. The handler prunes completed and expired rows
before inserting; the raw IP is never stored. Migration 0045 removes the
superseded daily-counter/reservation tables after adding the hashed-IP field.

**Validation:** focused OAuth tests pass 9/9; all Sites Worker tests pass
236/236; the Worker graph is acyclic across 85 modules; build, artifact
validation, D1 forward replay, append-only migration check, and `git diff
--check` pass. This is local PR source only. Security re-review, exact-head CI,
merge, hosted D1 migration, and deployment remain unverified. No account,
provider credential, Site access policy, provider setting, or experiment was
changed.

## 2026-11-29 — A31: probe the public Site owner-identity boundary

**Question:** the owner wants a publicly viewable Site without exposing the
connected GitHub/provider authority or allowing visitors to spend on shared
GPU credentials. An anonymous or arbitrary non-owner request returning 401
would not prove that a caller cannot copy the owner ID into the identity header.

**Evidence:** the Sites connector reports the production Site as `public` with
one owner user, no groups, and no external visitors. A direct unauthenticated
POST to the published MCP endpoint carrying the exact Sites-policy owner
account ID in `oai-authenticated-user-id` returned HTTP 401 (12-byte response).
The request only asked for `tools/list`; no owner data or write tool result was
returned. A synthetic forged ID also returns 401. The authenticated owner MCP
connection still reads capabilities and training registrations. OpenAI's
[Sites sharing guide](https://help.openai.com/en/articles/20001339-creating-and-using-chatgpt-sites)
and [Sites plugin guide](https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites)
state that Site sharing and plugin/connected-app authorization are separate.

**Boundary:** this is direct evidence that a public request cannot gain access
by supplying the owner identity header. It does not replace an end-to-end
denial test from a genuinely separate signed-in ChatGPT account, nor prove
behavior after account revocation. No access settings, provider configuration,
credentials, admission, database, deployment or experiment were changed.

## 2026-11-29 — A28: bound public OAuth authorization storage

**Finding:** exact-head Codex Security Review found that unauthenticated callers
could repeatedly create ten-minute `/oauth/authorize` records. Registration
limits did not protect this separate route, so valid public-client requests
could grow the shared D1 table without a fixed ceiling.

**Change:** OAuth authorization creation now reserves atomic daily counters
for edge IP, client and global dimensions, capped at 20, 50 and 200 requests.
Rejected requests do not create consent rows; failed reservations roll back
their earlier counters. The first accepted request of a day prunes expired
consent rows and old limiter rows. D1 migration 0043 owns the limiter table and
period index. The endpoint returns 429 at the cap and 503 when the limiter
cannot safely read or update storage.

**Validation:** full Sites Worker suite passes 235/235; focused OAuth tests
pass 8/8, including HTTP 429 at the IP
limit, client limit, global 200-request ceiling, and proof that denied requests
do not add consent rows. D1 forward migration replay and `git diff --check`
pass; Worker build and artifact validation pass. The change is local and
exact-head CI/security re-review are pending. No production migration,
provider call, admission, credential, deployment or experiment was changed.

## 2026-11-29 — A29: make OAuth quota rollback exact and validate finite metrics

**Finding:** exact-head review reproduced a quota rollback that deleted a
previously accepted counter when its value returned to one. The same review
found Python's JSON parser accepts `NaN`, `Infinity`, and overflowing numbers,
which could produce a receipt that JavaScript cannot parse and prevent Colab
runtime cleanup.

**Change:** authorization usage is now stored as individually reversible
reservation rows. A single multi-row insert and a D1 trigger enforce the IP,
client and global limits atomically. A failed consent removes only its unique
reservation, while pre-migration counter values remain a quota baseline.
Migration 0044 adds the reservation ledger and daily cleanup marker. The
generated Colab runner recursively rejects non-finite floats and integers
outside JavaScript's safe range before emitting metrics.

**Validation:** focused OAuth and Colab tests pass 12/12, including legacy
quota preservation, atomic rejection without partial reservations, nested
`Infinity`, `NaN`, numeric overflow, oversized integers, and normal finite
metrics. D1 forward migration replay passes. Full Sites CI and exact-head
review are pending. No production migration, provider call, deployment,
credential, admission or experiment was changed.

## 2026-11-29 — A30: omit empty Colab artifacts from receipts

**Finding:** review showed that a zero-byte declared output was included in a
failed Colab receipt even though the receipt parser requires artifact size to
be positive. This could keep a failed run in `execution_pending` and prevent
runtime deletion.

**Change:** the generated runner omits zero-byte artifacts. Its regression
case passes the emitted receipt through the production parser, including an
empty `metrics.json` case.

**Validation:** full Sites Worker suite passes 236/236; focused generated-runner
cases pass 3/3; Worker build, artifact validation, D1 migration replay and diff
check pass. Exact-head CI and re-review are pending. No production migration,
provider call, deployment, credential, admission or experiment was changed.

## 2026-11-29 — A27: complete cancellation and Colab result recovery

**Finding:** two open review findings exposed terminal-state gaps. A cancelled
Modal staging run with no recoverable handle could return indefinitely without
reaching cleanup-only reconciliation. A Colab training process that exited
zero while omitting or corrupting `metrics.json` emitted a nominal success
receipt; the control plane rejected it before runtime cleanup.

**Change:** Modal lifecycle recovery now retries cleanup reconciliation when a
durably cancelled record has no recoverable handle. The provider backend checks
that both the GPU Sandbox and staging Sandbox names are absent before deleting
per-run volumes and confirming cancellation. Colab execution emits a failed
receipt with `METRICS_INVALID` when an otherwise successful process lacks valid
metrics, allowing normal terminal cleanup to run.

**Validation:** full Sites Worker suite 234/234; full Python suite passed with
one skip; focused Modal lifecycle/backend suites 22/22; generated Colab code
was executed with mocked provider commands for both missing and malformed
metrics; Worker build, artifact validation, D1 migration replay and
`git diff --check` pass. The code is pushed at `487ad1b`; exact-head CI and
review remain pending. No provider call, credential, admission, deployment or
experiment was changed.

## 2026-11-29 — A26: fail closed on multiple provider-spending owners

**Finding:** production uses shared provider credentials and budgets, while
`GPU_CONTROL_ALLOWED_USER_IDS` accepted multiple distinct Sites/OAuth users.
Per-owner run rows did not isolate who could consume those shared accounts.

**Change:** `mcp_request_auth.js` now admits exactly one distinct configured
identity. Empty or multi-identity configuration denies both platform-header
and OAuth bearer principals before tool dispatch. Multiple clients linked to
the same identity continue to share the existing owner ledger. ADR 0015 records
why a future second operator requires per-owner provider credentials and
budgets. The legacy plural binding remains to avoid an unnecessary deployment
secret rename.

**Validation:** focused MCP authentication, run ownership, artifact, training,
authorization and provider-health suites passed 74/74, then the full Sites
suite passed 233/233; the Worker graph is acyclic across 85 runtime modules.
The D1 forward-migration replay, Worker build, artifact validation and
`git diff --check` also pass. This is source/test evidence only; PR #70 remains
unmerged and undeployed. The exact-head security review must also cover this
change. The live Sites edge's authenticated-header provenance remains an
independent open check: an anonymous request and an arbitrary unlisted forged
identity each received HTTP 401, but the actual owner identity was not used in
a forged request. No provider call, credential, admission, deployment, or
experiment was changed.

## 2026-11-29 — A23/A24/A25: close authorization and recovery gaps

**Finding:** exact-head review found three behavioral defects in the
owner-selected experiment candidate: an App installation's repository list
could exceed the connected GitHub user's permissions; a failed Colab delete
could allow status recovery to resume execution; and a journal-less Modal
owner-selected status request could fall through to the fixed MAP handler.

**Change:** GitHub OAuth now records the authenticated user's bounded
installation repository set and gates repository discovery and one-repository
token minting against it. Pages are limited to 25 repositories to respect the
shared 32 KiB response bound. Migration 0041 clears older unscoped connections.
Colab persists cancellation before cleanup, retains a tombstone if the
operation journal is missing, and routes status or repeated submit to cleanup
recovery. Modal dispatch selects the custom lifecycle from its signed approved
plan when the local submission journal is absent. The changes are isolated in
separate commits; ADR 0014 documents the repository-scope behavior and its
revocation limits.

**Validation:** Sites suite 224/224, D1 migration replay, the full Python
suite, focused Modal routing/package/lifecycle tests (24), and `git diff
--check` pass. Exact-head GitHub checks passed for PR head `0d727e5`; the
follow-up OAuth pagination change at `d67cec5` has the same focused tests and
is awaiting its exact-head checks. No
provider call, credential, admission, production migration, or deployment
occurred. The connected ChatGPT MCP still exposes registered workloads; it is
not yet the live owner-selected execution route. PR source and green CI do not
complete that product acceptance.

## 2026-11-29 — A19: move Modal GPU account policy behind its provider boundary

**Finding:** `mcp_tool_dispatch.js` owned the Modal GPU's fixed T4 identity and
$30.00 Workspace usage cap while the evidence validator lived in
`modal_account_evidence.js`. The composition layer therefore carried provider
policy in addition to routing tools.

**Change:** `modal_gpu_policy.js` now owns the exact account-evidence
requirements together with the admission predicate. The dispatcher delegates
to that provider operation; the existing `modalGpuProviderEvidence` export
remains as a compatibility alias. Policy tests bind valid evidence to T4 and
the configured cap and reject alternate values.

**Validation:** the compatibility export tests and focused Modal GPU policy
tests pass; the full Sites suite passes (220), the Worker graph is acyclic
across 82 runtime modules, registry freshness and architecture checks pass.
Worker build, artifact validation, D1 forward-migration replay, and
`git diff --check` pass. No provider, credential, admission, deployment, or
experiment state was changed.

## 2026-11-29 — A16: centralize Colab execution and artifact bounds

**Finding:** the Colab plan and generated runtime each capped runtime at 360
seconds. The generated Python runner, artifact downloader, and receipt parser
also carried separate literals for per-file and total output sizes; the receipt
parser independently repeated the output count and receipt-size ceilings.
Changes could therefore make the runner, persisted receipt, and control-plane
validator disagree.

**Change:** added `worker/google_colab_execution_limits.js` as the authority for
the owner-selected execution's runtime, artifact, and receipt ceilings. Plan
validation, generated Python, file retrieval, and receipt parsing consume those
exports. The existing `GOOGLE_COLAB_MAX_FILE_BYTES` export remains as a
compatibility alias. HTTP payload limits stay in their respective transport
modules because they protect different boundaries. The static Worker
architecture check now rejects reintroduced execution/artifact limit literals
in their consumer modules.

**Validation:** focused Colab plan/runner/artifact tests pass (11/11), the full
Sites suite passes (217), the Worker dependency graph is acyclic across 81
runtime modules, registry freshness and architecture checks pass, Worker build
and artifact validation pass, the D1 forward-migration replay passes, and
`git diff --check` passes. No provider, credential, admission, deployment, or
experiment was accessed or changed.

## 2026-11-29 — A17: centralize Modal GPU admission interpretation

**Finding:** capability projection and delegated submit independently
interpreted `MODAL_GPU_WORKLOAD_ADMISSION_ENABLED === "true"`. Although the
literal matched, the two paths could drift and capability discovery might
report a different gate from the one submit enforces.

**Change:** added `worker/modal_gpu_policy.js` as the single fail-closed
interpreter. Both capability projection and submit now use it. The Worker
architecture check prevents other runtime modules from reading this binding
directly; a unit test pins the literal-true behavior.

**Validation:** focused policy/budget tests pass, the full Sites suite passes
(218), the Worker dependency graph is acyclic across 82 runtime modules, and
registry freshness and architecture checks pass. Worker build and artifact
validation, D1 forward-migration replay, and `git diff --check` pass. No
provider, credential, admission, deployment, or experiment state was changed.

## 2026-11-29 — A18: project delegated run state once for list and filters

**Finding:** the delegated run-list query computed the same state CASE once in
its state filter and again in JavaScript for the returned row. Expiry time was
also read separately for those interpretations. This duplication could make
an item match a state filter but be returned with another state.

**Change:** the delegated list query now projects `projected_state` once in a
subquery. The outer query uses that field for state filtering before ordering
and limit; the response mapper reads the same projected field. Local run state
remains sourced from its authoritative `runs.state` column.

**Validation:** the experiment read-model suite passes, including a real
SQLite projection and filter-before-pagination case. The full Sites suite
passes (219), the Worker dependency graph is acyclic across 82 runtime modules,
registry and architecture checks pass, Worker build/artifact validation and
D1 forward-migration replay pass, and `git diff --check` passes. No provider,
credential, admission, deployment, or experiment was accessed or changed.

## 2026-11-29 — A11: share RunPod relay readiness validation

**Finding:** `runpodConfigured` treated a relay URL and two proxy-token strings
as sufficient configuration, while `jobTransport` used the provider adapter's
full validator for the pinned host, HMAC key, key ID, and token formats. This
could report a ready RunPod route that failed as soon as dispatch constructed
the transport.

**Change:** RunPod readiness now calls `providerAdapterConfigured`, the same
authority used by dispatch. Regression assertions cover malformed HMAC,
malformed proxy secret, and untrusted adapter host; valid relay and direct
RunPod-key configurations remain accepted.

**Validation:** the focused RunPod tests pass (11), the full Sites suite
passes (214), the Worker graph remains acyclic across 78 modules, and
`git diff --check` passes. No provider, credential, admission, deployment, or
billing state was touched.

## 2026-11-29 — A11: centralize Modal CPU admission parsing

**Finding:** capability projection, provider-health diagnostics, and Modal CPU
submission each interpreted `CPU_WORKLOAD_ADMISSION_ENABLED === "true"` on
their own. The behavior matched but had no setting owner and could drift.

**Change:** `modal_cpu_policy.js` now owns the literal-true predicate. All three
callers use it, and `check-worker-architecture.mjs` fails if another Worker
module reads the raw binding. A unit test covers missing and malformed values.

**Validation:** 47 focused Worker tests pass; the complete Sites suite passes
(215); the Worker graph remains acyclic across 78 modules; and `git diff
--check` passes. No provider, credential, admission, deployment, or billing
state was changed.

## 2026-11-29 — A11: centralize Google Colab OAuth callback matching

**Finding:** the OAuth configuration boundary validated the callback's HTTPS
origin and exact path, but the HTTP route separately parsed and matched that
same binding. This created a second place to interpret the redirect target.

**Change:** `google_colab_connection.js` now owns callback matching against a
request URL. The route calls that function and no longer reads the callback
binding. The Worker architecture guard enforces that ownership. Tests cover a
valid callback with query values, wrong path/host, and malformed configuration.

**Validation:** 43 focused Colab/Worker tests pass; the full Sites suite passes
(215); the Worker graph remains acyclic across 78 modules; and
`git diff --check` passes. No OAuth credentials or external accounts were
accessed or changed.

## 2026-11-29 — A15: isolate training MCP argument policy

**Finding:** `experiment_input_contract.js` mixed provider/workload argument
routing with MAP defaults, owner-training limits, GitHub source registration,
and checkpoint/artifact request validation. This pulled training policy and
configuration into the shared input router and made unrelated tool changes
coupled to the training contract.

**Change:** moved normalization and all `training_*` input validation into
`worker/training_input_contract.js`. The common validator now delegates the
training tool namespace to that module and continues to own provider/workload
tool dispatch. The established `normalizeTrainingArguments` export remains
available through its old module path. A static architecture check prevents
training policy/configuration from returning to the common router.

**Validation:** focused architecture, MCP, entrypoint, and training tests pass
(61/61); the full Sites suite passes 217 tests. The runtime graph remains
acyclic across 80 modules. Worker build, artifact validation, D1 forward
migration replay, and `git diff --check` pass. No provider API, credential,
admission, deployment, or experiment was accessed or changed.

## 2026-11-29 — A11: share MAP Modal profile parsing

**Finding:** the MAP function entrypoint validated source, image, and runtime
configuration at module load, while the submit backend independently read the
same source, image, price, quote expiry, and runtime values before spawn. These
two interpretations could drift and capability/dispatch validation did not
have one Modal-side configuration authority.

**Change:** added `map_training_configuration.py` as the Modal-side profile
reader. The entrypoint uses its validated values and explicit runtime
environment projection; the backend validates plans against the same parsed
profile. Tests cover fixed image/source/runtime and missing or mutable values.

**Validation:** focused MAP/packaging tests pass (18), the full Modal Python
suite passes (105), the full Sites suite passes (214), the Worker graph
remains acyclic across 78 modules, and `git diff --check` passes. No provider,
credential, admission, deployment, or billing state was touched.

## 2026-11-29 — A11: normalize owner-training admission in Modal

**Finding:** the Modal adapter independently read and interpreted
`OWNER_TRAINING_ADMISSION_ENABLED` when projecting capability status and again
when dispatching each training lifecycle call. The interpretations matched,
but the duplicated gate could drift.

**Change:** added `owner_training_admission_enabled` to the training profile
configuration owner and used it in both paths. Tests pin fail-closed behavior:
only the literal string `true` enables the lane.

**Validation:** the Modal Python suite passes (104), the complete Sites suite
passes (214), the Worker dependency graph remains acyclic across 78 modules,
and `git diff --check` passes. No provider, credential, admission,
deployment, or billing state was touched.

## 2026-11-29 — A11: give Modal health cooldown one policy owner

**Finding:** the workspace health-check cooldown was an inline constant in the
diagnostic implementation, while the integration test repeated the 61-second
assumption. A policy change could leave either runtime behavior or its test out
of sync.

**Change:** moved the 60-second cooldown to `provider_health_policy.js`; both
the diagnostic and its integration test consume the same named policy value.
No cooldown duration or database behavior changed.

**Validation:** focused health/RunPod tests pass (20) and the full Sites suite
passes (214). The Worker graph is acyclic across 78 modules. No provider,
credential, admission, deployment, or billing state was touched.

## 2026-11-29 — A12: guard Modal configuration ownership

**Change:** Modal packaging tests now inspect runtime Python ASTs and fail if
owner-training admission or MAP runtime-profile environment settings are read
outside their designated configuration modules. The check ignores test files
and string-only forwarding of bindings; it guards only actual `os.environ`
reads.

**Validation:** packaging guard suite passes (12), full Modal Python suite
passes (110), full Sites suite passes (214), Worker graph is acyclic across
78 modules, and Modal's runtime import graph is acyclic. Literal local dynamic
imports are included and a test confirms external imports stay out of the
graph; synthetic duplicate-read and two-module-cycle fixtures are rejected.
`git diff --check` passes. No provider, credential, admission, deployment, or
billing state was touched.

## 2026-11-29 — A10: make signing fixtures share the canonical JSON authority

**Finding:** four Worker test files carried local recursive key-sorting
serializers for evidence IDs, fingerprints, or HMAC fixtures. Although they
currently emitted the same bytes for these JSON-shaped values, a serializer
change could update production without updating the security-sensitive test
fixtures, weakening what those tests prove.

**Change:** all four fixtures now import `worker/canonical_json.js`; the
architecture check rejects local `canonical`/`canonicalJson` function copies
in Worker tests. This leaves one serializer implementation for production
and test evidence without changing a provider or external contract.

**Validation:** 44 directly affected Worker tests passed; the full Sites
suite passed (213), the Worker graph remained acyclic across 77 modules, the
registry/build/artifact checks passed, the D1 forward migration replay passed,
and `git diff --check` passed. No provider, credential, admission, deployment
or billing state was touched.

**Review:** the change is test-fixture and static-architecture-check only.
The Codex Security diff scanner has previously failed to initialize in both a
linked worktree and a regular clone (`Review changes requires a non-bare Git
worktree with a resolvable HEAD`). That tool result is not independent review
evidence; this batch received direct source/diff review only.

## 2026-11-29 — A10: pin shared Worker/Modal canonical bytes

**Finding:** Worker delegated requests and the Modal verifier both use sorted,
compact UTF-8 JSON for HMAC authentication, but Python duplicated its encoder
in `provider_adapter.py`, `provider_adapter_core.py`, and the fixed Modal CPU
`app.py`. A key-order, Unicode, or escaping change could silently split the
wire contract.

**Change:** introduced one Modal `canonical_json_bytes` implementation and
reused it in those three runtime modules. Added one shared JSON vector corpus
consumed by the Worker and Modal adapter tests; it covers recursive key order,
array order, BMP/supplementary Unicode, and JSON string escaping. Packaging
tests ensure the Modal modules do not reintroduce the byte policy locally.
Request authentication and serialized bytes remain unchanged for the vectors.

**Validation:** the full Sites suite passes (214), the Worker graph remains
acyclic across 77 runtime modules, registry freshness, Worker build/artifact
validation, D1 migration replay, and `git diff --check` pass. The complete Modal
directory pytest suite passes, including the shared byte-vector and packaging
checks. No provider, credential, admission, deployment, or billing state was
touched.

## 2026-11-29 — A8: keep owner-auth rejection in the auth integration suite

**Change:** moved the HTTP-level regression proving that a ChatGPT identity
outside `GPU_CONTROL_ALLOWED_USER_IDS` is rejected before D1 access from the
general `index.test.js` into `mcp_request_auth.integration.test.js`. It now
lives beside anonymous-challenge, OAuth bearer scope/audience, and cross-client
owner-ledger tests; its assertions and request contract are unchanged.

**Validation:** the focused `mcp_request_auth.integration.test.js` and
`index.test.js` suites pass, followed by the complete Sites suite (214 passed).
`git diff --check` passes. No runtime code or external contract changed.

## 2026-11-28 — A3: recover owner-training results after Modal Dict expiry

**Finding:** Modal Dict entries can expire after seven days without access. The
Sites D1 row retained the immutable plan and dispatch claim but no terminal
result; the run-scoped Volume retained the fixed runner's `result.json`, yet a
status call could not reconstruct the adapter record or inspect that receipt.
This made the common owner/run ledger dependent on an adapter cache for longer-
term status and artifact access.

**Change:** added migration `0040_training_terminal_result.sql` for a bounded,
write-once terminal result projection in D1. Status/cancel/checkpoint/artifact
calls now pass the exact plan read from the authenticated owner's D1 row over
the signed adapter channel. With no Modal Dict record, the adapter recovers
only the deterministic Sandbox or a run-bound Volume receipt; it never calls
`start()`. The backend reloads the Volume, rejects symlinks, non-regular or
oversized files, binds the receipt to the run/source, then applies existing
GPU, manifest, lock, checkpoint and artifact validation. If the provider
resource and receipt cannot be proven, status remains uncertain. Confirmed
terminal state is returned from D1 to all MCP clients, and `training_list`
projects the same terminal state. Large checkpoint/artifact bytes remain in
Modal Volume and are fetched through the owner/run-bound adapter.

**Validation:** focused Modal lifecycle/backend/adapter packaging tests pass
(20); focused Sites state and registration tests pass (4); full Sites suite
passes (213), Worker import graph is acyclic across 77 runtime modules, D1
forward migration replay passes, Worker build and artifact validation pass,
and the Python suite passes (626 passed, 1 skipped, 5 subtests). No provider,
GPU, credential, admission, deployment, or billing state was touched.

**Limit:** Modal Volumes persist until deleted and may incur storage charges;
an explicit artifact retention/deletion policy and background reconciliation
host remain open. This is source/test evidence only; exact-head CI, independent
security review, migration deployment and live provider recovery are not yet
verified. The Codex Security diff-scan entrypoint rejected both this linked
worktree and a normal clone with `Review changes requires a non-bare Git
worktree with a resolvable HEAD`; `git rev-parse --verify HEAD` succeeded for
both. A local source review was performed, but it is not independent review
evidence and must not be reported as such.

**Follow-up evidence (2026-11-29):** the batch was cherry-picked to PR #70 as
`2ce8c4f843df72eba3080e204a0d96275df5f063`; all seven exact-head GitHub checks
passed. The PR remains open, review-required and blocked. The failed independent
diff scan, deployed D1 migration, and live Modal recovery acceptance remain
open; this follow-up does not change those release boundaries.

## 2026-11-28 — A13: make cross-client onboarding actionable

**Finding:** the shared OAuth and run-ledger contract existed in source, but
the client guide described compatibility and release gates without a short
no-compute verification path. It also left the ChatGPT Sites identity and
external-client OAuth flows easy to conflate, and did not call out that a
client/workspace may allow MCP reads while blocking writes.

**Change:** `MCP_CLIENTS.md` now gives a four-step connect, authorize, verify,
and request workflow; distinguishes ChatGPT Sites identity from external MCP
OAuth; explains read/execute scopes and shared run history; and states the
current ChatGPT custom-MCP account-tier write limitation. The Colab CLI stays
documented as an independent executor unless it is routed through the shared
owner-bound lifecycle. Source commit: `1de3aa1`.

**Validation:** `git diff --check` passed. Exact-head PR #70 CI passed all
seven checks at `1de3aa10c1d47bdededeaf9fa106b6dc1cc87a78`. The PR remains open
with review required; this is source and CI evidence only, not a deployed
OAuth handshake or live run.

## 2026-11-28 — A3: correct the reconciliation execution contract

**Finding:** `experiment_reconcile` was described by the public MCP schema,
operator Skill and Colab ADR as an automatic Site cloud schedule. No scheduled
handler or schedule binding exists in the current repository. The tool is an
explicit owner-authenticated MCP operation. It advances at most one eligible
Colab, delegated-provider and RunPod run; it does not reconcile owner-selected
`training_*` jobs.

**Change:** corrected the MCP description and response summary to identify an
explicit call, aligned the Skill and Colab architecture records, and recorded
the missing background runner as an open architecture decision. Added a
contract assertion so the public tool text cannot again promise an automatic
schedule.

**Validation:** all 211 Sites tests pass; the Worker dependency graph is
acyclic across 77 runtime modules; Worker build and artifact validation pass;
D1 forward-migration replay and `git diff --check` pass. This is local source
evidence only. No background recovery, provider action, admission change,
deployment, or live run was performed.

**Follow-up evidence:** Modal's current security guide sets seven days of
inactivity retention for Dict entries. The custom-training adapter uses a Dict
as its dispatch/result journal, while no scheduled refresher is configured in
this repository. D1 remains `dispatching` until an adapter terminal result is
observed. Indefinite recovery after an interrupted chat is therefore not
established; durable journal retention is now an explicit A3 open item.

## 2026-11-28 — A1: synchronize operator guidance with current provider routes

**Follow-up finding:** the Sites README, ChatGPT setup guide and public
`training_submit` description still told MAP-44M users to open the legacy
ChatGPT-only authorization URL. The submit failure response also used the
owner-selected boolean instead of the shared MCP-confirmable plan allowlist,
so an authorization write failure could leak that URL for MAP plans.

**Change:** aligned these guides and MCP tool text with the exact-plan
client-neutral submit authorization. The failure response now uses the same
`supportsMcpTrainingSubmit` policy as prepare and status. Added contract checks
that reject a return of MAP's obsolete browser-confirmation instruction.

**Validation:** the Sites suite passes all 208 tests, root Skill/client checks
pass all five cases, the Worker graph is acyclic across 76 modules, Worker
build/artifact validation and D1 forward-migration replay pass, and
`git diff --check` passes.

**Finding:** the operator Skill still said Colab had no execution lifecycle and
that owner-selected Modal was categorically unavailable. The current source has
a Colab owner-selected plan/run lifecycle and a dynamic Modal readiness
contract; those statements would make agents refuse usable routes or report
stale blockers without reading capabilities.

**Change:** the Skill now checks current release state and provider
capabilities, treats Colab admission separately from account/GPU eligibility,
and describes its exact-plan CU attestation and recovery lifecycle. Owner-
selected Modal follows `ready_to_prepare` and `training_prepare` rather than a
static availability claim. The first verification prompt covers all five
provider families and owner-selected readiness without initiating compute.
Regression assertions reject the stale text.

**Validation:** `uv run pytest tests/test_gpu_control_operator_skill.py` passes
all five cases. The 208-test Sites suite, 76-module acyclic graph, Worker
build/artifact validation, D1 forward migration replay, and `git diff --check`
pass. This is source validation, not proof of a deployed release or enabled
provider admission.

## 2026-11-28 — A1: make MAP training authorization client-neutral

**Finding:** MAP-44M `training_prepare` still required an authorization page
that accepted only ChatGPT Sites identity headers. A different authenticated
OAuth MCP client could inspect the same owner ledger but could not submit its
prepared MAP plan, contradicting the shared-client contract.

**Change:** MAP plans now carry the control-plane SHA and use the existing
exact-plan, one-use MCP submit authorization already used for owner-selected
training. Browser authorization remains available for execution kinds outside
the explicit MCP-confirmable allowlist. Skill guidance no longer asks agents
to open a ChatGPT-only page or repeat the user's run instruction. Updated the
client guide to distinguish the official Colab CLI's standalone `colab run`
and CI use from the hosted Colab provider that records in the shared ledger.

**Validation:** the focused MAP authorization/registration tests pass, as does
the complete 208-test Sites suite and the 76-module acyclic graph. No
GPU/provider operation was called. Exact-head CI remains to be recorded before
this batch is committed.

**Colab CLI follow-up:** Google's official CLI supports ephemeral CI jobs, but
direct CLI calls have independent Google identity and no GPU Control owner,
budget, or cleanup record. Do not create a second product route. Any future
CLI-backed executor must claim the same exact owner-bound plan and report into
the same run journal; ordinary CI stays offline and no Colab runtime is
allocated by this repository's CI.

## 2026-11-28 — A13: exercise a real OAuth token through the shared MCP route

**Problem:** external OAuth issuance and ChatGPT/external tool parity were
covered separately. A token minted by the owner-binding flow had not been
shown entering the actual Worker MCP route and reading the same current-schema
run ledger as the Sites identity path.

**Change:** added an integration case using the complete forward-migration
schema. It registers two public clients, completes PKCE and linked GitHub
owner proof for each, exchanges authorization codes, then calls `tools/list`
and `experiment_list` through both independent access tokens and the ChatGPT
Sites identity for the same owner. All three responses match, neither external
client can read a second owner's run, and revoking one OAuth grant leaves the
other client's grant usable.

**Validation:** `node --test worker/mcp_oauth.test.js` passes all six cases.
This proves local OAuth-to-MCP HTTP integration and D1 owner filtering. It does
not prove a deployed OAuth handshake or any provider execution; repository
release policy remains parked.

## 2026-11-28 — A13: lock ChatGPT/external MCP contract parity

**Problem:** Sites-header authentication and external OAuth both entered the
same Worker, but the cross-client test only verified OAuth scope behavior. A
future client-specific dispatcher could have diverged without a test showing
that both authenticated transports expose the same MCP tool contract.

**Change:** added an integration case that sends `tools/list` and
`experiment_list` through the ChatGPT Sites identity header and an owner-bound
OAuth bearer for the same owner. It compares the complete tool/schema/
annotation response and verifies that both paths read the same owner-filtered
run ledger row. The contract remains shared; the two identity transports
remain separate.

**Validation:** the focused MCP request-auth integration suite passes all three
cases. The full Sites suite passes all 187 tests; the architecture checker
reports an acyclic graph across 67 runtime modules. This exercises mocked
D1/OAuth state and the local Sites Worker only; it does not verify a deployed
external-client handshake or execute a provider.

## 2026-11-28 — A13: make MCP write guidance client-neutral

**Finding:** the shared OAuth and run ledger support multiple authenticated
MCP clients, but several tool descriptions and owner-training response messages
still framed exact-plan execution authorization as a ChatGPT-only action. This
made a shared capability appear unavailable from other clients.

**Change:** public tool descriptions, plan authorization surfaces, runtime
summaries, and architecture docs now describe a destructive MCP write action
and leave any native confirmation UI to the connected client. The server still
binds the request to the authenticated owner, exact plan, one-use authorization,
and budget reservation. The historical `chatgpt_mcp_write_confirmation`
database value remains unchanged because it is part of the append-only
migration contract; comments identify it as shared by authenticated MCP
clients. OAuth deployment and account linking remain separate release/setup
requirements.

**Validation:** `npm test` passes all 187 Sites Worker tests; the import graph
is acyclic across 67 runtime modules and the workload registry is current.
`git diff --check` also passes. This validates the local source contract only;
it does not establish an external OAuth release or live client handshake. No
provider execution, credential, admission, budget, OAuth deployment, or live
Site configuration was changed.

## 2026-11-28 — Refresh the architecture map against the current implementation

**Finding:** the map's implementation snapshot referred to `527a711` and a
separate large-file inventory referred to `158ff2c`, while the active PR head
was `129f002`. The `index.test.js`, Colab client/capability, authorization, and
dispatch-claim line counts also differed from the checked-out files.

**Change:** refreshed the map to the verified implementation baseline
`129f002`, its current test and module counts, and measured file sizes. The map
continues to state that Colab has no plan or run-lifecycle caller and that PR
source is not a deployed release.

**Validation:** re-counted each named file from the checkout and ran
`git diff --check`. This documentation-only correction does not change source
behavior, provider policy, or release state.

## 2026-11-28 — A12: include static re-exports in the Worker dependency graph

**Finding:** the shared Worker graph parsed static `import` declarations but
not `export … from` declarations. A module could therefore depend on another
runtime module without that edge participating in cycle checks or the
architecture guard's dependency rules.

**Change:** the graph builder now records named and wildcard re-exports as
dependencies and rejects malformed re-export syntax. Added script-level graph
fixtures and included them in `npm test`, so future graph-parser changes are
checked in CI. The package build still uses the same graph builder and retains
its unreachable-module check.

**Validation:** `npm test` passes both new graph tests, all 187 Worker tests,
the architecture guard, and generated registry validation. The Worker graph
remains acyclic across 67 runtime modules. No product runtime behavior changed.

## 2026-11-28 — A13: synchronize client-neutral operations and source map

**Finding:** the operational guide and architecture map still described the
owner-selected write confirmation as ChatGPT-native and the repository map
pointed to an older source revision and test count. This contradicted the
shared MCP contract and made the architecture snapshot stale immediately after
the prior batch.

**Change:** the setup and lifecycle guides now name the connected MCP client's
native write confirmation, while retaining ChatGPT-specific sign-in guidance
where the current GitHub owner-link setup actually depends on Sites identity.
The repository map records the current commit and verified test/CI snapshot.

**Validation:** current head `527a711` has all seven exact-head CI checks green;
Sites tests pass 187/187, root `uv run pytest` passes 619 with one skipped and
five subtests, the architecture graph is acyclic across 67 runtime modules,
and `git diff --check` passes. This documentation/comment batch does not change
runtime behavior or prove OAuth deployment, external client handshake, or
Colab execution readiness.

## 2026-11-28 — A13: remove remaining client-specific architecture language

**Finding:** ADR 0006 and selected-repository/README descriptions still
treated ChatGPT write confirmation as a product requirement. The repository
map also assigned owner-selected MCP authorization to a browser route that
handles the legacy MAP/fixed-CPU flow.

**Change:** the ADR now defines conversation-first use across authenticated
compatible clients and leaves native confirmation to each client. README and
selected-source docs use client-neutral confirmation language. The module map
assigns browser confirmation only to the legacy MAP/fixed-CPU path and MCP
submit authorization to owner-selected plans.

**Validation:** source semantics were checked against `training_plan.js`,
`training_authorization_routes.js`, and the owner-bound OAuth dispatcher. This
batch does not change runtime behavior or prove OAuth deployment, external
client handshake, or Colab execution readiness.

## 2026-11-28 — A13: make the operator Skill client-neutral

**Finding:** the repository's primary agent Skill told operators to use only
the ChatGPT-named MCP tools and called owner-selected submission a destructive
ChatGPT write. That wording could make a compatible OAuth client appear to
need a separate workflow, even though the tool schemas and owner ledger are
shared.

**Change:** the Skill now names the shared authenticated MCP interface and
connected-client confirmation boundary, while stating that external OAuth is
not usable until deployed. It continues to distinguish the MAP legacy Sites
login and direct Colab CLI jobs from the shared agent lifecycle.

**Validation:** checked the Skill's claims against `MCP_CLIENTS.md`, PR #70's
OAuth source status, `training_prepare`/`training_submit` descriptions, and the
Colab capability blocker. No credentials, provider settings, admission, or
execution were changed.

**CI correction:** the first exact-head CI run found that the Skill contract
test also requires the ChatGPT app's discoverable product name and the retired
Keychain Runner warning to remain explicit. Both statements are preserved
without restoring a ChatGPT-only control flow. The focused Skill suite now
passes all three tests; a new exact-head CI run is required for the correction.

**Single-source correction:** the Skill now points to `MCP_CLIENTS.md` for the
current external OAuth release state instead of hard-coding a PR-specific
status that would go stale after deployment. The existing Skill contract test
now protects the shared owner boundary, release-status source, and connected-
client confirmation wording.

## 2026-11-28 — Normalize the client-neutral MCP product boundary

**Finding:** the owner-bound OAuth design, MCP client guide, and provider
specification already use one shared plan/run ledger for authenticated MCP
clients. Several current architecture summaries still described ChatGPT as the
primary client, which could imply that other clients were secondary product
paths even though the intended contract is shared.

**Change:** aligned the MCP client guide, Colab/provider architecture, ADR 0012,
repository map, and A0/A1 backlog wording around one client-neutral MCP
contract. ChatGPT's trusted Sites identity is documented as one transport
adapter. Authentication remains required; this does not make the API anonymous
or imply that an undeployed OAuth route is already available. Standalone
`google-colab-cli` jobs remain outside the GPU Control ledger; an automation
client can share that ledger only by calling the same authenticated MCP
lifecycle.

**Validation:** checked current MCP client setup and Colab integration docs
against ADRs 0010–0012 and the A0/A1 release gates. `git diff --check` passes.
No runtime code, OAuth configuration, provider, admission, deployment, or
experiment was changed. The client-neutral documentation batch is commit
`3ff08412c235bd2baa17e22bb863d95476ededf2`, pushed to PR #70. All seven
exact-head hosted checks passed on that commit. The Sites Worker and root
Python test counts remain the code-validation baseline recorded above.

## 2026-11-28 — A0: refresh the exact source and verification snapshot

**Source:** PR #70, branch `codex/owner-training-workloads`, head
`dce3f00ff676ef38d1115c53a7edb604b3ddb92e`. GitHub reports the PR open and
mergeable, review required, and all seven exact-head CI jobs queued. No merge,
deployment, D1 migration, admission change, or provider run is established by
this snapshot.

**Local verification:** root `uv run pytest` passes 616 tests and five
subtests, with one skipped; Sites `npm test` passes 166 tests and reports an
acyclic graph across 54 Worker runtime modules. Current structural counts are
recorded in [`repository-map.md`](repository-map.md). These checks do not
replace the queued GitHub checks or prove a live MCP/provider lifecycle.

## 2026-11-28 — A6: isolate Modal owner-training plan construction

**Problem:** `training_plan.js` combined shared training orchestration and
Modal-specific owner-selected plan construction. Adding Colab there would have
made provider policy and Google runtime semantics part of the same growing
module.

**Change:** moved Modal's owner-selected source/manifest/runtime/budget plan
construction into `worker/modal_owner_training_plan.js`. The existing public
`previewTrainingPlan` entrypoint, MAP path, D1 records, and downstream
authorization/submission contracts remain unchanged. This is an internal
boundary only; it does not add Colab planning or execution.

**Validation:** `npm test` in `sites/gpu-control-sites` passes (163 tests),
the worker import graph remains acyclic across 53 modules, and the generated
workload registry is current.

**Next:** keep provider-specific plan resolution behind named modules and the
existing shared lifecycle. Before Colab can execute, specify its `cost_unknown`
and quota contract, exact-plan binding, asynchronous operation recovery,
run-owned session/runtime cleanup, and output/artifact bounds. Colab remains
unavailable until those paths are integrated and accepted end to end.

## 2026-11-28 — A6: define the narrow Colab runtime operation contract

**Finding:** Google requires stable UUID request IDs for runtime-create retry,
stable session IDs for session recovery, and a new UUID execution ID per
execution. A timed-out execution must be reattached with the identical session
and execution ID. Session deletion aborts its running code; deleting a runtime
also destroys all user data and is documented only when the user requests it.
The existing Sites client had a generic 30-second request deadline and only a
read-only tool allowlist, so neither runtime allocation nor long-running
training could safely be routed through it as-is.

**Change:** added one Colab MCP contract module for exact tool arguments and
owner-run-bound runtime/session/execution response validation. The hosted MCP
client accepts only that narrow lifecycle allowlist and rejects runtime-wide
deletion. The public Sites tool surface remains read-only for Colab; no
runtime, session, or experiment was started.

**Validation:** the full Sites Worker suite passes (165 tests), the import
graph is acyclic across 54 runtime modules, and the workload registry check
passes.

**Remaining:** persist Google request/runtime/session/execution IDs in the
existing training run before each call. A later `training_status` must replay
only the same Google idempotency key after an ambiguous timeout, then resume
through the same owner-scoped run. Do not add a second queue or run ledger when
the provider's idempotency contract and the agent's status calls can recover
the operation. The current client is only the transport layer, not that
state machine. Admission remains closed until bounded quota semantics,
artifacts, cancellation, and session cleanup are wired and verified.

## 2026-11-28 — A6: separate immutable source verification from provider readiness

**Problem:** `training_contract.js` bundled pinned GitHub manifest/lock
validation with a Modal image and price profile. That made a valid repository
appear non-executable before a different provider such as Colab could evaluate
its own runtime and quota terms.

**Change:** extracted `readTrainingSourceContract` as the canonical
provider-neutral read of the immutable manifest, hash-locked dependency file,
and source-readiness checks. Existing `readPublicTrainingContract` composes
that contract with the existing Modal runtime gate, preserving its output and
caller behavior. The Colab route can now apply Colab-specific runtime and
quota rules to the same source contract without a second manifest parser.

**Validation:** the full Sites Worker suite passes (166 tests); focused tests
cover source verification without a Modal profile and existing Modal contract
behavior. The runtime-module import graph remains acyclic across 54 modules.

**Limit:** Colab still has no public prepare/submit/status caller. Source
inspection is reusable foundation, not evidence that Colab can execute a
repository.

## 2026-11-28 — A6: refresh Colab CLI boundary evidence

**Finding:** the current official [`google-colab-cli` README](https://github.com/googlecolab/google-colab-cli)
documents headless Linux/macOS use, ephemeral `colab run` with runtime
teardown, `colab usage` CU/balance output, OAuth2/ADC, and local state under
`~/.config/colab-cli/`. It does not describe storing OAuth credentials in the
OS keyring. Direct CLI runs remain outside Sites D1 and the shared MCP run
ledger.

**Change:** corrected the superseded runner ADR's credential-storage claim,
and clarified the current hosted-MCP ADR and backlog: CLI invocation in CI is
possible as a standalone job, while an integrated execution host must use the
same owner-bound Sites job and lifecycle contract. A parallel CLI dispatch
route would duplicate Colab execution, retries, authorization, and cleanup.

**Validation:** compared the current official README and CLI command reference
with ADR 0010/0011, the provider specification, and A6 acceptance gates. No
Google login, CLI install, runtime allocation, provider credential, D1 or
admission change occurred.


## 2026-11-28 — A7: centralize the public MCP tool-error contract

**Problem:** `worker/index.js` rebuilt two allowlists inside every caught tool
failure and mixed provider/domain error exposure policy into MCP dispatch.
Unknown failures needed to remain redacted, while existing known public codes
had to remain stable.

**Change:** moved the mapping into `worker/mcp_tool_errors.js` and migrated the
MCP call boundary. The module owns a single allowlist of public domain codes,
accepts RunPod codes only from its typed bounded error shape, collapses legacy
adapter errors to `GATEWAY_DELEGATION_FAILED`, and maps all other errors to
`INTERNAL_ERROR`. The JSON-RPC result envelope stays in the transport layer.

**Validation:** focused tests cover known domain codes, arbitrary error
redaction, typed RunPod validation and legacy error collapse. All 172 Sites
tests pass; the Worker graph is acyclic across 62 runtime modules. Independent
security review found no actionable issues and verified that provider text
stays out of MCP output. No provider call, experiment, deployment, admission,
or configuration change occurred.


## 2026-11-28 — A7: isolate MCP protocol negotiation and scope validation

**Problem:** `worker/index.js` mixed MCP version negotiation, protocol header
and metadata matching, resource-name matching, and OAuth read/execute scope
selection with tool dispatch and provider execution.

**Change:** moved the MCP wire-level validation into
`worker/mcp_protocol.js`. It owns supported-version constants, parsing result
errors, current-version metadata/header checks, tool/resource name checks, and
the scope decision derived from the canonical read-only tool classification.
The entrypoint routes only requests accepted by this boundary. Tool routing,
plan validation, and provider execution remain downstream.

**Validation:** focused protocol tests cover legacy default negotiation,
unsupported versions, current-version metadata mismatch, read-only calls and
write-scope denial. All 175 Sites tests pass; the Worker graph is acyclic
across 63 runtime modules. Independent read-only security review found no
actionable issues and confirmed authorization and metadata validation precede
dispatch. No provider call, experiment, deployment or admission change
occurred.

## 2026-11-28 — A7: align Colab client guide and expose RunPod recovery errors

**Finding:** `docs/GOOGLE_COLAB_CLI.md` described the Colab execution lifecycle
as not yet connected even though the PR #70 source candidate has the hosted
Colab adapter and shared owner/run ledger. That stale passage blurred source
readiness, release readiness, and admission. The guide also overgeneralized
the CLI's CI credential path. Separately, missing RunPod account-lease and
provider-job recovery errors were converted to generic `INTERNAL_ERROR`, so an
agent could not tell that an existing run needed recovery rather than replay.

**Change:** updated the guide to distinguish the shared Sites MCP route from
standalone CLI/local MCP runs, and to state that Colab admission remains closed
until release gates pass. The public MCP error contract now preserves the two
bounded RunPod recovery codes while continuing to redact arbitrary provider
messages.

**Validation:** focused error-contract tests pass (3/3) and `git diff --check`
passes. No Colab CLI job, provider call, experiment, credential, deployment,
or admission change was made.

## 2026-11-28 — A3: audit Modal adapter-journal loss paths

**Finding:** Modal has two distinct submit paths, so the missing-record case
must be checked at both boundaries. For the fixed delegated route, Sites D1's
`submit_attempted_at` is the durable dispatch claim; a status/cancel request
reconstructs only the deterministic handle, never retries submit, and maps a
missing Modal Dict claim to `SUBMISSION_OUTCOME_UNCONFIRMED`. For owner-selected
training, D1's `dispatch_claimed_at` prevents a repeated `training_submit` from
dispatching again. A missing adapter record makes status/cancel return
`uncertain` through the existing not-found mapping.

**Evidence:** `worker/delegated_experiment_lifecycle.js`,
`worker/training_submit.js`, `worker/training_tools.js`, and
`modal/provider_adapter.py`. `worker/index.test.js` covers a missing fixed-lane
adapter claim. A new `worker/training_tools.integration.test.js` covers the
owner-selected custom-training path through Sites' D1 state projection and a
missing adapter journal. Status/cancel return
`SUBMISSION_OUTCOME_UNCONFIRMED`, provider allocation and cleanup `unknown`,
and status-only recovery; repeated submit remains local to D1.

**Validation:** the new training-tools integration test and existing source
registration integration test pass (2/2). No provider call, experiment,
deployment, credential, or admission change was made.


## 2026-11-28 — A7: centralize the MCP tool-result projection

**Problem:** `worker/index.js` converted domain return values into the
schema-v2 envelope and separately assembled legacy text-only, structured
content, and current-protocol completion metadata. This made result
compatibility a transport implementation detail and duplicated tool success
and error shape construction in the dispatcher.

**Change:** moved normalization and the success/error projections into
`worker/mcp_tool_result.js`. Domain tools provide values, while the module owns
the stable public envelope and version-specific MCP result shape. The oldest
supported protocol remains text-only; later versions include structured
content; the current version also carries its completion type and server
metadata. Errors accept only the already sanitized code from
`mcp_tool_errors.js`.

**Validation:** focused tests cover envelope normalization, all three protocol
result shapes, and the bounded error projection. All 178 Sites tests pass; the
Worker graph is acyclic across 64 runtime modules. Independent read-only
security review found no actionable findings and confirmed provider/internal
error details remain redacted. No provider call, experiment, OAuth flow, or
deployment occurred.

**Source correction (2026-11-28):** a follow-up check of the official CLI's
current authentication reference found that OAuth credentials moved to the
OS-native keyring on 2026-10-21. `~/.config/colab-cli/` still holds session,
settings, and history files, but is no longer the current OAuth-token store.
The ADRs and user guide now distinguish these paths. CLI execution can run in
CI when an accepted Colab identity is available; ordinary hosted CI does not
inherit a developer's Mac keyring, and a direct CLI job still bypasses the
GPU Control ledger.

## 2026-11-28 — A6: isolate Colab capability validation and projection

**Problem:** `google_colab_tools.js` owned OAuth/tool routing, provider-response
validation, and the public capability projection. That mixed the Sites use case
with Colab's external response contract and made later lifecycle work harder to
review independently.

**Change:** moved strict subscription/runtime validation and the minimal
capability projection into `worker/google_colab_capabilities.js`. The module
returns only tier, runtime counts, and allowlisted GPU spec fields; provider
tokens, URLs, and unrelated response fields cannot pass through. The tool
handler now owns orchestration and user-facing lifecycle status only.

**Validation:** the focused Colab capability tests and full Sites Worker suite
pass; the import graph remains acyclic across 33 runtime modules. No Google API,
OAuth configuration, runtime allocation, or provider setting was changed.

**Limit:** this is a read-only provider boundary. Colab still cannot be
prepared, submitted, monitored, cancelled, or cleaned up through the shared
Sites run lifecycle.

**Agent routing follow-up:** the public `experiment_capabilities` description
and operator Skill now direct Colab-specific requests to the separate
`colab_capabilities` read path and explicitly prohibit presenting CLI runs as
Sites-ledger runs. This closes the discovery/documentation gap without
advertising an unsupported submit route or silently switching providers.

**Quota semantics:** Google's current FAQ says paid accounts revert to free
tier restrictions after compute units are exhausted. The MCP still exposes no
remaining-unit balance or per-run quote. The capability response and provider
specification now distinguish subscription-quota availability from both
included-free execution and a dollar spending cap. GPU Control has no
additional-unit purchase or paid-provider fallback path.

**Client architecture:** the user-facing goal is not ChatGPT-only access.
ChatGPT chat/Work is the primary client; other authenticated MCP clients should
share the same owner-bound plan and run ledger. The official Colab CLI remains
standalone and its runs are outside GPU Control. The architecture docs now make
that distinction explicit and require any future client integration to reuse
the shared control-plane authorization and lifecycle rather than fork history.
This is a target contract, not evidence that a second client is already wired.

**A13 identity foundation:** migration `0035_github_owner_identity.sql` and
`github_app_connection.js` now persist the immutable numeric GitHub user ID
after the callback proves access to the exact selected installation. One
GitHub subject can bind to only one Sites owner, and an owner cannot silently
switch GitHub identities through a routine reconnect. Focused OAuth callback
and D1 migration checks pass. A14 now adds the OAuth authorization server and
scope/challenge path in source; deployment and external-client handshake
remain release gates.

## 2026-11-28 — A6: validate Colab capability responses at the provider boundary

**Problem:** the hosted Colab client bounded and parsed responses, but the
capability projection accepted loosely shaped runtime/spec arrays. These are
external provider facts used to choose a later execution plan, so malformed
resource identities should not be silently counted as current capacity.

**Change:** the Colab capability module now validates subscription tier,
runtime variant, accelerator, shape, eligibility and runtime resource name
before projecting GPU eligibility or active runtime counts. Runtime names,
proxy URLs and short-lived credentials remain outside the agent response.
Malformed or incomplete provider records fail closed with a stable error. The
capability contract also states that per-run cost and remaining quota are
unknown, and that no paid fallback is allowed; it cannot label an eligible GPU
as guaranteed free compute. The internal hosted-MCP client now allowlists only
the three read operations needed for capability discovery; runtime allocation,
session mutation and code execution are rejected until the owner-bound run
lifecycle exists.

**Validation:** 128 Sites Worker tests pass; the Worker module graph remains
acyclic across 31 modules; migration-forward tests, Worker build and artifact
validation pass; `git diff --check` passes. No Google request, OAuth setup,
runtime creation, provider configuration or deployment occurred.

**Limit:** this is a stricter read-only capability boundary. Colab still does
not have an exact plan, shared owner-run ledger lifecycle, execution, result
and artifact verification, cancellation or cleanup integration. It is not
yet an executable ChatGPT route.

## 2026-11-28 — A7: make canonical JSON serialization authoritative

**Problem:** plan identity, owner authorization, delegation signatures,
provider receipts, evidence checksums and stored plan comparisons each carried
their own recursive key-sorting serializer. Small semantic drift between those
copies could make equivalent plans compare differently or change signed bytes.

**Change:** added `worker/canonical_json.js` as the single Worker serializer
and migrated the Sites entrypoint, training plan, RunPod plan/lifecycle/result,
Modal account evidence, provider adapter signing, and experiment input
validation. Callers may supply their stable domain error code while the byte
representation remains one implementation. Existing exported adapter helper
and data formats remain compatible.

**Validation:** all 130 Sites Worker tests pass, including completion signing,
RunPod plan identity, delegated authorization and Modal evidence tests; the
32-module graph is acyclic; migration tests, Worker build and artifact checks
pass. No deployed rows or external provider state changed.

## 2026-11-28 — A6: start the hosted Colab provider foundation

**Problem:** Colab was requested as a ChatGPT-accessible compute resource, but
the retired local Runner cannot be reused and the hosted Google MCP was not yet
connected to the Sites owner identity boundary.

**Change:** documented ADR 0011 selecting Google's hosted Colab API MCP. Added
owner-scoped OAuth state, PKCE, verified Google identity, AES-GCM refresh-token
storage, access-token refresh, disconnect/revocation, and a fixed-origin
Google MCP client with a tool allowlist and bounded request/response sizes.
Added migration 0034 and a connection/capability tool surface. No provider run
or runtime creation is currently available; capability output states that the
execution lifecycle is not implemented. The official Colab CLI remains an
independent local/CI option and does not restore the retired Sites Runner.

**Validation:** all 127 Sites tests and migration tests pass; the 31-module
Worker graph is acyclic; the Worker artifact builds; `git diff --check` passes.
An unrelated Node 26 build failure in `copy-worker-runtime.mjs` was fixed by
wrapping `path.basename` in an explicit callback. No Google OAuth secret was
configured, no live Google request was made, no deployment occurred, and no
runtime was allocated.

The Codex Security diff-scan service rejected this worktree because it could
not resolve it as a non-bare Git worktree. This is an unresolved review gate,
not a clean security-scan result; no canonical scan report was generated.

**Remaining A6:** exact Google MCP output validation, connect/capability
integration tests, immutable GitHub source staging, exact plan, async run
ledger, safe cancellation, artifact verification, cleanup, provider selection,
deployed owner acceptance, and independent security review. This slice is not
Colab acceptance or completion.

## 2026-11-28 — A1: remove duplicate inspection from the chat run path

**Problem:** the operator Skill instructed an agent to call `training_inspect`
after registration and then call `training_prepare`, although prepare invokes
the same source contract and dependency-lock checks before adding the live
provider, GPU, quote, budget, and admission checks. The public registration
description also directed run requests through `training_preview` first.

**Change:** a run request now proceeds from capabilities to direct repository
registration and `training_prepare`; repository listing is conditional on an
ambiguous source or an unselected-repository response. Detailed inspection and
preview remain available for inspect-only or diagnostic requests. Updated the
MCP description, operator Skill, setup guide, Sites guide, and architecture
flow to share this sequence. No tool schema, provider, execution authority,
or budget behavior changed.

**Validation:** the full Sites Worker suite passes (120 tests); the 28-module
runtime graph is acyclic, generated workload registries are current, the Worker
artifact builds, and `git diff --check` passes. This removes redundant source
and provider reads from the normal repository-run path; it does not add a
provider or make the Modal candidate released/available.

## 2026-11-28 — A7: isolate owner-selected execution readiness

**Problem:** the fixed-workload capability projection also resolved a separate
owner-selected experiment contract: GitHub ownership, custom Modal runtime
profile, monthly/per-run budget, adapter profile match, and its next actions.
That mixed fixed-workload availability with a distinct path for ordinary-chat
repository experiments.

**Change:** moved the owner-selected capability projection and its delegated
adapter evidence into `worker/owner_training_capabilities.js`. The fixed-route
projection remains in `worker/provider_capabilities.js`, which composes the
owner-specific result into the existing MCP response and maps provider adapter
readiness to registered workloads. Response fields, blockers, ordering and
admission conditions are preserved. The new boundary is the place to evolve
owner-selected provider selection independently from fixed demos.

**Validation:** all 120 Sites tests pass, including capability schema,
owner-bound GitHub, profile mismatch, budget and adapter readiness coverage;
the 28-module graph is acyclic, generated files are current, Worker build,
artifact validation and diff checks pass. This is local source only; no
provider setting or runtime state changed and no compute was started.

**Product boundary:** owner-selected execution remains Modal-only in PR #70.
RunPod, Kaggle, Hugging Face and Colab have not gained custom-repository
execution from this extraction.

## 2026-11-28 — A7: extract the bounded Modal HTTP client

**Problem:** the Worker entrypoint mixed provider origin/credential checks,
authenticated HTTP, redirect rejection, response-size enforcement, timeout
normalization, Modal request-payload projection and health-response matching
with MCP transport and lifecycle orchestration.

**Change:** moved that cohesive provider boundary into
`worker/modal_http_client.js`. The module owns exact-origin configuration,
bounded request/response behavior and health evidence. `index.js` now imports
the stable functions and remains responsible for policy, authorization,
budget reservations and lifecycle transitions. The entrypoint shrank by 126
lines, from 2,085 to 1,959.

**Validation:** all 120 Sites tests pass, including existing coverage for
credential forwarding, redirects, bounded responses, health evidence and
recovery; the 27-module Worker graph is acyclic, generated files are current,
the build and artifact checks pass, and `git diff --check` passes. No provider
settings, credentials or admission changed and no provider call was made.

**PR/release boundary:** the extraction was pushed to PR #70. Exact-head CI
and review remain independent from local validation; retrieve their current
state from GitHub before making release claims. The PR remains unmerged and
the new module is not deployed.

## 2026-11-28 — A5: shared Modal compute reservation

**Goal:** prevent independent Modal CPU, fixed GPU and training routes from
each spending their own full Sites-side allowance during ordinary ChatGPT
experiments.

**Changes in the PR #70 source candidate:**

- Added `modal_compute_budget_policy` and
  `modal_compute_budget_reservations` as the shared Sites D1 source for Modal
  CPU/GPU workload reservation; the policy is $30 per UTC month and $1 per run.
- Added forward migration `0032_modal_compute_budget.sql`; it carries forward
  old Modal CPU, fixed GPU and claimed training reservations and removes only
  the obsolete Modal route-specific ledgers. RunPod's ledger stays independent.
- Made MAP and owner-selected training reserve their plan ceilings in the same
  D1 batch as the authorization-bound dispatch claim. Made fixed Modal GPU
  claim and reservation atomic. Failed or closed claims remove unclaimed rows.
- Moved Modal CPU reservation after successful provider health and into the
  same batch as its authorization and run claim. A failed health probe no
  longer consumes workload budget.
- Added current-month reserved and remaining values to read-only provider
  capabilities. These values are reservation ceilings, not reported billing.
- Added ADR 0005 and clarified that Modal control-function fees, external
  provider charges and other account activity are outside this Sites ledger.

**Local evidence:** Sites Worker architecture check, workload registry drift
check, 114 Worker tests, migration-forward test, build and artifact validation
passed. The complete Python suite passed (615 passed, 1 skipped, 5 subtests).
Exact-head CI initially caught a stale migration filename expectation; the
expectation now includes `0032_modal_compute_budget.sql`. The focused test and
full Python suite pass locally. No provider was called and no live D1, admission
flag, account limit or deployed Site was changed.

**Status:** source and migration-test batches are committed and pushed to PR #70.
Exact-head CI passed on `99e332626eed1ccc4c12cee83ece45034d9b3d19` across Python
3.11–3.13, Sites/D1, Gateway, project bridge and trusted-reference checks. The
initial failure was the stale filename expectation recorded above. Independent
code review and live migration/deployment acceptance remain pending. Parked
policy remains in force.

## 2026-11-28 — A1: remove a redundant custom-training tool hop

**Goal:** make the user-owned GitHub path straightforward for an agent to
operate from an ordinary ChatGPT request while keeping internal registration
IDs agent-carried.

**Changes:** `training_register`, capabilities, and `training_list` now direct
the agent to `training_preview`. Preview already performs the manifest and
hash-locked dependency checks from `training_inspect` and also validates current
runtime, GPU, quote, and budget. `training_inspect` remains available when the
user asks for details or the agent needs a separate diagnostic. The MCP tool
descriptions now explain this sequence and the shared Modal reservation ceiling
instead of describing retired route-local limits. Backlog evidence was updated
to the current 2,769-line Worker, 3,388-line test file, and 17-module dependency
check.

**Local evidence:** 114 Worker tests, migration-forward test, generated
registry/dependency check, build, and artifact validation passed. No external
provider was contacted; no production D1, admission, or deployment changed.

**Status:** committed and pushed to PR #70 as `9052881446c1e32194c84530663b652ed3089bd3`.
All exact-head checks passed: Python 3.11–3.13, Sites/D1 contract, Gateway, project
bridge, and trusted-reference container. Review and live admission/deployment
remain pending; repository mode remains parked.

## Open product path

The primary product outcome remains ordinary ChatGPT conversation selecting
the user's intended compatible external compute route, running the exact
authorized experiment, and returning verified results and cleanup. The
repository-wide backlog remains open. In particular, A1's current ChatGPT
end-to-end external-GPU acceptance, A3 lifecycle reconciliation, A4 legacy
Gateway disposition, A6 Colab lifecycle integration, and A7–A12 architecture
normalization and guardrails are not complete.

## 2026-11-28 — A7: make the MCP contract and Worker package graph explicit

**Goal:** reduce the Worker entrypoint's mixed responsibilities while ensuring
MCP tool definitions and production packaging have one clear authority.

**Changes:** moved input schemas, descriptions, output schema and MCP tool
annotations/list generation from `worker/index.js` into
`worker/mcp_tool_contract.js`. The entrypoint shrank from 2,769 to 2,564 lines.
Added one static import-graph scanner shared by the architecture check and the
build. Packaging now copies only the modules reachable from `index.js` and
fails if any runtime module is orphaned; this prevents future domain extraction
from silently producing an incomplete Site artifact. The dependency graph is
acyclic across 18 runtime modules.

**Local evidence:** all 114 Worker tests, generated workload registry check,
forward migration replay, Worker build and artifact import validation passed.
The built artifact imported successfully with all 18 runtime modules.

**Validation correction:** exact-head CI caught a Skill contract test that
read tool names from the old `index.js` location. The test now reads the
authoritative `mcp_tool_contract.js`; the focused test and complete Python suite
(615 passed, 1 skipped, 5 subtests) pass locally.

**Status:** implementation and test correction were pushed to PR #70; all seven
exact-head CI checks passed on `ae9b96347864cdfa93574c43738dad0213bbb58b`. PR #70
remains open, blocked on required review. No Site deployment, live D1 migration,
provider change or experiment was performed.

## 2026-11-28 — A0: repair the public source/release documentation boundary

**Goal:** prevent old hosted-state notes from being mistaken for the current
Site and keep the documented chat journey aligned with PR #70 source.

**Changes:** relabeled the November 14 provider/environment section as a dated,
unrefreshed historical snapshot; replaced the obsolete PR #68 approval passage
with the current PR #70 source/deployment distinction; updated migration,
Modal adapter, selected-repository, tool-contract and build descriptions; and
refreshed the architecture map to identify `mcp_tool_contract.js` as the MCP
contract authority.

**Evidence:** PR #70 source head `ae9b96347864cdfa93574c43738dad0213bbb58b` had all
seven required CI checks pass. This documentation-only follow-up changes no
runtime files and does not claim deployment or live provider readiness.

## 2026-11-28 — Product alignment: chat-first external compute

**Goal:** keep repository-wide architecture work anchored to the actual user
outcome: ask ChatGPT to try an experiment in normal conversation and have the
agent use a real compatible external GPU without exposing internal IDs or
provider API details.

**Decision:** recorded in ADR 0006. “GPU configured” and “this owner-selected
repository can execute on that GPU” are distinct capabilities. Modal is the
first source lane in PR #70; RunPod arbitrary-source execution is the next
required route. Kaggle and Hugging Face fixed workloads remain limited to their
declared workload contracts, and Colab must join the same Sites lifecycle
before it is described as an integrated GPU Control provider. The user-facing
workflow stays provider-neutral and selects only currently compatible routes
within the owner's separate provider authorization and budget.

**Current gap:** no single owner-selected repository can yet be routed across
the external GPU providers. RunPod, Kaggle and Hugging Face fixed-workload
support does not satisfy that gap. PR #70 remains an unmerged, undeployed
candidate and repository activation remains parked.

**Independent review:** the Codex Security diff-review setup validated the
exact `05958170...812ed0c` range in both the linked worktree and two standalone
clones, but the scan launcher rejected each valid non-bare Git worktree with
`Review changes requires a non-bare Git worktree with a resolvable HEAD`. No
security result was produced; the plugin review is not complete.

**Updated release evidence:** GitHub reports all seven checks successful on
head `812ed0c8c1e120beae46ba7c23a3bac7d0fb0987`: Python 3.11, 3.12, and 3.13;
Sites Worker and D1 contract; Gateway; Project bridge; and Trusted reference
container. PR #70 is still open and merge-blocked. Its net diff is 100 files
(+10,024/−349), which makes focused, independently reviewable change batches a
priority. The current head remains source only: no Site deployment, D1
migration, admission change, provider call, experiment, or secret operation
occurred in this batch.

## 2026-11-28 — A1 security and runtime-boundary correction

**Goal:** make the owner-selected GitHub-to-Modal source lane safe enough to
continue toward ordinary ChatGPT use, while closing independently reproduced
account-binding, resource-cap and artifact-routing gaps.

**Changes:** replaced installation-ID-only linking with a one-time, owner-bound
GitHub OAuth flow using state and PKCE; verified that the GitHub user token can
access the exact selected installation; discarded the token without persisting
it; and added migration 0033 to invalidate prior unverified installation
bindings. Installation access tokens now send GitHub's expected repository
name and verify the returned full repository identity. Modal staging and GPU
Sandboxes now use explicit CPU/memory request-limit tuples. Staged wheels are
readable by the unprivileged training user, wheel downloads target the manifest
Python ABI, and the Worker delegation allowlist includes declared
training_artifact retrieval. Added the MAP account-evidence ADR (now ADR 0013
after resolving a duplicate ADR number) and documented OAuth configuration
and the one-time reconnect consequence.

**Local evidence:** 117 Worker tests, acyclic 18-module graph, registry drift
check, forward migration replay, Sites build and artifact validation pass.
Modal Python tests pass with test_map_training_backend.py excluded locally
because this workspace lacks the Modal SDK; CI has a dedicated SDK-backed
test for it. No provider, production D1, account setting or deployment was
changed, and no experiment was started.

**Status:** code batch committed as ed76b405039f8b0c737ccce46e1e55b9caf51441
and pushed to PR #70. The PR is open and unmerged; all seven exact-head checks
were queued at that batch's last read. The independent security scan remains
incomplete; the local scanner has previously rejected valid worktrees without
producing results. Migration/deployment, GitHub OAuth hosted-flow test,
admission, real external-GPU acceptance, and end-to-end ChatGPT verification
remain release gates. Repository mode remains parked.

## 2026-11-28 — A0: refresh exact PR and release evidence

**Goal:** keep the architecture record aligned with the actual GitHub head and
the user's core product requirement: ordinary ChatGPT conversation must reach
authorized external GPU compute when the experiment needs it. A CPU container
route or a fixed-workload provider canary is not equivalent acceptance.

**Evidence refreshed:** PR #70 is open and unmerged at
`bda7df121e3c0df6f340489f385c04eb38035089`; GitHub reports `mergeable: true`.
All seven checks on that exact head remain queued. The latest inline
review-thread read returned zero unresolved threads. PR metadata records a
108-file diff (+10,809/−501). The candidate only implements owner-selected arbitrary source
execution on Modal GPU; RunPod remains a fixed canary, Kaggle/Hugging Face remain
fixed-workload routes, and Colab is not integrated. The candidate is unmerged,
undeployed, and the repository remains parked.

**Change:** refreshed A0 and the repository-map release header so mergeability,
review, CI, deployment, and provider acceptance are described as separate
facts. The product outcome and external-GPU acceptance boundary remain explicit.

**Validation:** read-only GitHub PR/check/review-thread queries and local
worktree/commit inspection. No provider, production D1, credentials, admission,
deployment, or experiment was touched.

**Status:** the documentation refresh was committed as `7c6ec6d`, followed by
two A7 source batches (`118ef2e` and `3c1f3a9`) and pushed to PR #70. The
current source head remains a candidate, not a complete or deployed product.
The exact-head CI is queued. Next priority is continue A1/A3 and repository-wide
architecture batches against the actual ChatGPT-to-external-GPU lifecycle.
Do not represent PR #70 as a complete product.

## 2026-11-28 — A7: isolate exact MCP input validation

**Goal:** make the Sites entrypoint compose domain behavior rather than own
provider-aware request contracts, while preserving the existing public MCP
schema and strict owner/plan-bound runtime checks.

**Change:** moved the experiment and training runtime argument validators,
registered workload normalization, and provider-approved-plan validation from
`worker/index.js` into `worker/experiment_input_contract.js`. The module owns
the exact environment-bound validation seam and imports provider plan
validators; RunPod's approved-plan validator now lives beside its plan contract
in `worker/runpod_plan.js` and is re-exported by the lifecycle module for its
existing module callers. `mcp_tool_contract.js` continues to own the
client-visible JSON Schemas, descriptions and annotations. Existing external
tool names and payloads are unchanged. Also moved selected-repository
verification and short-lived read-token minting behind
`github_app_connection.js`; the Site entrypoint now supplies only the
owner-bound source-token port. The Worker entrypoint is 2,392 lines, 220 fewer
than the 2,612-line baseline; the input-contract extraction accounts for 211
lines of that reduction. The acyclic runtime graph increased from 18 to 19
modules.

**Validation:** all 118 Worker tests pass; the acyclic 19-module architecture
and generated registry checks pass; forward migration replay passes; the Site
build copies the complete reachable module graph; and artifact validation
passes. No provider or production operation was performed.

**Status:** implementation and architecture documentation are validated; the
changes were committed and pushed as `118ef2e` (contract extraction) and
`3c1f3a9` (owner-scoped source-token boundary). PR #70 exact-head CI is queued
on `3c1f3a9`.

## 2026-11-28 — A7: move GitHub MCP operations out of the composition root

**Goal:** keep `index.js` responsible for authenticated transport composition
while the GitHub source domain owns its user-facing tool workflow.

**Change:** moved GitHub connection start/status/disconnect and selected-
repository listing into `worker/github_tools.js`. `index.js` now routes those
tool names through the domain boundary and passes owner-scoped token issuance
to the training tools as a narrow source-read callback. Existing public MCP
names, response shapes, owner checks and callback/web OAuth routes are retained.

**Validation:** 118 Worker tests pass, including authenticated GitHub tool
dispatch and repository access; the import graph is acyclic across 20 reachable
modules. Migration replay and artifact build/validation are to be rerun before
this batch is committed. No provider call or production setting was changed.

**Status:** source and documentation changes were committed and pushed as
`bda7df1`; follow-up evidence was recorded in `8318cc8`. At that recorded
snapshot, all seven exact-head CI checks were queued. The candidate still
exposes arbitrary owner-source execution only on Modal GPU and does not meet
the multi-provider acceptance requirement.

## 2026-11-28 — A7: align migration test inventory with GitHub owner proof

**Finding:** exact-head Python CI on `8318cc8` failed because the migration
inventory test stopped at migration 0032, while the source contained migration
0033. The failure was independent of the current Sites module rename.

**Change:** added migration 0033 to the expected inventory and extended the
forward migration test to assert its new OAuth state columns and its deliberate
invalidation of legacy, unverified GitHub installation bindings and state.

**Validation:** the focused migration test and the full Python suite pass
locally (`615 passed, 1 skipped, 5 subtests`). No live D1 migration was run.

**Status:** committed and pushed separately as `e3d0b6a`. Exact-head CI for
that revision is queued.

## 2026-11-28 — A4: name the Sites transport after its actual provider boundary

**Goal:** make the ChatGPT Sites execution path distinguishable from the
separate legacy Gateway service, so future external-provider work has a clear
transport boundary.

**Changes:** renamed the internal Sites client module and functions from
`gateway_delegation` / `delegateGatewayTool` to
`provider_adapter_client` / `callProviderAdapterTool`. The client uses
`PROVIDER_ADAPTER_*` configuration and authenticates to the Modal provider
adapter. Existing D1 table names and `GATEWAY_DELEGATION_*` error codes remain
because they are persisted/returned compatibility contracts. Repository and
backlog maps now explain that distinction. The legacy Gateway itself and its
separate callers are untouched.

**Validation:** all 118 Sites Worker tests pass; the 20-module import graph is
acyclic; the generated registry check, forward migration replay, Worker build,
artifact validation, full Python suite (`615 passed, 1 skipped, 5 subtests`),
and `git diff --check` pass locally. Existing external response error codes
retain their compatibility spelling. No provider, D1 production state,
admission flag, credential or deployment was changed.

**Status:** local changes are validated and ready to commit. This cleanup does
not alter product capabilities: arbitrary owner-source execution remains
Modal-GPU-only on this branch, and end-to-end ChatGPT external-GPU acceptance
is still outstanding.

## 2026-11-28 — A1/A5: bind MAP L4 account evidence to the confirmed plan

**Finding:** the PR's fixed Modal T4 canary required short-lived account
evidence, but MAP L4 training relied only on configured price and the Sites D1
reservation. Those do not establish the Modal Workspace's actual usage limit
or current utilization.

**Changes:** introduced one shared Sites validator for Modal GPU account
observations and reused it for the fixed T4 route. MAP L4 preview now requires
an operator-observed `unjuno/main` Workspace record with an exact `$1.00`
limit, matching L4 quote, current credits/charges, short expiry and enough
remaining headroom for the confirmed plan ceiling plus one cent. The complete
record is included in the immutable plan/fingerprint and shown on the owner
confirmation page. Submit validates the evidence again before budget
reservation, authorization consumption, or adapter dispatch. MAP's configured
monthly ceiling is hard-bounded at `$1.00`. ADR 0013 records that this is
operator-supplied evidence, not a signed live billing API attestation.

**Validation:** 120 Sites Worker tests pass, including fresh/stale/over-budget
L4 evidence, exact quote and cap binding, and submit-time evidence change
rejection. The Worker graph is acyclic across 21 modules. Registry drift,
migration replay, artifact build/validation, and the custom-training Python
test suite pass locally. No provider or production setting was touched.

**Status:** local changes are validated and uncommitted. The branch still
provides arbitrary owner-selected execution only on Modal GPU; RunPod custom
repository execution and ordinary ChatGPT end-to-end acceptance remain open.

## 2026-11-28 — A0/A1: align the candidate with the chat-first product goal

**Product invariant:** in an ordinary ChatGPT or Work conversation, the user
describes an experiment in natural language; the agent resolves the user's
authorized source and compatible external GPU route, carries internal IDs and
provider details itself, then returns verified progress, results and cleanup.
Local containers are for development and checks; they do not satisfy the
product outcome. This invariant is recorded in ADR 0006 and governs the
provider roadmap.

**Current evidence:** PR #70 is open and unmerged at
`a9a85e2db90a54d521c649a68745e6320096f6b3`. All seven GitHub checks for the
preceding code SHA `44f21867dbd7f7066ca16bb6441cf9ea3b07edee` pass; exact-head
checks for this documentation-only update are running. The candidate adds
owner-selected source execution on Modal GPU only. RunPod remains
fixed-workload; Kaggle and Hugging Face remain fixed registered workloads;
Colab is not integrated. The repository remains parked, so no live
arbitrary-source admission or deployment is implied. The PR diff is 112 files
(+11,247/−575). Ten of 19 inline review threads were unresolved at the initial
read; after matching each finding to current code and tests, all inline threads
have been resolved. The PR description is synchronized with the current
capability boundary and check state.

**Next implementation order:** keep the Modal candidate isolated and reviewable;
close remaining current-head correctness/security findings; then implement the
same owner-selected lifecycle for RunPod behind a provider adapter that shares
source identity, plan, authorization, provider-specific budget, idempotency,
status/cancel, artifacts and cleanup contracts. Do not infer this from the
fixed RunPod canary. Before advertising or activating any route, prove its
exact capability from current policy and acceptance evidence. Colab follows
only if it can honor the same owner, quota/budget, cancellation and artifact
contract; a direct independent MCP would bypass the product lifecycle.

**Validation:** exact-head check diagnostics report seven successes for the
preceding code SHA; the latest documentation-only head's seven checks are
running. Read-only PR metadata and review-thread state were refreshed. No
provider call, live D1 operation, secret, admission change, deployment or
experiment was performed.

**Status:** code and architecture records are pushed, the PR description is
synchronized, and addressed review threads are reconciled. This is not product completion:
there is no deployed ChatGPT end-to-end owner-selected GPU acceptance for the
current candidate, and RunPod arbitrary-source execution is not implemented.

## 2026-11-28 — A1: define RunPod owner-selected execution gates

**Finding:** the checked-in RunPod integration is a fixed Serverless canary.
Official RunPod documentation describes queue endpoints as retrying failed
jobs, with per-job execution timeout and TTL controls. Its workers are deployed
custom Docker images and can process requests successively. The current
RunPod contract does not establish source-code isolation, clean per-job state,
bounded retry billing, or durable result capture for user-selected code.

**Change:** added proposed ADR 0008 and linked it from the architecture index,
backlog, and provider map. The ADR requires a GPU Control-owned immutable
worker, strict owner/plan-bound envelopes, per-job isolation, worker-reuse
cleanup, retry-aware cost bounds, durable result/artifact capture, and exact
provider acceptance. It explicitly does not authorize endpoint mutation,
secrets, deployment, or GPU execution.

**Evidence:** current source inspection of the Sites RunPod provider, plan and
lifecycle modules; official RunPod [endpoint overview](https://docs.runpod.io/serverless/endpoints/overview),
[endpoint settings](https://docs.runpod.io/serverless/endpoints/endpoint-configurations),
and [request lifecycle](https://docs.runpod.io/serverless/endpoints/send-requests).
This confirms documented API behavior only; it does not prove account endpoint
settings or worker runtime isolation. No RunPod API was called.

**Status:** the implementation gate is now explicit. The route remains
unimplemented and unadvertised. Next, inspect the worker image/handler and
document a concrete isolated execution boundary plus retry/cost proof before
writing provider code. Current PR head CI remains pending from the last read;
no source test or provider execution was performed for this documentation-only
batch.

## 2026-11-28 — A0/A1: restore current release state and RunPod cost evidence

**Product invariant:** the product is for an ordinary ChatGPT/Work conversation
where the user describes an experiment and the agent resolves authorized
source, selects a compatible external GPU, carries internal identifiers,
executes, monitors, and returns results and cleanup evidence. A local container
is a development tool, not an acceptable substitute for this user outcome.

**Refreshed source/release state:** PR #70 remains open, unmerged and mergeable
at `d4a517797a8052f71e26b28d92aa22ba9b4cf661`; its diff is 113 files
(+11,379/−575). All seven exact-head checks pass. Inline review threads have
been reconciled, while independent security review and the required GitHub
review decision remain outstanding. Owner-selected arbitrary-repository
execution exists only in the PR candidate for Modal GPU. RunPod is a fixed
canary, Kaggle and Hugging Face are fixed registered workloads, and Colab is
not integrated. Policy remains parked; no deployment, admission change or
live arbitrary-source run is established.

**RunPod cost finding:** source models 305 billable seconds as the 300-second
job TTL plus 5-second idle timeout. RunPod's current endpoint settings guide
says workers are billed during initialization and the default init timeout is
420 seconds. The source does not bind that setting, so the existing estimate
understates cost even for one initialization; retry and repeated worker-start
accounting remain unresolved. ADR 0008 now records that the current canary
quote is not a proven hard maximum charge and requires enforced bounds before
owner-selected RunPod execution.

**Validation and limits:** refreshed PR metadata and exact-head GitHub checks
read-only; checked the provider client, plan, lifecycle and tests locally; read
RunPod's official endpoint settings and request-policy documentation. No
provider API, experiment, production setting, credential, D1, or deployment
was used. This documentation correction does not implement RunPod support or
complete the ordinary ChatGPT end-to-end experience.

## 2026-11-28 — A7: separate training policy/profile from plan orchestration

**Problem:** `experiment_input_contract.js` and `mcp_tool_contract.js` imported
`training_plan.js` only to read policy ceilings. That made public contract
modules depend inward on the planning use case; runtime-profile normalization
also lived in the plan module despite having other callers.

**Change:** moved immutable lane ceilings and MAP defaults to
`worker/training_policy.js`, and moved owner-selected runtime environment
normalization to `worker/training_runtime_profile.js`. Updated all callers and
removed the old definitions. Added a Worker architecture rule that contract
modules cannot import the generic training-plan orchestrator; the legitimate
RunPod plan validator dependency remains allowed. Refreshed the measured
Worker and test-file sizes in the repository map and backlog.

**Validation:** `npm test` passes all 120 Worker tests, registry drift check,
and architecture check across 23 runtime modules. Worker build copied all 23
reachable modules and artifact validation passed. `git diff --check` passes.
The first version of the new architecture rule also rejected the legitimate
RunPod provider-plan validator; narrowed it to the actual forbidden dependency
before the passing run. Exact-head CI passed all seven checks on
`e615b395f62fb70c28c37701dc66300ffc1c79b9`. No provider or production
configuration was touched.

**Review limitation:** attempted the independent Codex Security diff scan for
PR #70's exact `main...e615b395` range. The scan setup rejected the linked
Git worktree with “requires a non-bare Git worktree with a resolvable HEAD” and
returned no scan ID. No substitute scan or report was fabricated. Independent
security review of PR #70 remains open.

**Current source/release state:** PR #70 is open and unmerged at
`e615b395f62fb70c28c37701dc66300ffc1c79b9`, 115 files (+11,472/−575); all
seven exact-head checks pass. Owner-selected execution remains Modal-only in
the candidate; RunPod custom execution and the published ChatGPT end-to-end
path remain unfinished.


## 2026-11-28 — A7: extract capability projection and Modal CPU policy

**Problem:** `worker/index.js` built the read-only provider/workload matrix,
Modal CPU quote and owner-selected readiness response inline. That tied the
agent-facing discovery contract to the HTTP/MCP composition root and mixed
fixed CPU pricing policy with lifecycle code.

**Change:** moved capability projection into
`worker/provider_capabilities.js` and fixed Modal CPU limits/quote into
`worker/modal_cpu_policy.js`. Dispatch injects the existing `modalConfigured`
configuration predicate. Existing public tool and response contracts are
unchanged. No live health probe, provider execution, admission, credentials, or
deployment behavior was added.

**Validation:** `npm test` passes all 120 Sites Worker tests;
`node scripts/check-worker-architecture.mjs` reports an acyclic graph of 25
runtime modules; `node --check worker/provider_capabilities.js` and
`git diff --check` pass.

**Product boundary:** current-source candidate still offers owner-selected
execution through Modal only. RunPod is fixed-workload only; Kaggle and
Hugging Face remain registered-workload routes; Colab remains proposed. This
refactor improves agent-facing capability ownership but does not by itself
complete the ordinary-chat external-GPU product or prove deployed behavior.


**Current source/release state after this batch:** PR #70 is open and unmerged
at `f4ea1039bc9d7a2e2b0c96765f0818c389b903bd` (117 files, +11,652/−686).
All seven exact-head checks passed. Independent security review and required
GitHub review remain outstanding; owner-selected admission remains parked, and
this source candidate has not been deployed.

## 2026-11-28 — A6: distinguish Colab local MCP from hosted adapter surface

**Finding:** Google's official `googlecolab/colab-mcp` README describes a
local stdio server connected to a browser-open Colab session. It requires an
MCP client running on the user's device with `notifications/tools/list_changed`
support; listed compatible examples are Gemini CLI, Claude Code and Windsurf.
That local server does not establish ChatGPT web/Work compatibility and cannot
be called from the hosted GPU Control Sites Worker. The separate hosted Colab
API MCP is the candidate surface for the shared Sites lifecycle.

**Change:** clarified the distinction in the Colab architecture decision and
provider design doc. The standard product remains ChatGPT Sites → owner-bound
provider adapter → Colab API, with one run/budget/artifact/cleanup ledger. No
provider is added, no login is requested, and no runtime is allocated.

**References:** Google Developers Blog and official `googlecolab/colab-mcp`
README, checked 2026-11-28. The exact target client's ability to connect a local
stdio server must be verified independently; the local README does not claim
ChatGPT web support.


## 2026-11-28 — A5/A7: canonicalize provider and route identities

**Problem:** provider route IDs, billing classes, credit eligibility, adapter
host support, budget provider IDs and MCP provider filters were separately
hard-coded. A new route could drift between capability output, validation and
budget reporting.

**Change:** added `workloads/provider-catalog.json` as the authority for
provider billing semantics and route metadata. The workload registry
generator validates workload/route GPU and adapter-manifest compatibility and
generates `worker/provider_catalog.js`. Capability rows, provider budget IDs,
Modal route reporting, delegated adapter route selection, MCP provider enums
and provider filters now consume that generated catalog. Provider-specific
readiness and live budget state remain owned by the capability projection and
D1 policy; the catalog does not claim that a configured adapter can execute a
workload. Existing public route and budget order is preserved.

**Validation:** all 120 Sites tests pass, the 26-module runtime graph is
acyclic, generated registries are current, Worker build and artifact
validation pass, and `git diff --check` passes. No provider, production
setting, admission or credential was changed; no experiment was started.

**Remaining:** exact-head hosted CI, review, merge, deployment and live
ChatGPT/provider acceptance remain separate release gates. RunPod, Kaggle,
Hugging Face and Colab still lack owner-selected arbitrary-source execution;
this catalog refactor makes their actual routes clearer without adding
execution capability.

## 2026-11-28 — A5/A7: derive workload discovery from the canonical registry

**Problem:** the `experiment_capabilities.workloads` response repeated names,
provider IDs, GPU flags, runtime limits, cost ceilings, and cleanup behavior
that already have an authority in the generated workload registry. Adding a
registry entry could leave the agent-facing inventory silently incomplete.

**Change:** workload capability rows now derive their common metadata from the
registry. Provider runtime readiness still comes from current route-specific
checks, and only the explicit existing workload IDs can be marked enabled.
Unknown/new registry entries are included but remain disabled until a route is
explicitly supported. The previous capability array order is preserved.

**Validation:** all 120 Sites tests pass, including the exact capability IDs,
order, route blockers and enablement checks. Registry drift, the 25-module
acyclic architecture check, Worker build, artifact validation, and
`git diff --check` pass. The first test run caught an output-order regression;
the stable public order was restored before the passing run. No provider,
production setting, admission or credential was changed.

**Remaining:** route-specific execution contracts and provider adapters still
need independent compatibility work. Arbitrary repository execution remains
Modal-only in the unmerged candidate; this discovery refactor does not make
RunPod, Kaggle, Hugging Face or Colab arbitrary-source routes available.

## 2026-11-28 — A6: select Colab CLI owner-runner integration (superseded)

**Proposal:** this batch selected a paired, owner-controlled outbound runner
for the Google Colab CLI and recorded the protocol in ADR 0010. The following
correction records why this proposal was replaced before any runner code or
configuration was added.

## 2026-11-28 — A6 correction: preserve retired Runner boundary

**Correction:** the preceding entry's owner-runner direction conflicted with
the existing [`RELEASE_MATRIX.md`](../RELEASE_MATRIX.md) and
[`2026-11-11 Sites architecture pivot`](../decisions/2026-11-11-sites-d1-architecture-pivot.md),
which explicitly retire the macOS Runner, Keychain bearer, and `/runner/*`
routes. Do not implement or revive that path.

**Decision:** superseded ADR 0010 and replaced it with ADR 0011: connect the
official hosted Colab API MCP behind Sites using an owner-scoped Google OAuth
connection and encrypted refresh credential. This keeps ChatGPT Sites and D1
as the single provider/run control plane. `google-colab-cli` remains available
for independent local/CI clients; it is not the hidden Sites runner. Google
MCP OAuth requires a configured client because Google does not support dynamic
client registration. The exact OAuth client, callback and consent prerequisites
are external setup gates.

**Validation:** reviewed the official Google Colab MCP tool schemas, REST
runtime create/idempotency contract, Google OAuth/DCR guidance, CLI automation
and auth docs, and the repository's Runner retirement policy. Updated the
provider design, backlog, architecture index and decision history. No runner,
credential, admission, deployment, or Colab runtime was changed or created.

**Remaining:** implement the hosted-MCP OAuth connection and provider adapter,
including owner isolation, token-at-rest protection, async lifecycle recovery,
bounded results, cancellation, and verified cleanup. Colab remains unavailable
from ChatGPT until the full acceptance sequence passes.

## 2026-11-28 — A13: implement owner-bound OAuth for external MCP clients

**Problem:** ChatGPT's trusted Sites identity header was the only supported
MCP authentication route. Codex and other remote MCP clients could not use the
same owner-scoped run ledger. The verified GitHub subject mapping provided
owner proof but was not yet consumed by an MCP authorization flow.

**Change:** added DCR and OAuth discovery, explicit consent, GitHub user proof,
PKCE S256 authorization-code exchange, MCP audience-bound 15-minute access
tokens, hashed and rotating refresh tokens, replay-family revocation, token
revocation, and `experiments:read` / `experiments:execute` scope gates. ChatGPT
tool contracts remain intact. Both transports enter the same MCP dispatcher
and owner-scoped D1 ledger. Added migration, transport challenge, architecture
check, connection guide, and database-backed tests.

**Validation:** all 138 Worker tests pass; the module graph is acyclic across
34 modules; the forward-migration test, Worker build, and Site artifact
validation pass. The diff was also reviewed manually. The Codex Security diff
scan could not start: its setup inspection validated this worktree, but the
scan launcher twice returned “requires a non-bare Git worktree with a
resolvable HEAD.” No replacement canonical scan/report was created.

No migration, OAuth setting, Site deployment, provider operation, or live
experiment was performed.

**Release limit:** repository source is not a live second-client connection.
Migration 0036, deployed discovery/callback routes, and a fresh no-compute
handshake from an independent OAuth-capable MCP client remain required.


## 2026-11-28 — A7: isolate immutable run artifacts

**Problem:** Worker result persistence and MCP artifact retrieval directly
handled R2 objects in the large entrypoint, splitting ownership, integrity
checks and cancellation-race cleanup across transport and lifecycle code.

**Change:** introduced `worker/run_artifacts.js` as the authority for bounded
result serialization, immutable R2 writes, D1 terminal finalization,
cancellation-winner cleanup, owner-scoped artifact lookup, metadata/checksum
verification and chunk encoding. The entrypoint delegates to this interface.
The Worker architecture checker forbids R2 object calls outside the module.
Historic safe artifact IDs remain readable.

**Validation:** all 142 Worker tests pass; D1 forward migrations pass; Worker
build copied all 35 reachable runtime modules; artifact validation and
`git diff --check` pass. No deployment, migration application, or provider
operation was performed.


## 2026-11-28 — A7: isolate registered-workload prepare resolution

**Problem:** `experiment_prepare` fixed-ID validation, CPU/RunPod/provider
default completion and the owner-bound Kaggle result to ZeroGPU artifact lookup
were embedded in the Worker entrypoint. This made an input contract depend on
the transport composition root.

**Change:** moved those operations into `worker/registered_prepare.js`. The
module owns fixed workload defaults and source artifact selection; Worker
dispatch retains provider admission and plan persistence. Existing tool schema,
owner scope, immutable source pins and response flow are preserved. Added
direct tests for CPU/Kaggle/RunPod resolution and unknown-ID rejection.

**Validation:** all 146 Worker tests pass; D1 forward migration tests pass;
build packages all 36 reachable runtime modules; Site artifact validation and
`git diff --check` pass. `worker/index.js` shrank by 97 lines (2,119 to 2,022).
No live migration, deployment, or experiment was performed.


## 2026-11-28 — A7: unify authorized Modal health checks

**Problem:** the standalone health diagnostic and the submit path each owned
parallel workspace/plan reservation SQL and provider probing. This risked drift
in the one-use and rate-limit rules.

**Change:** moved the complete provider health diagnostic into
`worker/provider_health_diagnostic.js` and made submit reuse that exact path
after checking for an already successful diagnostic. The shared module now
owns readiness persistence and request budget semantics. Submit maps the
shared diagnostic response to the existing submit error code/shape.

**Validation:** all 146 Worker tests pass, including explicit health, provider
rate-limit, oversized response, parallel submit and lost-response cases. D1
forward migration tests pass; build packages all 37 reachable modules; Site
artifact validation and `git diff --check` pass. `worker/index.js` is now
1,875 lines. No live provider request or deployment occurred.


## 2026-11-28 — A7: isolate Modal CPU plan creation

**Problem:** the Worker dispatcher validated and fingerprinted the Modal CPU
plan, persisted its owner/idempotency record, and formatted cost/resource
approval details inline. The shared human authorization TTL was also owned by
the composition root despite being consumed by several flows.

**Change:** moved CPU plan creation to `worker/prepare_modal_cpu_plan.js`;
provider selection and admission remain at dispatch. Centralized the 600-second
single-use authorization lifetime in `worker/human_authorization_policy.js`
and shared it with the plan/confirmation flows. Existing MCP response shape,
fixed resource/cost limits and idempotency behavior remain unchanged.

**Validation:** all 146 Worker tests pass, including registered CPU prepare,
plan idempotency and invalid ceiling cases; D1 forward migration tests pass;
build packages all 39 reachable modules; Site artifact validation and
`git diff --check` pass. `worker/index.js` is 1,854 lines.


## 2026-11-28 — Normalize Worker SHA-256 operations

**Problem:** independently implemented Web Crypto digest-to-hex logic was
spread across authentication, artifact, provider, training and entrypoint
modules, including different handling of text and raw bytes.

**Change:** introduced `worker/sha256.js` as the one production digest
implementation for text/byte input, raw digest bytes and lowercase hex output.
Migrated all Worker production SHA-256 calls, including OAuth PKCE's
base64url digest input, without changing token encodings, identifiers or
checksums. Added known-vector and input-contract tests.

**Validation:** all 148 Worker tests pass; D1 forward migration tests pass;
build packages all 40 reachable modules; Site artifact validation and
`git diff --check` pass. A source scan confirms only the shared utility calls
`crypto.subtle.digest("SHA-256", ...)` in production Worker modules.


## 2026-11-28 — A7: isolate the experiment-list read model

**Problem:** the Worker composition root queried and merged the local D1 run
ledger with delegated provider records, interpreted uncertain/prepared and
cleanup states, applied filters/cursors, and projected one shared list
contract. This mixed a provider-neutral read model into transport dispatch.

**Change:** moved list queries, local execution-origin evidence, delegated
state projection, merge/deduplication, filters and cursor output into
`worker/experiment_list.js`. `index.js` now supplies the authenticated owner
and dispatches the existing operation. The tool schema, owner-scoped SQL,
legacy-row handling, ordering, output shape, and provider adapter indicator
remain unchanged. This does not add or activate a provider route.

**Validation:** all 148 Worker tests pass, including delegated and local
experiment listing and cursor/filter behavior; D1 forward migration tests
pass; build and artifact validation pass; the Worker graph remains acyclic
across 41 reachable runtime modules. No deployment or provider operation was
performed.


## 2026-11-28 — A7: isolate the local run-status read path

**Problem:** `experiment_status` and `experiment_result` duplicated row
loading after RunPod synchronization, bounded log projection, cleanup/result
metadata projection, and user-facing next actions inside MCP dispatch.

**Change:** moved the owner-scoped local run query, provider-sync orchestration
through explicit adapter callbacks, and common status/result response
projection into `worker/experiment_status.js`. Delegated plans still route
through `maybeDelegateRunTool` first; their authorization, provider polling,
and persisted observation behavior are unchanged. Modal status rate limiting
and the provider lifecycle implementations remain in their existing modules.

**Validation:** all 148 Worker tests pass, including owner isolation, RunPod
and Modal status synchronization, delegated plan handling, bounded logs and
result readiness; D1 forward migration tests pass; the Worker graph remains
acyclic across 42 reachable runtime modules; build, Site artifact validation,
and `git diff --check` pass. No deployment or provider operation was performed.


## 2026-11-28 — A7: centralize execution-origin evidence

**Problem:** the shared list and status read models both need to distinguish
current Modal Sandbox records from historical local Runner records. Keeping
the validation inside the list module made status depend on an unrelated
reader and left provenance without an explicit authority.

**Change:** moved receipt/lease validation into `worker/execution_origin.js`.
Both the list and status projections import the same function; it still
requires a valid run-bound cleanup receipt before identifying a retired local
Runner and otherwise reports `unknown`.

**Validation:** all 148 Worker tests pass, including valid, unknown and
historical execution-origin cases; Worker build packages 43 reachable modules;
Site artifact validation and `git diff --check` pass. No provider call or
deployment was performed.


## 2026-11-28 — A7: isolate delegated-provider run persistence

**Problem:** lookup of historical delegated plans, validation and persistence
of adapter observations, and removal of internal provider handles from public
responses were mixed with prepare/submit orchestration in `index.js`.

**Change:** introduced `worker/provider_adapter_run_store.js` as the storage
and exposure boundary for delegated run records. It owns supported-workload
lookup, bounded state/handle/response persistence, and public handle redaction.
Provider policy decisions, budget reservations, submit claims and adapter calls
remain in their existing orchestration path.

**Validation:** all 151 Worker tests pass, including three focused tests for
owner-scoped lookup, bounded observation persistence and handle redaction;
D1 forward migration tests pass; build packages 44 reachable runtime modules;
Site artifact validation and `git diff --check` pass. No deployment or
provider operation occurred.


## 2026-11-28 — A7: isolate local run cancellation

**Problem:** `experiment_cancel` mixed owner-scoped local state transitions,
RunPod cleanup dispatch, Modal cooperative cancellation, and response
projection inside MCP dispatch while delegated cancellation had a separate
adapter path.

**Change:** moved local run lookup, queued cancellation, cooperative
`cancel_requested` persistence, and RunPod synchronization into
`worker/local_run_cancellation.js`. The entrypoint continues to route
delegated runs first; provider cleanup semantics remain provider-owned.

**Validation:** all 151 Worker tests pass, including owner-isolated cancel,
queued terminal cleanup, Modal cooperative request, and delegated cancel;
D1 forward migration tests pass; the Worker graph is acyclic across 45 runtime
modules; build, Site artifact validation and `git diff --check` pass. No
provider operation or deployment occurred.


## 2026-11-28 — A7: isolate provider-run reconciliation

**Problem:** the dispatcher queried and advanced one delegated-provider run
and one native RunPod run, then merged their outcomes into the reconciliation
tool response. The policy was separate, but provider recovery selection and
result aggregation were still composition-root responsibilities.

**Change:** moved delegated and RunPod recovery selection, bounded status
updates, failure responses and combined response projection into
`worker/run_reconciliation.js`. The module receives the two provider lifecycle
ports and does not submit new provider work.

**Validation:** all 151 Worker tests pass, including recovery of one active
delegated run and RunPod lifecycle contracts; D1 forward migration tests pass;
build packages 46 reachable Worker modules; artifact validation and
`git diff --check` pass. No provider operation or deployment occurred.


## 2026-11-28 — A7: isolate Modal CPU submission

**Problem:** owner-plan matching, single-use ChatGPT authorization, health
readiness, shared budget reservation, D1 run creation, and recovery of a lost
submit response were inline in `callTool`. This security-sensitive workflow
was difficult to review separately from provider routing.

**Change:** moved the full Modal CPU submit use case into
`worker/modal_cpu_submission.js`. It owns exact plan/authorization checks,
health-gate reuse, budget and state reservation, idempotent run creation, and
provider submit/recovery. The dispatcher retains request validation and
selects RunPod/delegated/Modal CPU routes. Existing provider and authorization
helpers are narrow injected services.

**Validation:** all 151 Worker tests pass, including lost-submit recovery,
one-use authorization, budget exhaustion, health checks and owner-bound plan
matching; D1 forward migration tests pass; build packages 47 reachable Worker
modules; Site artifact validation and `git diff --check` pass. No provider
operation or deployment occurred.


## 2026-11-28 — A7: isolate Modal CPU lifecycle synchronization

**Problem:** Modal CPU status/cancel/submit reconciliation, recovery after an
absent Sandbox, result validation and artifact finalization still lived in the
Worker composition root. This left the provider's cleanup and result trust
rules spread across dispatcher code.

**Change:** moved status-check reservation, bounded missing-run recovery,
provider state synchronization, cancellation finalization, exact result
validation and artifact persistence into `worker/modal_cpu_lifecycle.js`.
`index.js` composes the lifecycle in status and submit routes; the module uses
the existing Modal HTTP and artifact contracts. Removed the now-unused local
tokenizer digest constant from the dispatcher.

**Validation:** all 151 Worker tests pass, including Modal status, lost-submit
recovery, cancellation and artifact verification; D1 forward migration tests
pass; the Worker graph is acyclic across 48 runtime modules; build, Site
artifact validation and `git diff --check` pass. No provider operation or
deployment occurred. Exact-head CI is pending and is tracked separately.


## 2026-11-28 — A7: isolate delegated provider lifecycle

**Problem:** adapter-backed prepare, submit authorization, provider-specific
budget claims, response-loss recovery, cancellation and status/artifact routing
were implemented together in the dispatcher. This made adding or maintaining
another MCP client/provider route require changes in a large composition root.

**Change:** moved the complete delegated-provider plan and run lifecycle into
`worker/delegated_experiment_lifecycle.js`, including free-provider policy
authorization, Modal GPU active lease, exact approved-plan and one-use
authorization checks, budget reservation/submit claim, idempotent recovery,
provider-handle redaction, and existing-run status/cancel/artifact routing.
The Worker dispatcher now passes the small account-evidence and secure-random
ports and selects the native versus delegated lifecycle. Existing tools and
persisted D1 contracts are unchanged.

**Validation:** all 151 Worker tests pass, including owner-scoped training,
Modal GPU reservation, delegated run recovery and artifact routing; the Worker
graph is acyclic across 49 runtime modules. D1 forward migration, Worker build,
Site artifact validation and `git diff --check` pass. Independent Security
Review found no actionable findings. No provider operation or deployment
occurred.


## 2026-11-28 — A7: consolidate provider budget reservation authority

**Problem:** D1 budget policy projection and the generic RunPod reservation
query lived in separate modules. A provider's advertised per-run/monthly rules
and the reservation enforcement were therefore harder to review as one
contract.

**Change:** moved `reserveProviderBudget` into `worker/provider_budget_policy.js`
beside provider budget policy reads and the shared Modal reservation builder.
`index.js` now consumes the canonical reservation function. Added focused
SQLite-backed coverage for policy ceilings, exact retries, conflicting retry
amounts and unknown providers.

**Validation:** all 152 Worker tests pass; the graph remains acyclic across 49
runtime modules; D1 forward migration, Worker build, Site artifact validation
and `git diff --check` pass. No provider operation or deployment occurred.


## 2026-11-28 — A7: isolate multi-client request authentication

**Problem:** MCP principal resolution, ChatGPT identity-header interpretation,
owner allowlisting and OAuth bearer challenges were embedded in the dispatcher.
That made the multi-client identity boundary harder to audit and left the
architecture check enforcing the older entrypoint-only location.

**Change:** moved request identity resolution and `401`/`403` bearer challenge
construction into `worker/mcp_request_auth.js`. The entrypoint now receives a
resolved principal; browser confirmation pages use the same owner resolver.
Updated the architecture check to allow header and allowlist interpretation
only in this dedicated boundary. Added direct tests for owner resolution,
scope projection, malformed bearer handling and challenge responses.

**Validation:** all 156 Worker tests pass; the Worker graph is acyclic across
50 runtime modules; D1 forward migration, Worker build, Site artifact
validation and `git diff --check` pass. Independent Security Review found no
actionable findings. No provider operation or deployment occurred.


## 2026-11-28 — A8: separate MCP schema and GitHub source tests

**Problem:** pure public MCP tool-contract assertions and GitHub source pinning
tests were embedded in the 3,445-line Worker integration test, alongside route,
storage and provider lifecycle scenarios.

**Change:** moved tool schema/description assertions into
`worker/mcp_tool_contract.test.js` and pinned repository/default-branch source
tests into `worker/training_source.test.js`. The integration suite now tests
HTTP routing and D1-backed behavior without owning these module contracts.

**Validation:** all 156 Worker tests pass; the graph remains acyclic across 50
runtime modules. No contract coverage was removed; only test ownership changed.


## 2026-11-28 — A8: isolate owner-selected training registration coverage

**Problem:** the 631-line test for GitHub source registration, owner isolation,
immutable commit checks, plan readiness, and repeatable registration lived in
the same `index.test.js` as MCP transport, provider health, and other lifecycle
contracts.

**Change:** moved that complete test into
`worker/training_registration.integration.test.js`. Its SQLite/D1 adapter,
assertions, and test inputs are preserved. The extracted test uses a small
local environment fixture because it replaces the generic worker test
database, which previously gave it an unrelated shared mock D1 implementation.
The `worker/index.test.js` remains the integration-suite entry for remaining
transport and cross-domain behavior.

**Validation:** all 156 Sites Worker tests pass and the dependency graph is
acyclic across 50 runtime modules. No provider operation or deployment occurred.

**Client portability:** clarified that other chats/agents connect through the
same owner-bound MCP OAuth contract only after PR #70's migration and routes
are deployed and a fresh no-compute handshake passes. This is not yet a live
claim or an anonymous public API.


## 2026-11-28 — A11: centralize owner-selected runtime configuration reads

**Problem:** Owner runtime image, hourly and staging rates, quote expiry,
runtime duration, and run/monthly ceilings were converted from Worker
environment bindings in both `training_runtime_profile.js` and
`training_plan.js`. This allowed runtime policy consumers to interpret the
same values independently.

**Change:** `training_runtime_profile.js` remains the sole parser for these
profile settings. `training_plan.js` now consumes its normalized object for
preview defaults, saved-plan readiness, and submit-time runtime/budget checks.
The architecture check rejects raw reads of those settings outside the
normalization module. Admission remains its separate live gate; no defaults,
ceilings, or persisted plan fields changed.

**Validation:** focused profile tests cover normalized numeric values and
missing settings; the full Sites suite passes with 158 tests and a 50-module
acyclic runtime graph. D1 migration test, Worker build, artifact validation,
and diff check pass. No provider operation or deployment occurred.

**Independent review:** no actionable findings. The review confirmed that
missing settings still fail closed and the normalization preserves existing
runtime/budget semantics.


## 2026-11-28 — A11: normalize the reviewed MAP runtime configuration

**Problem:** the fixed MAP training source SHA, image identity, price quote,
runtime, and monthly budget were read and numerically converted across input
validation, source readiness, planning, and submit checks. This made it harder
to tell which code owned the current fixed execution configuration.

**Change:** added `worker/map_training_configuration.js` as the parser for
those values and migrated each consumer. The architecture check now rejects
raw reads outside that module. MAP admission and the shared control-plane
signing key remain separate settings with different owners.

**Validation:** added tests for normalized values and missing-setting behavior.
All 161 Worker tests pass and the runtime graph remains acyclic across 51
modules; D1 migration, Worker build, artifact validation, and diff checks pass.
No provider operation or deployment occurred.

**Independent review:** no actionable findings. Review confirmed that
source/image pinning, quote validation, runtime limits, and budget checks are
unchanged and malformed or missing settings still block execution.


## 2026-11-28 — A11: centralize training admission flag interpretation

**Problem:** owner-selected admission was interpreted separately in capability
projection and training lifecycle code; the MAP admission flag had several
independent reads in plan preparation, status, and submit paths.

**Change:** the owner profile module and MAP configuration parser now each own
their strict literal-`true` admission parser. Capabilities and training
lifecycle paths consume those helpers. Admission remains an explicit live gate
and is not conflated with profile validity or provider policy.

**Validation:** tests verify only the exact string `true` opens the setting.
All 162 Worker tests pass; the 51-module graph is acyclic; migration, build,
artifact validation and diff checks pass. No provider operation or deployment
occurred.

**Independent review:** no actionable findings. Capability, prepare, status,
and submit retain the same fail-closed literal-`true` admission behavior.


## 2026-11-28 — A11: centralize the shared training authorization identity

**Problem:** the shared control-plane SHA used to bind owner and MAP training
authorization was read directly by capabilities, plan submission, and Site
authorization routes. Its security role was distinct from ordinary execution
profile settings but had no explicit configuration boundary.

**Change:** added `worker/training_security_configuration.js` as the sole
binding reader and migrated those consumers. The architecture check now rejects
direct reads elsewhere. Authorization formats, signing, and identity values are
unchanged.

**Validation:** all 163 Worker tests pass; the 52-module graph is acyclic;
D1 migration checks, Worker build, and artifact validation pass. No provider
operation or deployment occurred.

**Independent review:** no actionable findings. Review confirmed that the
existing control-plane identity and fail-closed validation are preserved across
capability, plan, and confirmation paths.


## 2026-11-28 — A8: isolate MCP request-auth route integration tests

**Problem:** two HTTP-level OAuth authentication tests lived inside the broad
Worker integration test file and depended on its provider-oriented environment
fixture, obscuring the authentication boundary and its minimal requirements.

**Change:** moved the anonymous challenge and OAuth bearer audience/scope route
cases to `worker/mcp_request_auth.integration.test.js`. The new test file owns
a small D1 mock for only token lookup and empty run listing. Production code and
the tested assertions are unchanged.

**Validation:** focused route tests pass (2/2); all 163 Worker tests pass; the
52-module graph remains acyclic. `worker/index.test.js` shrank by 48 lines to
2,636 lines. No provider operation or deployment occurred.

**Review:** test-only extraction; old and new assertions were compared and
focused plus full suites pass.


## 2026-11-28 — A9: enforce the shared Python provider runtime boundary

**Problem:** Gateway retains five historical import paths for provider
adapters whose implementation is owned by the Sites Modal runtime. Without a
direct identity check, a later edit could accidentally restore a second
implementation behind a compatibility module.

**Change:** added a parameterized test proving each Gateway import resolves to
the exact corresponding `gpu_gateway._provider_runtime` module. The provider
runtime CI workflow now runs the contract. The Gateway and worker images both
copy the Sites-owned runtime; existing registry, worker, inventory, and tests
remain valid callers for the compatibility imports.

**Validation:** the full offline provider-runtime CI test selection, including
the five alias assertions, passes locally. Sites remains at 163 passing Worker
tests and 52 acyclic runtime modules. No provider operation or deployment
occurred.

**Decision:** retain the import facades while their in-repository callers
remain. Removing the legacy Gateway service is a separate unresolved decision
under A4 and is not justified by duplicate provider implementations.


## 2026-11-28 — A8: isolate owner-scoped experiment read-model routes

**Problem:** seven HTTP integration cases for owner isolation, run-list
projection, provider provenance, delegated history, terminal cleanup state,
pagination, and historical result provenance were embedded in the broad
`index.test.js` fixture.

**Change:** moved the cases into
`worker/experiment_read_models.integration.test.js` with a small owner allowlist
and per-case D1 query result. The tested HTTP/MCP paths and assertions remain
unchanged; no general-purpose test fixture abstraction was introduced.

**Validation:** all seven focused cases pass, all 163 Worker tests pass, and
the 52-module graph remains acyclic. The entry test file is 2,435 lines, down
201 lines; the new domain integration file is 222 lines. No provider operation
or deployment occurred.

**Review:** checked assertion parity and verified each test declares the D1
rows it returns.


## 2026-11-28 — A9/A12: enforce Python core and migration-source boundaries

**Problem:** `gpu_control` is intended as a host-independent reusable library,
but no automated check prevented it from importing Gateway or the Sites-owned
provider runtime. Separately, the root D1 replay test repeated the full
migration filename catalog, so new valid migrations failed until a second
list was updated.

**Change:** added an AST architecture test that keeps the dependency direction
from Gateway to `gpu_control`, never the reverse. Replaced the duplicated D1
migration filename inventory with a check for sequential, gap-free numeric
prefixes; the migration directory is now the single source for filenames.

**Validation:** `uv run --locked pytest` passes 616 tests and five subtests
(one skipped). The Sites Worker suite remains at 163 passing tests; its module
graph and external runtime packaging checks are unchanged. No provider
operation or deployment occurred.

**Review:** checked current import direction and replayed the complete ordered
migration set against in-memory SQLite.


## 2026-11-28 — A13: exercise external MCP OAuth over Worker HTTP

**Problem:** OAuth protocol functions had focused unit coverage, but no test
followed a remote client through the Worker's published discovery and client
registration routes. Route wiring or HTTP media-type checks could fail while
the protocol module tests still passed.

**Change:** added an HTTP integration case that reads protected-resource and
authorization-server metadata, registers a public DCR client, opens its
owner-consent page with PKCE, and verifies that the token endpoint rejects an
Authorization bearer header. Existing OAuth module tests continue to cover
GitHub subject binding, code exchange, audience, scope, expiry, refresh
rotation/replay, and revocation.

**Validation:** all 159 Worker tests pass; the graph is acyclic across 50
runtime modules; D1 migration, Worker build and artifact validation pass. This
is local source evidence only. No external client, provider, or deployed Site
was contacted.


## 2026-11-28 — A6: isolate MAP-specific plan construction

**Problem:** `training_plan.js` still combined owner-selected Modal planning,
MAP-44M's fixed workload/image/account-evidence rules, and the shared plan
record lifecycle. That made a second compute provider harder to add without
mixing its runtime policy into MAP's reviewed exception.

**Change:** moved MAP-44M-specific execution-spec selection, fixed runtime and
cost validation, image/source pin checks, quote calculation, and Modal account
evidence checks into `worker/map_training_plan.js`. The existing
`previewTrainingPlan` function remains the routing boundary; saved plan shape,
authorization, submit, status, cancellation, and public tool contracts are
unchanged. This is a source organization change, not Colab support.

**Validation:** Sites `npm test` passes all 166 tests, including the existing
owner-scoped training registration/prepare/submit contract; the Worker graph is
acyclic across 55 modules and the generated workload registry is current.
`git diff --check` passes. No provider call, experiment, or deployment occurred.

**Next:** keep shared plan/run coordination separate from provider-owned
admission and accounting. Colab remains unavailable until its quota/cost,
egress, idempotent operation recovery, artifact, and owned-session cleanup
contracts are resolved and implemented.

**Remote state:** source batch `bcb5cfac24c94c030f4ef7a1fec4ca746aac2587` was
pushed to PR #70. GitHub reports the PR open and mergeable, review required,
and all seven exact-head checks queued. No merge or deployment is established.


## 2026-11-28 — A7: isolate the atomic training dispatch claim

**Problem:** `training_plan.js` embedded the transactional D1 claim that
consumes exact owner authorization, reserves the Modal monthly ceiling, blocks
parallel unfinished runs, and prevents duplicate dispatch. This atomic
boundary was difficult to inspect separately from the submit orchestrator.

**Change:** moved the SQL claim and its reservation binding into
`worker/training_dispatch_claim.js`. Migrated the only direct test caller to
the new owner module; production orchestration imports the same function. No
public plan, authorization, or run schema changed.

**Validation:** Sites `npm test` passes all 166 tests; the D1-backed training
registration/dispatch integration case passes; the Worker graph is acyclic
across 56 modules and the workload registry is current. `git diff --check`
passes. No external provider operation occurred.

**Remote state:** code batch `70e0f0d122e640ad76f7383b1b320264987cce48` was
pushed to PR #70. GitHub reports the PR open and mergeable, review required,
and all seven exact-head checks queued. The architecture map now records this
code snapshot; no merge or deployment is established.


## 2026-11-28 — A6: bind Colab disclosure to verified provider evidence

**Finding:** Google's documented Colab API `get_subscription` returns only
`FREE`, `PRO`, or `PRO_PLUS`, not the compute-unit balance. Google's usage FAQ
states that remote control, notebook-UI bypass, and distributed workers are
restricted on managed runtimes in the free tier or without a positive unit
balance. Colab runtime egress is not restricted by the Sites Worker. A
capabilities result showing an eligible runtime therefore does not prove
positive units, a dollar ceiling, or network isolation.

**Change:** updated the Colab ADR, provider specification and backlog to make
the exact-plan positive-unit attestation, fresh eligibility recheck,
`cost_unknown`, no automatic top-up, unrestricted egress, secret/data exclusion,
and explicit run-owned runtime deletion part of the provider's release gates.
The read-only `colab_capabilities` response now exposes these limits to agents.
Google account email in owner-facing capability/status responses is redacted;
the OAuth callback still shows the full address only to the browser owner for
identity confirmation.

**Validation:** Sites `npm test` passes all 166 tests; the capability test
asserts quota and egress disclosures, no full email, and no runtime proxy
credential leakage. The Worker graph remains acyclic across 56 modules and
the registry is current. `git diff --check` passes. No Colab runtime, provider
request, credential, or deployment was created.

**Decision still required:** unrestricted runtime egress and unknown Google
spend are inherent to this provider route. Colab admission remains closed until
the owner accepts those disclosed boundaries. Other independent architecture
work continues.

**Remote state:** code batch `c374df4b5d1ab7b6b76682bc33b3b57949db244c` was
pushed to PR #70. GitHub reports the PR open and mergeable, review required,
and all seven exact-head checks queued. This is a local source capability and
policy improvement only; Colab execution remains disabled and no Site was
deployed.


## 2026-11-28 — A7: isolate saved training-plan state and cleanup projection

**Problem:** `training_plan.js` combined provider-neutral preview/prepare/submit
coordination with persisted status, readiness, cancellation, cleanup receipt
projection, and construction of the canonical authorization URL. These state
read operations are useful independently of the provider-specific submit path.

**Change:** moved saved-plan state/readiness/cancellation and cleanup receipt
handling into `worker/training_plan_state.js`; centralized the authorization
URL in `training_authorization.js`. The existing tool handlers and D1-backed
integration test now call the canonical modules. The public MCP tools, plan
shape, SQL schema, and authorization semantics are unchanged.

**Validation:** `npm test` passes all 166 Sites tests, including the D1-backed
registration/submit/cleanup test; the Worker graph is acyclic across 57
runtime modules and the generated workload registry is current. `git diff
--check` passes. The focused registration test passes. No provider request,
experiment, credential, configuration change, or deployment occurred.

**Remote state before this batch:** PR #70 was open and mergeable, all seven
checks had completed successfully at `c13c962`, and review remained required.
The local refactor is committed as `68a69be`; exact-head CI and review must be
refreshed after push. This does not establish merge, deployment, or Colab
execution support.

**Agent usability correction:** `docs/CHATGPT_SETUP.md` now distinguishes the
legacy MAP-44M Site confirmation from the owner-selected route's native
ChatGPT MCP write confirmation. External MCP clients must use their native
confirmation policy when available; OAuth authentication does not authorize
spending. This removes instructions that could send owner-selected users
through a redundant browser step while preserving the legacy contract.


## 2026-11-28 — A10: make Python fingerprint encoding authoritative

**Problem:** core Python value objects independently implemented the same
sorted compact JSON encoding and `sha256:` digest format. A serialization tweak
could silently make plan, capability, workload, lifecycle, and result identity
drift between types.

**Change:** introduced `src/gpu_control/canonical_json.py` and migrated the
approved plan, provider capability, workload spec, submission receipt, job
observation, result manifest, and provider result capture. The shared helper
rejects non-finite JSON numbers. Added behavioral vectors and an AST
architecture contract to prevent these model methods from reintroducing direct
serializer/hash implementations. Public JSON shapes and digest bytes for valid
existing values remain unchanged.

**Validation:** the full Python suite passes (one existing skip); focused
canonical serialization, plan, lifecycle, capability, workload, result, and
provider-finalization tests pass. `git diff --check` passes. No provider or
deployment operation occurred.

**Independent review:** the read-only security review found no actionable
issues. It confirmed the existing sorted compact ASCII representation is
preserved for validated model values and authorization/budget decisions are
unchanged.

**Limit:** the Sites Worker has its own runtime-local serializer. Persisted
cross-runtime contract fixtures still need a separate audit; this change
centralizes Python behavior only.


## 2026-11-28 — A7: isolate MCP tool-to-domain dispatch

**Problem:** `worker/index.js` mixed HTTP/MCP protocol composition and identity
checks with provider/workload dispatch across GitHub, Colab, training, Modal,
RunPod, Kaggle and Hugging Face routes. The entrypoint also retained unused
provider/workload constants and imports.

**Change:** moved the authenticated tool routing into
`worker/mcp_tool_dispatch.js`. The HTTP entrypoint still validates MCP
metadata, scopes and the authenticated principal, then passes the normalized
call and a small set of run-specific callbacks. Removed unused provider and
workload imports/constants. Tool names, argument schemas, owner checks,
provider gates, public result envelopes and route behavior remain unchanged.

**Validation:** Sites `npm test` passes all 166 tests; static Worker packaging
and dependency checks pass with an acyclic graph of 58 runtime modules. The
generated workload registry is current and both edited modules pass `node
--check`. `git diff --check` passes. No provider request, experiment, or
deployment occurred.

**Independent review:** read-only security review found no actionable issues.
It confirmed owner authentication and scope/schema validation remain before
dispatch, and that provider admission, budget gates, and callback wiring were
not weakened or moved into caller-controlled authority.

**Source snapshot:** code batch `c5c8fe5` reduces `worker/index.js` from 816 to
693 lines and puts provider/workload dispatch behind a 122-line module. This is
an ownership boundary improvement, not proof of deployment or live provider
availability.


## 2026-11-28 — A7: isolate external MCP OAuth HTTP routes

**Problem:** `worker/index.js` composed the OAuth discovery endpoints and
public-client registration, consent, token, and revocation handlers alongside
general MCP transport routing. That made the authentication entry point for
non-ChatGPT MCP clients harder to inspect and change independently.

**Change:** moved the OAuth HTTP contracts into
`worker/mcp_oauth_routes.js`. The module delegates OAuth protocol/state rules
to `mcp_oauth.js` and reuses the shared bounded body parsers and HTML renderer.
The Worker entrypoint now performs route composition only. Invalid consent
submissions also clear the one-time CSRF cookie; previously the call passed
cookie headers to a three-argument HTML helper, so the header was silently
discarded.

**Validation:** `node --check` passes for the changed modules; the focused MCP
OAuth suite passes all five tests, including the CSRF-cookie cleanup case. The
full Sites suite passes all 167 tests and the Worker graph is acyclic across
60 runtime modules. `git diff --check` passes. Independent read-only security
review found no actionable findings and confirmed endpoint, size/media-type,
response-header, consent, token, and revocation contracts. No provider call,
experiment, live OAuth flow, deployment, or admission change occurred.


## 2026-11-28 — A7: isolate shared GitHub OAuth owner-proof routes

**Problem:** `worker/index.js` owned GitHub App installation setup and one
callback that handled two OAuth purposes: linking the GitHub installation to
the Sites owner, and proving the same owner for an external MCP client. The
persisted OAuth state chooses which protocol completes.

**Change:** moved both routes into `worker/github_oauth_routes.js`. It
dispatches to the existing GitHub App connection or MCP OAuth domain functions
after verifying the persisted flow type and its matching PKCE cookie. This
keeps the shared GitHub identity proof together without putting GitHub state
rules into the general MCP dispatcher.

**Validation:** focused route tests cover the setup method restriction and
invalid callback state/cookie clearing. All 169 Sites tests pass; the Worker
graph is acyclic across 61 runtime modules; `git diff --check` passes.
Independent read-only security review found no actionable issues and confirmed
separate PKCE cookies, persisted-state classification, callback validation,
escaping, and route placement before `/mcp` authentication. No GitHub account,
credential, provider, run, deployment, or admission state was changed.


## 2026-11-28 — A7: isolate Google Colab OAuth HTTP routes

**Problem:** `worker/index.js` still owned the Colab setup and OAuth callback
handlers, including provider-specific PKCE cookie processing and callback
validation. This mixed an external provider's connection protocol with the
generic Sites HTTP/MCP composition root.

**Change:** moved those handlers into
`worker/google_colab_oauth_routes.js`. The composition root injects its shared
HTML renderer and escaping helper. Existing routes, response messages, cookie
attributes, callback URL validation, state/code checks, and failure behavior
are preserved. This is an internal boundary change; Colab execution remains
unimplemented.

**Validation:** `node --check` passes for both changed Worker modules;
`npm test` passes all 166 Sites tests, and the Worker graph is acyclic across
59 runtime modules. `git diff --check` passes. Independent read-only security
review found no actionable issues for cookie handling, PKCE/state/code checks,
callback matching, escaping, response headers, or failure paths. No provider
request, experiment, account connection, credential operation, deployment, or
admission change occurred.


## 2026-11-28 — A7: centralize bounded HTTP request-body reading

**Problem:** JSON and URL-encoded form readers duplicated the same bounded
stream loop, UTF-8 decoding, and reader cleanup. Their error codes and default
limits differ by format, but the byte-reading behavior has one authority.

**Change:** moved bounded byte collection and strict UTF-8 decoding into
`worker/http_request_body.js`. JSON and form parsers keep their existing
format-specific size and empty-body errors. MCP OAuth routes import the shared
parsers directly instead of accepting body-reader callbacks from the Worker
composition root.

**Validation:** the focused body-reader suite passes all four tests, including
declared and streamed limits, stream cancellation, format decoding, and strict
UTF-8. The full Sites suite passes all 182 tests; the Worker graph is acyclic
across 65 runtime modules; `git diff --check` passes. Independent read-only
security review found no actionable issues. No provider, run, account,
deployment, admission, or credential state was changed.


## 2026-11-28 — A7: isolate ChatGPT browser authorization routes

**Problem:** `worker/index.js` still contained the browser confirmation
surface for both fixed CPU plans and owner-selected GPU plans. Authentication,
exact plan rendering, challenge issuance, Origin/form checks, and one-use D1
consumption formed one coherent HTTP boundary but were mixed with MCP route
composition.

**Change:** moved the complete `/authorize` and `/authorize-training` flow to
`worker/training_authorization_routes.js`. The composition root supplies the
shared renderer, escaping helper, public origin, and canonical authorization
URL builder. Existing route registration and user-visible contracts remain
unchanged.

**Validation:** full Sites suite passes all 182 tests, including exact owner
binding, sign-in return path, HTML escaping, cross-site/wrong-origin rejection,
duplicate form rejection, single-use challenge consumption, and owner-scoped
training authorization. The Worker graph is acyclic across 66 runtime
modules; `git diff --check` passes. Independent read-only security review
found no actionable issue with owner checks, exact plan binding, control-plane
checks, one-use challenges, POST validation, or HTML protections. No live
provider or deployment operation occurred.

The architecture checker also rejects browser confirmation challenge SQL
outside `worker/training_authorization_routes.js`, preserving that security
boundary as an automated invariant.


## 2026-11-28 — PR #70 exact-head CI refresh

**Source:** the code head at that CI run was `842e30d`; `ddaba89` only
refreshed the architecture snapshot. PR #70 remains open and mergeable.

**Hosted CI:** all seven exact-head checks passed on `ddaba89`: Python 3.11,
3.12, 3.13, Gateway, Sites Worker and D1 contract, Project bridge tests, and
Trusted reference container. This is source/CI evidence only; it does not
establish merge, deployment, external MCP handshake, provider readiness, or a
live experiment.


## 2026-11-28 — A8: isolate ChatGPT authorization route integration test

**Problem:** the exact-plan browser authorization integration case was embedded
in the 2,435-line general Worker suite and depended on its provider-heavy
environment builder, despite having a self-contained D1 behavior fixture.

**Change:** moved the existing case to
`worker/training_authorization_routes.integration.test.js` and replaced the
generic environment dependency with the test's own minimal owner configuration
and D1 fake. Assertions and HTTP route coverage are unchanged.

**Validation:** the focused route integration test passes; the full Sites suite
still passes all 182 tests and the Worker graph remains acyclic across 66
runtime modules. `index.test.js` is now 2,317 lines. No production code,
provider, account, or deployment state changed.


## 2026-11-28 — A8: isolate Modal health-route integration tests

**Problem:** Modal health authorization, credential destination, redirect,
cooldown, result persistence and no-Sandbox guarantees were mixed into the
general Worker integration suite and used its broad environment builder.

**Change:** moved the nine existing health-route integration cases to
`worker/provider_health_diagnostic.integration.test.js`. The new fixture owns
only the plan authorization, workspace cooldown and per-plan result rows that
these cases exercise. The separate status-polling case stays with run lifecycle
coverage.

**Validation:** all nine focused cases pass and the complete Sites suite passes
all 182 tests; the Worker graph remains acyclic across 66 runtime modules.
`index.test.js` is now 2,065 lines. The tests preserve the no-provider-call
checks for unauthorized, unconfigured, admission-closed, redirected and
budget-store-failure paths. No real provider request, account change,
deployment or execution occurred.


## 2026-11-28 — A8: isolate local cancellation route integration tests

**Problem:** four owner-scoped cancellation/status integration cases were
embedded in the broad Worker test and reused its general environment builder.

**Change:** moved queued cancellation, cooperative running cancellation,
cross-owner denial, and terminal-run next-action coverage to
`worker/local_run_cancellation.integration.test.js`. The new fixture models
only run ownership/state transitions and needs no Runner or provider.

**Validation:** all four focused cases pass and all 182 Sites tests pass.
`index.test.js` is now 1,978 lines. No production contract, provider state,
deployment, or experiment behavior changed.


## 2026-11-28 — A8: isolate artifact retrieval route integration test

**Problem:** the owner-bound chunk retrieval case combined D1 lookup, artifact
storage metadata and checksum verification inside the broad Worker suite.

**Change:** moved the existing case to
`worker/run_artifacts.integration.test.js`. Its fixture now includes only the
allowlisted owners, one persisted run row, and the bounded R2 object behavior.

**Validation:** the focused artifact-route test passes and the complete Sites
suite passes all 182 tests. `index.test.js` is now 1,918 lines. Owner denial,
chunk boundaries, immutable metadata and tamper detection assertions are
preserved. No provider, deployment, or experiment action occurred.

## 2026-11-28 — A7/A12: centralize bounded external response reads

**Baseline:** exact source head `996cd4b4d1d0c00c3b4956a28b9a727144acc271`
was open on PR #70 and all seven hosted checks had passed. Repository mode
remains `parked`; no provider, account, production, or admission operation was
performed.

**Change:** added `worker/http_response_body.js` as the only bounded external
response byte reader. Migrated GitHub App, Google OAuth, Colab MCP, training
source/manifest, Modal, RunPod and signed adapter responses. Caller-specific
HTTP status mapping, JSON/text decoding, missing-body behavior, public error
codes, and RunPod abort mapping remain at each provider/domain boundary. Added
direct cases for chunking, declared and streamed limits, optional empty bodies,
stream cancellation and abort. The architecture checker now rejects other raw
response-stream readers.

**Local validation:** `npm test` passes all 186 Sites Worker tests; the graph is
acyclic across 67 runtime modules; generated registry validation and the
architecture guard pass. `git diff --check` passes. The change is committed as
`fec62dd1e1578145bb0b0e904150382f8ad09058` and pushed to PR #70.

**Hosted validation:** GitHub reports all seven exact-head checks successful
for `fec62dd`: Python 3.11/3.12/3.13, Sites Worker and D1 contract, trusted
reference container, Gateway provider-runtime, and Project bridge. No
production deployment, D1 migration, provider setting, credential, admission
flag or experiment changed.

## 2026-11-28 — A4: remove the retired Gateway comment bridge

**Finding:** `gateway/COMMENT_BRIDGE.md` already declared the comment-to-Gateway
workflow retired, its policy disabled, and its CLI/routes retained only as
historical reference. The active Project Checks implementation is separately
owned by `project_control/runner.py` and
`.github/workflows/project-checks-ci.yml`; the legacy bridge was not invoked by
that workflow or the current Gateway provider-runtime CI.

**Change:** removed the unused legacy bridge policy, CLI, FastAPI route module,
submission helper, and two bridge-specific test files (1,111 lines). The local
Gateway compatibility app no longer installs the retired routes. Kept the
independent Project Checks implementation, Sites control plane, provider-runtime
compatibility imports, legacy service, and dated historical records. Updated
Gateway and architecture documentation to identify the active owners.

**Local validation:** root `uv run pytest` passes 619 tests, one skipped, and
five subtests. `git diff --check` passes, and the remaining active Gateway,
`project_control`, and architecture sources contain no imports or paths to the
removed bridge. The change is committed and pushed as
`98db55a111f2a945bce295ea6cc51743d18b2cdd`.

**Hosted validation:** all seven exact-head PR checks pass: Python 3.11/3.12/3.13,
Sites Worker and D1 contract, trusted reference container, Gateway
provider-runtime, and Project bridge. No provider, deployment, D1 migration,
credential, or admission setting changed.

**Remaining A4:** the old FastAPI/PostgreSQL Gateway and deployment templates
remain a local compatibility service. This checkout cannot establish whether
an external operator still uses them; continue with source-level caller and
package-boundary work before deciding their retirement.

## 2026-11-28 — A4: reconcile current Gateway status documentation

**Finding:** the architecture map incorrectly claimed `gateway/README.md` and
ChatGPT setup docs disagreed about Gateway status. The current sources agree:
the FastAPI/PostgreSQL service is local-compatibility code and not a production
dependency. The map now states that consistently and preserves the separate
A4 question about unknown external use. No runtime code or deployment behavior
changed.

## 2026-11-28 — A6: bind Colab runtime deletion to the owned runtime identity

**Finding:** the Colab integration contract requires deleting a runtime created
for one exact run after verified output retrieval, but the fixed hosted-MCP
client rejected `delete_runtime` entirely. Google documents this tool as the
operation that removes the runtime, files, sessions, and state; deleting only a
session leaves the allocated runtime running.

**Change:** the internal Colab MCP client now admits `delete_runtime` only when
the requested runtime name exactly matches an expected run-owned runtime name
supplied by its trusted caller. The call still rejects missing ownership
context, a different runtime, malformed names, or extra arguments. Added
contract and client tests for those cases. No public Sites tool calls this
operation yet; this change enables a future shared-lifecycle adapter without
making arbitrary or owner-existing runtime deletion available.

**Validation:** focused Colab MCP client/contract tests pass (6). No Colab
runtime was created or deleted, no credentials or admission settings changed,
and Colab execution remains unavailable until the persisted shared lifecycle
is implemented.

## 2026-11-28 — A12: include re-exports in the Worker dependency graph

**Finding:** the Worker package graph recognized static imports but omitted
static ES module re-exports. A future module split could therefore hide a
dependency edge from cycle checks and packaging reachability.

**Change:** named and wildcard static re-exports now contribute dependency
edges. Added graph fixtures for both forms and malformed semicolonless syntax;
`npm test` runs these script tests before the architecture, registry, and
Worker checks. Refreshed the repository architecture snapshot from the prior
`129f002` head to current PR head `ad4af125d54b202267998b489de4c1f12c505768`.

**Validation:** local Sites checks pass: 2 graph tests, 187 Worker tests,
acyclic graph across 67 modules, generated registry check, and build copying
all 67 reachable runtime modules. Exact-head hosted CI reports all seven
checks successful. No provider execution or deployment occurred.

## 2026-11-28 — A12: enforce append-only D1 migration history

**Finding:** D1 migration replay and sequence checks proved the current files
could build a schema, but did not prevent a change from editing or deleting an
already deployed migration.

**Change:** the Sites CI job now compares migration files with the event's
base revision and rejects edits, deletions, renames, and newly inserted
versions. New tail migrations remain allowed. The job fetches full history so
the comparison is available for pull requests, pushes, and merge-queue runs.
Five isolated Git-repository tests cover valid append, edit, delete, rename,
and insertion cases.

**Local validation:** all five focused Python tests pass; the guard sees 22
base migrations and 15 branch additions against `origin/main`. The full Python
suite passes 624 tests, one skipped and five subtests; the Sites suite passes
(2 graph and 187 Worker tests), and the Sites build copies all 67 reachable
Worker modules. The workflow YAML parses, and all seven exact-head CI checks
pass on `2adfab9c38bcf1ecdef3ec9901d5ab25f4c9e7b3`. No migration was added or
edited by this change.

## 2026-11-28 — A12: make migration artifact verification source-driven

**Finding:** `validate-artifact.mjs` had a long hand-maintained list of old
migration filenames and SQL regexes that stopped at migration 0028. That list
duplicated schema semantics and failed to establish that the latest migrations
were actually copied into the hosted artifact.

**Change:** artifact validation now compares the source and packaged migration
filename sets and exact bytes. Migration replay tests own schema semantics;
they now exercise cancellation and provider limits, authorization expiry,
health-check scope, active lease requirements, and the Modal budget transition.
The legacy budget fixture checks both the old route-specific policy before
unification and the shared policy afterward. The migration test fixture now
inserts named columns instead of relying on the table's evolving column order.

**Validation:** full Python suite passes 624 tests, one skipped, and five
subtests. Sites build, artifact validation, populated migration replay,
dependency graph checks, generated registry check, and all 187 Worker tests
pass locally. The package validator also confirms the deployed hosting
manifest exactly matches `.openai/hosting.json`; seven exact-head checks pass
on `9ae223dea50f14748b8d627e73e224bfbe4edb78`.

## 2026-11-28 — A12: apply future tail migrations in the replay fixture

**Finding:** the populated D1 replay fixture asserted that migration 0036 had
to remain the newest file. That assertion made every valid append-only
migration require an unrelated fixture edit.

**Change:** removed the latest-filename sentinel. The fixture still applies the
OAuth migration at its explicit semantic checkpoint, then applies every later
append-only migration automatically so future schema changes remain covered by
the populated forward replay.

**Validation:** `python3 sites/gpu-control-sites/scripts/test_migrations.py`
passes against all 36 migrations, and `git diff --check` passes. This changes
only the local replay harness; no migration or live database was touched.

## 2026-11-28 — A12: use the Worker graph as the artifact inventory

**Finding:** `validate-artifact.mjs` listed selected Worker modules by name,
duplicating the dependency graph that the build already uses to reject
unreachable modules and copy every reachable module.

**Change:** removed the hand-maintained module list. Artifact verification
still imports the packaged entrypoint, compares the packaged hosting manifest
with its source, and checks the exact source/artifact migration inventory and
bytes. The dependency graph remains the single owner of Worker module
reachability and packaging.

**Validation:** Sites build, artifact validation, and `npm test` pass (2 graph
tests, 187 Worker tests, acyclic graph across 67 modules, current generated
registry). No runtime, deployment, provider, or credential behavior changed.

## 2026-11-28 — Refresh architecture snapshot after source batches

The map now points to `18311137da1a0801bff863971960585de699f418` and records
the local Worker graph and test measurements. All seven exact-head CI checks
passed for that source head. PR #70 remains open, unmerged, and in parked
repository mode.

## 2026-11-28 — A13: colocate MCP UX contract checks with the contract

**Finding:** the large Worker integration fixture exercised tool schemas,
descriptions, and operation annotations through the HTTP dispatcher. Those
assertions describe `mcp_tool_contract.js`, while transport identity and HTTP
behavior already have dedicated integration tests.

**Change:** moved the client-neutral guidance and read/write annotation
assertions into `mcp_tool_contract.test.js`, which now tests the schema and
annotations directly from their owner module. Removed the duplicate dispatcher
round trip from `index.test.js`; transport authorization coverage is unchanged.

**Validation:** focused contract tests pass (2); the full Sites suite passes
(187 Worker tests, 2 graph tests), and the graph remains acyclic across 67
modules. No public MCP schema, annotation, or runtime behavior changed.

The repository map now points at `bcefd695ef1c20e0c4da3defc52aebd02e5604c2`,
records the reduced `index.test.js` size (1,867 lines), and confirms all seven
exact-head CI checks succeeded. The new contract assertions keep the complete
Worker suite at 187 tests.

## 2026-11-28 — A6: specify Colab long-call recovery against provider limits

**Finding:** the Colab MCP client currently times out every call after 30
seconds, while Google's execution API may continue running after its 600-second
response deadline. Reusing an execution ID reattaches only while its result is
pending; after the result is returned, reusing that ID executes the code again.
Cloudflare HTTP Workers also cancel outstanding work when the client
disconnects, with only a short `waitUntil` extension.

**Change:** documented distinct durable identities and state transitions for
runtime creation, code execution, result persistence, and deletion. The
architecture gate now forbids depending on one long MCP request or an
in-memory promise and requires status recovery to reattach to the same pending
execution before Colab admission can be enabled.

**Evidence:** [Google execute_code contract](https://developers.google.com/colab/api/reference/mcp/tools_list/execute_code)
and [Cloudflare Worker limits](https://developers.cloudflare.com/workers/platform/limits/)
were reviewed on 2026-11-28. No runtime or provider call was made; no
admission, credential, budget, or deployment setting changed. The current
adapter remains read-only and the execution lifecycle is unimplemented.

## 2026-11-28 — A12: make architecture decision identifiers unique

**Finding:** two different decisions used ADR 0007, while the architecture
index linked only one of them. References to the Modal MAP account-evidence
decision were therefore ambiguous.

**Change:** renumbered the MAP Modal account-evidence decision to ADR 0013,
added it to the architecture index, and updated the backlog and historical
progress references. The GitHub installation owner-proof decision remains ADR
0007.

**Validation:** searched the repository for the old MAP ADR reference, checked
the decision index and file numbering, and ran `git diff --check`. This is a
documentation-only change; no provider, runtime, credential, deployment, or
admission state changed.

## 2026-11-28 — A5: centralize Modal training budget decisions

**Finding:** owner capability, training prepare, submit and status each
reinterpreted the same Modal D1 budget projection. The duplicated checks could
disagree about provider policy availability, the per-run ceiling, the lane's
monthly ceiling, remaining reservation, and GPU admission.

**Change:** added `assessModalTrainingBudget` beside the authoritative D1
budget projection and migrated all four consumers. The shared result keeps
capability discovery's positive-remaining check distinct from prepare/status'
exact full-plan remaining-budget check, and submit's current admission check.
Updated the architecture map to state that custom training is Modal-only in
source today; it no longer describes this orchestrator as provider-neutral.

**Validation:** focused provider-budget tests pass (7); full Sites checks pass
(2 dependency-graph tests, acyclic graph across 67 Worker modules, current
generated registry, and 188 Worker tests). No D1 schema, provider, credential,
deployment, or admission state changed.

## 2026-11-28 — A7: split training plan work into cohesive use cases

**Finding:** `training_plan.js` combined source resolution and provider preview,
idempotent D1 plan persistence, and exact-plan authorization/dispatch in one
module. The public tool router imported all three operations through that
mixed module, so a provider-specific change pulled unrelated lifecycle code
into the same edit surface.

**Change:** moved the three operations into `training_preview.js`,
`training_prepare.js`, and `training_submit.js`; migrated the MCP router and
the submission integration tests; deleted the old module. Added an executable
architecture rule that prevents contracts from depending on use cases and
keeps use-case dependencies flowing from preview to prepare to submit.
Updated the architecture map and selected-repository design to match the
current source. Public tool schemas, arguments, authorization, D1 state, and
provider behavior are unchanged.

**Validation:** `node --check` passes for all three modules. The Worker graph
is acyclic across 69 runtime modules; the Sites suite passes 2 dependency-graph
tests, the generated-registry check, and all 188 Worker tests. No D1 migration,
provider, credential, deployment, or admission state changed.

## 2026-11-28 — A6: prioritize Colab on the shared run lifecycle

**Finding:** the current Colab surface only connects a Google account and
reads subscription/runtime eligibility. It explicitly reports
`COLAB_EXECUTION_LIFECYCLE_NOT_IMPLEMENTED`; it cannot prepare, submit, recover,
or clean up an experiment. The official `google-colab-cli` can run locally or
in a credentialed CI environment, but those calls do not use the Sites owner
ledger and cannot be launched from a Sites Worker.

**Decision:** make hosted Colab MCP the next owner-selected provider to join
the existing Sites lifecycle. Keep `google-colab-cli` as a local/CI client,
not a second server-side provider adapter. Keep ordinary PR CI offline. The
backlog now orders the work accordingly and names the hard requirements:
unknown provider quota, open egress, durable long-call recovery, and run-owned
runtime cleanup.

**Validation:** checked the current public tool descriptions and implementation
for the explicit lifecycle blocker, reviewed Google's current official CLI
commands/authentication docs, and ran `git diff --check`. This records scope
and ordering; it does not implement Colab execution or enable a provider.

## 2026-11-28 — A6: bind Colab lifecycle tools to run-owned identities

**Finding:** the provider contract validated the shape of runtime, session, and
execution identifiers, but allowed an internal caller to list sessions or
delete any syntactically valid Colab session. It also allowed `get_runtime`,
`create_session`, and `execute_code` without proving they referred to the
identities persisted for the current run. Google's API explicitly warns that
sessions may belong to user notebooks and that deleting a session interrupts
its active execution.

**Change:** `list_sessions` and `delete_session` now require the exact expected
run-owned runtime/session; `get_runtime`, `create_session`, and `execute_code`
require their exact expected runtime/session/execution identities. The
capability remains read-only and there are still no public Colab run actions.

**Validation:** focused Colab contract tests pass (2), the complete Sites suite
passes 188 Worker tests, two graph tests pass, and the runtime graph remains
acyclic across 69 modules. This establishes identifier fencing only; it does
not validate live Google calls, runtime proxy URL safety, or the full run
lifecycle.

## 2026-11-28 — A6: align bounded Colab execution request sizes

**Finding:** the MCP contract accepted `execute_code` source up to 256 KiB,
but the hosted-MCP client capped the complete serialized request at 64 KiB.
Ordinary larger training entrypoints would pass validation and then fail before
reaching Colab.

**Change:** raised the total serialized-request ceiling to 2 MiB, leaving room
for the contract's maximum source plus JSON/MCP framing and escaping. Responses
remain independently capped at 64 KiB. Added a client test that sends more than
64 KiB through the bounded transport.

**Validation:** the Sites suite passes all 188 Worker tests and two graph tests;
the architecture graph remains acyclic across 69 modules, the registry check
passes, and `git diff --check` passes. No Google runtime was created and no
provider credentials or admission settings changed.

## 2026-11-28 — A6: add the Colab operation journal schema

**Finding:** the shared delegated plan table stores provider observations as a
generic JSON response, which is unsuitable for Colab's runtime proxy URL/token
and exact long-call recovery identities. The runtime token is short-lived and
must not be persisted as ordinary provider output.

**Change:** added forward migration `0037_colab_run_operations.sql`, keyed by
the existing run ID and constrained by owner plus plan fingerprint. It stores
the stable runtime request/execution identities, bounded lifecycle state,
encrypted-connection fields, code digest, and bounded result field separately.
Migration tests verify owner/fingerprint binding, allowed state values, and
foreign-key integrity. No public Colab run operation reads or writes the table
yet; execution remains unavailable.

**Validation:** the D1 migration suite passes against the pre-existing schema;
the complete Sites suite passes 188 Worker tests and two graph tests, the
workload registry is current, and the Worker graph remains acyclic across 69
modules. No live provider call, runtime allocation, secret, admission setting,
or deployment changed.

## 2026-11-28 — A6: validate the Colab runtime proxy origin

**Finding:** Colab's runtime response includes a URL and short-lived proxy
token used together for file transfer. Accepting an arbitrary HTTPS URL would
let an invalid provider response redirect credential-bearing requests to an
attacker-controlled host.

**Change:** runtime connection URLs are restricted to the exact
`https://colab.googleusercontent.com` origin without userinfo, port, query, or
fragment. Added contract coverage for deceptive host suffixes and URL
credentials. The architecture record now requires owner-bound runtime creation
and forbids reuse/deletion of sessions or runtimes not created by that exact
run; it also documents exact-ID recovery for timeouts.

**Validation:** focused Colab MCP tests pass (6); the full Sites suite passes
188 Worker tests, two graph tests, generated registry validation, and the
acyclic import check across 69 modules. This does not enable or live-test
Colab execution.

## 2026-11-28 — A6: add owner-bound Colab operation storage

**Change:** added `google_colab_operation_store.js`. It creates a persisted
operation before runtime allocation, returns the same stable runtime request
ID on exact recovery, scopes reads and compare-and-set transitions by owner,
run and plan fingerprint, constrains state transitions, and prevents runtime
or session identity replacement. Runtime connection data can be encrypted
with AES-GCM additional authenticated data tied to that same owner/run/plan.

**Validation:** 191 Worker tests pass, including owner isolation, duplicate
transition, runtime identity replacement, request ID retry and ciphertext
substitution cases. Migration validation passes; the import graph is acyclic
across 70 modules. The storage module is not yet wired into a public Colab
submit/status route, so execution remains unavailable.

## 2026-11-28 — A6: separate Colab short and long call deadlines

**Change:** the hosted MCP client now keeps capability and ordinary lifecycle
reads at 30 seconds while allowing `create_runtime` and `execute_code` the
Google-documented 600-second call ceiling. Explicit per-call overrides remain
bounded by that ceiling; the client adds no automatic retries.

**Validation:** focused Colab contract and transport tests pass, and the full
Sites suite passes 192 Worker tests with an acyclic graph across 70 modules.
This only aligns the outbound call deadline; a disconnected request is still
not durable by itself, so public execution remains gated on status-driven
recovery using the persisted operation journal. Migration checks also reject
truncated, plaintext-sized connection blobs before any runtime token can be
persisted.

## 2026-11-28 — A6: generate a pinned Colab GPU execution payload

**Change:** added `google_colab_execution_code.js`, which generates a
deterministic runner only for a public immutable GitHub commit, a validated
experiment manifest, an eligible T4/L4 profile and a maximum 360-second run.
The generated code installs the hash-locked dependency file, checks both
`nvidia-smi` and PyTorch CUDA against the selected accelerator before running
the entrypoint, bounds output files and total output size, computes SHA-256
for declared artifacts, and writes a durable run-specific completion receipt
so a transport replay does not run completed training twice. No credential is
embedded, and private repository visibility is rejected.

**Validation:** generated Python compiles; source-contract negative cases
reject invalid source, path, profile and duration. The full Sites suite passes
194 Worker tests, migration validation passes, and the Worker import graph is
acyclic across 71 modules. This generator is not yet wired to public MCP plan,
submit, status, artifact or cancellation tools and has not run on a live Colab
GPU.

## 2026-11-28 — A6: retrieve verified Colab runtime files

**Change:** added `google_colab_runtime_files.js` to fetch one declared file
only from a matching run-owned runtime. It validates relative paths, rejects
redirects, caps the API response at 50 MiB, requires exact receipt size and
SHA-256, and never exposes the short-lived proxy token in returned data.

**Validation:** focused generated-code and runtime-file tests pass; the full
Sites suite passes 196 Worker tests, D1 migration validation passes, and the
Worker graph is acyclic across 72 modules. This does not yet persist bytes to
R2 or expose them through the shared artifact MCP tool; no live Colab runtime
was used.

## 2026-11-28 — A6: bind Colab results to the prepared execution

**Change:** added a bounded parser for one machine receipt, binding run ID,
repository, commit, selected T4/L4 GPU, declared outputs, artifact sizes and
SHA-256 values. Arbitrary stdout is not interpreted as control data. A
successful result requires CUDA evidence, exit code zero and metrics output.
The runner now requires declared metrics and checkpoint outputs and caps the
metrics file at 8 KiB.

**Validation:** focused Colab tests pass and migration checks pass. The first
exact-head CI build found that these four pre-integration modules were placed
inside the production Worker source tree without imports from its entrypoint.
They are now isolated under `colab/lifecycle/`; tests still import those
modules directly, while the Worker bundle includes only reachable production
code. This parser is not yet connected to public MCP execution tools; Colab is
not yet a usable experiment route and no live runtime was started.

## 2026-11-28 — A6: connect Colab to the shared MCP run lifecycle

**Change:** the PR #70 source candidate now routes owner-selected public Colab
plans through the shared experiment MCP contract. The D1 operation journal
persists stable runtime/session/execution identities and encrypted runtime
connection data; the shared status/result/cancel/artifact tools resume the same
run, retrieve checksum-verified outputs into private R2, and record cleanup.
Capabilities and scheduled reconciliation include Colab. The public tool
descriptions state that Colab USD cost/CU balance is unavailable, runtime
egress is unrestricted, there is no paid fallback/top-up, and only the
run-owned runtime may be deleted. Colab tools are described as client-neutral
for any compatible authenticated MCP client; direct CLI jobs remain outside
the shared ledger.

**Validation:** all 201 Sites tests passed; Worker dependency graph is acyclic
across 75 runtime modules; `npm run build`, D1 migration validation, and
`git diff --check` passed. Local mocks only; no Google runtime was allocated.
This is PR source evidence, not deployment or live provider acceptance. Open
release work includes exact-head CI, independent security review, production
OAuth/configuration and migration, a verified positive-CU owner attestation
bound to the exact submit confirmation, and one bounded GPU run with
independent GPU/artifact/cleanup verification.

## 2026-11-28 — A14: persist Colab quota attestation and refresh architecture truth

**Finding:** Colab submit required a positive-Compute-Unit attestation in the
tool call but did not persist it with the owner-bound authorization. Capability
readiness also checked the run/artifact tables without checking that the D1
attestation migration was present. Several current architecture pages still
described Colab as not integrated or described Modal as the only
owner-selected provider.

**Change:** migration `0039_colab_positive_cu_attestation.sql` adds a checked,
false-by-default attestation column to the exact delegated authorization.
Colab submit persists `true` only for an exact confirmed call and rejects old
records without the attestation before runtime creation. Colab capability
readiness now requires the migration column. Regression coverage verifies
default-closed prepare, missing-attestation submit and legacy-row migration.
The architecture index, ADR, provider map, selected-repository guide, chat
operations, backlog, status and release matrix now distinguish the shared
hosted-MCP Colab route from standalone CLI/local-MCP jobs and deployed provider
state.

**Validation:** 203 Sites tests pass; the Worker graph is acyclic across 76
runtime modules; build and D1 forward migration replay pass; `git diff --check`
passes. Code batch is commit `89dc396`. This is source evidence only. PR #70
remains unmerged, hosted migration/configuration and live Colab acceptance are
unverified, and the official diff scanner did not initialize on this linked
worktree. The scanner's failure is not a security review result.

## 2026-11-28 — A3: distinguish the product ledger from provider recovery records

**Finding:** ADR 0002 described the owner-selected Modal journal boundary as if
it covered all routes. Current source has distinct coordination records for
RunPod account-scoped dispatch, Colab runtime operations, the fixed Modal GPU
lease, and custom-training Sandbox recovery. Their transitions and recovery
identities are provider-specific; merging them into one state machine would
hide rather than remove those differences.

**Change:** updated ADR 0002, the repository state-ownership map, and A3's
backlog evidence to name each record and keep the Sites D1 run ledger separate
from provider coordination and provider observations. The ADR now marks
cross-route failure/retention conformance as open instead of implying a
completed universal contract.

**Validation:** checked each named table and operation store against the
migrations and current Worker modules; Markdown links resolve and
`git diff --check` passes. This documentation-only batch changes no runtime behavior,
provider settings, or admission state. Route-by-route response-loss, terminal,
cleanup, and record-loss acceptance remains open.

## 2026-11-28 — A0: synchronize source and release evidence after CI

**Finding:** after commit `2842bd9`, the source, local validation, and all seven
exact-head GitHub checks were current, but STATUS, the release matrix, and the
repository map still named commit `89dc396`, 203 tests, and pending CI. This
made the documented release state contradict the authoritative branch and CI.

**Change:** refreshed the source SHA, 204-test count, seven-check result, and
Colab lifecycle evidence in STATUS, the release matrix, repository map, Colab
provider guide, ADR 0011, and the prioritized backlog. Explicitly preserved
the separate unverified boundaries: deployment and D1 migration application,
independent security review, and live Colab GPU acceptance.

**Validation:** compared the documented SHA with the local and remote branch
head and GitHub PR #70; compared the CI statement with all seven exact-head
check results; checked for stale `89dc396`/203-test/pending-CI claims in active
architecture and release summaries. Documentation-only update; no provider,
deployment, admission, or runtime state changed.

## 2026-11-28 — A1: distinguish Colab source support from production support

**Finding:** `sites-four-provider-control-plane.md` still labeled Colab as a
planned, unavailable target and described lifecycle implementation as work
that had not happened. Its route row and activation gate contradicted the
current PR #70 source and the Colab provider specification. This blurred the
difference between implemented source, deployed capability and live provider
acceptance.

**Change:** updated the provider control-plane record to identify Colab as an
owner-selected route implemented in PR #70 source, while keeping deployment,
OAuth configuration, migration, security review and live GPU acceptance as
separate release gates. Clarified that the four-provider count belongs to the
last verified production Site and that direct Google MCP calls remain outside
the shared Sites ledger.

**Validation:** cross-checked the route and lifecycle claims against the
current Colab provider guide, PR #70 source and release matrix. `git diff --check`
passes. No runtime code, provider configuration, admission or live execution
changed.

## 2026-11-28 — A3: validate Colab deletion receipts before cleanup finalization

**Finding:** the lifecycle treated any object returned by `delete_runtime` as
proof of cleanup. Google's MCP method returns an empty protobuf message on
success; an object such as `{ "deleted": false }` is outside that response
contract and cannot establish that the runtime was removed. The cleanup retry
path also had no end-to-end regression case.

**Change:** added one validator for the empty successful deletion response and
made terminal finalization require that exact shape. Extended the Colab
lifecycle integration test to apply both migrations `0037` and `0038`, lose the
first runtime-create response, return an invalid non-empty deletion response,
and then return an empty success on retry. The test verifies cleanup remains
pending between calls, the same runtime request is reused, and execution is
not repeated. Updated the source status, provider contract, and A3 task record.

**Validation:** all 205 Sites tests pass; the Worker graph remains acyclic
across 76 runtime modules; build and D1 forward migration replay pass; the
focused Colab tests pass; all seven exact-head GitHub Actions checks pass on
`e391116`. No Colab runtime, provider setting, OAuth credential, or admission
was used or changed. This fake-provider test does not prove Google's live
deletion behavior or other providers' terminal-state conformance.

## 2026-11-28 — A3: apply the Colab cleanup contract to cancellation

**Finding:** `advanceGoogleColabRun` validated the empty deletion receipt, but
`experiment_cancel` called the same provider method and finalized the D1 plan
and operation journal without validating its response. The same malformed
`{ "deleted": false }` response could therefore still produce false cleanup
confirmation on explicit cancellation.

**Change:** reused the shared `validGoogleColabRuntimeDeletion` contract in the
cancel path. Extended the lifecycle integration case with a second submitted
run whose runtime is discovered during cancellation: an invalid delete
response leaves the operation in `cleanup_pending`; a later empty success
response records cancellation and terminal cleanup on that same run.

**Validation:** all 205 Sites tests pass; build and D1 forward migration replay
pass; the Worker graph remains acyclic across 76 modules; all seven exact-head
GitHub Actions checks pass on code commit `fc8931a`. No live provider or
account state changed. The fake Colab endpoint does not establish live Google
behavior.

## 2026-11-28 — A3: exercise Colab lifecycle recovery after response loss

**Finding:** Colab had unit coverage for its operation journal and MCP protocol,
but no integration test composed the real lifecycle with persisted operation
state. The most important boundary is recovery when Google creates a runtime
but the response is lost before Sites can persist its runtime identity.

**Change:** added
`sites/gpu-control-sites/worker/google_colab_lifecycle.integration.test.js`.
It applies migration `0037` to in-memory SQLite, invokes the real Colab run
lifecycle, drops the first mocked `create_runtime` response after provider-side
creation, and verifies replay uses the same persisted request ID and resolves
to one mocked runtime. It then verifies a failed execution receipt, deletion
of the run-owned runtime, and terminal journal state.

**Validation:** the focused integration test passes. The full Sites suite
passes (204 tests), including the Worker architecture check and workload
registry check. This does not establish Google's live create-runtime
idempotency behavior, provider terminal-state mismatch handling, durable
journal-loss recovery, or real Colab GPU acceptance; those A3/A6 release gaps
remain open. No live provider runtime or provider setting was touched.

## 2026-11-28 — A3: fail closed when the Colab operation journal is missing

**Finding:** when D1 retained a submitted Colab plan but the corresponding
`google_colab_run_operations` row was missing, status could report the plan as
prepared. That hid uncertainty about provider allocation and could encourage
an agent to submit again. Cancellation also lacked a stable missing-record
outcome.

**Change:** status, cancellation, and repeated submit now return the same
owner-bound `uncertain` result with provider allocation and cleanup unknown.
They do not call Colab or recreate a journal for a submitted plan. A genuinely
prepared plan with no submit attempt retains its pre-run behavior. This is a
fail-closed recovery boundary, not reconstruction: provider evidence lost with
the journal still requires manual reconciliation.

**Validation:** the SQLite-backed lifecycle integration test covers all three
entry points and asserts that the fake Colab endpoint receives no request.
All 205 Sites tests, the 76-module acyclic architecture check, build, D1
forward-migration replay, and `git diff --check` pass. Exact-head CI passed all
seven checks at PR tip `644f507`. Code is in `31bc183`; the latest tip contains
documentation updates only. No live provider/runtime or credential was used.

## 2026-11-28 — A3: preserve cancellation intent through ambiguous RunPod submit

**Finding:** while a RunPod submit response was uncertain and its receipt was
not yet recoverable, `experiment_cancel` returned success even though the run
remained active. The cancellation intent was not durable, so a later status
poll that recovered the provider job could continue without cancelling it.

**Change:** RunPod cancellation now persists `cancel_requested` on the
owner-bound run. Synchronization honors that value after recovering the exact
submission receipt and cancels/cleans that job. Until a terminal cleanup state
is observed, the tool reports `pending`/`uncertain` and exposes status polling
as the next action. A missing run from a concurrent state change returns
`RUN_NOT_FOUND` rather than a false success.

**Validation:** focused cancellation and RunPod lifecycle suites pass 12/12;
all 206 Sites tests pass; the Worker graph is acyclic across 76 modules; build
and D1 forward migration replay pass; `git diff --check` passes. All seven
exact-head GitHub Actions checks pass on code commit `748ac11`. No live RunPod
job, provider credential, or account state was used.

## 2026-11-28 — A0: make release state single-source

**Finding:** PR, CI and validation facts had drifted across STATUS,
RELEASE_MATRIX, the architecture map and the prioritized backlog. Several
documents still cited old PR #70 SHAs and test counts as current. The release
matrix also mixed a stale candidate snapshot with dated production acceptance.

**Change:** made `docs/STATUS.md` the current source/release entry point and
linked volatile GitHub review and exact-head checks to PR #70 as their live
authority. Removed the duplicate candidate table from RELEASE_MATRIX and
explicitly dated its retained production table. The architecture map now
labels measured sizes as checkpoint-specific; the backlog points to STATUS
instead of copying mutable SHA/check facts.

**Validation:** checked references and stale-SHA matches in active release and
architecture summaries; `git diff --check` passes. Documentation-only batch:
no provider call, credential, admission, deployment, or runtime state changed.

## 2026-11-28 — A5/A7: centralize RunPod admission policy

**Finding:** `RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED` and
`RUNPOD_WORKLOAD_ADMISSION_ENABLED` were interpreted separately in provider
capability projection, the MCP dispatcher, and RunPod submit. The dispatcher
was the only guard before RunPod prepare, leaving the domain plan boundary
without its own admission check.

**Change:** introduced `runpod_admission.js` as the single policy decision for
both gates. Capability projection, plan creation, and submit now consume that
decision. Removed admission branching and duplicate input validation from the
MCP dispatcher; the RunPod plan module owns its contract and blocks before D1
or provider access when invoked directly. Added a focused regression case for
both gates and their no-I/O behavior. Source commit: `97584ad`.

**Validation:** 11 focused RunPod tests pass; the full Sites suite passes 209
tests, including an acyclic Worker graph across 77 modules. Worker build and
artifact validation pass, D1 forward migration replay passes, and
`git diff --check` passes. No RunPod API, credentials, admission setting, or
runtime was accessed or changed.

## 2026-11-28 — A12: guard the RunPod admission owner

**Finding:** the shared RunPod admission function fixed current callers, but
the architecture check did not prevent future modules from reading the raw
environment flags and recreating a second policy interpretation.

**Change:** extended `check-worker-architecture.mjs` to reject direct reads of
the RunPod transport-verification and admission bindings outside
`runpod_admission.js`. This turns the newly established single-owner rule into
a local CI invariant.

**Validation:** full Sites `npm test` passes 209 tests; the architecture check
reports an acyclic graph across 77 runtime modules. No runtime behavior,
provider configuration, or admission state changed.

## 2026-11-28 — A3: resume RunPod account cleanup after partial terminalization

**Finding:** RunPod records the owner run's terminal state and confirmed
provider cleanup before releasing its account-scoped lease. If that later D1
lease transition fails, a retry for an ambiguous-submit TTL case found the
terminal row but left an `uncertain` lease stuck. Cancellation had the same
partial-write window from an `active` lease.

**Change:** terminal status recovery now reads the saved RunPod cleanup receipt
and resumes only the legal lease transitions for its exact outcome: confirmed
not-started/rejected creates release directly; provider-terminal or cancelled
jobs advance active/cleanup-pending leases; elapsed Serverless TTL advances
the same uncertain lease using its run-bound synthetic expiry handle. It does
not repeat provider calls. Code commit: `b509923`.

**Validation:** failure-injection lifecycle tests cover both an uncertain
lease after TTL terminalization and an active lease after confirmed
cancellation. Both recover to `released` without duplicate create/cancel. The
full Sites suite passes 211 tests; architecture graph is acyclic across 77
modules; Worker build/artifact validation and D1 forward migration replay
pass. No live RunPod call or state change occurred.

## 2026-11-29 — A13: normalize RunPod provider configuration

**Finding:** RunPod readiness, plan construction, capability projection and
pre-submit pricing each read or validate the same pinned image, endpoint, GPU,
maximum price, pool and source SHA independently. This allowed those call
sites to drift even though they represented one operator-owned profile.

**Change:** introduced `worker/runpod_configuration.js` as the single
validation and normalization boundary. Provider construction, plan validation
and creation, capability projection and the default pre-submit offer now
consume its immutable non-secret profile. The direct API key is retrieved
through a separate accessor in the same module and is never included in the
normalized profile. A static architecture guard prevents future direct reads
of profile bindings outside this owner; the existing `runpodConfigured`
export remains compatible.

**Validation:** Sites `npm test` passes 215 tests; the Worker graph is acyclic
across 79 runtime modules. Worker build, artifact validation, D1 forward
migration replay and `git diff --check` pass. No provider API, credential,
admission value, deployment, or experiment was accessed or changed.

## 2026-11-29 — A14: align Colab connection tools with MCP input validation

**Finding:** `tools/list` advertised `colab_connection_start`,
`colab_connection_status`, `colab_connection_disconnect`, and
`colab_capabilities`, but `validToolArguments()` did not accept any of them.
The Worker rejected every call as `INVALID_ARGUMENTS` before dispatch, making
the advertised Google account connection path unusable from ChatGPT or another
MCP client.

**Change:** added the four exact empty-input tools to the common validator.
The worker-level regression test invokes them through the authenticated MCP
entrypoint, checks owner denial and fail-closed behavior while Google OAuth is
unconfigured, verifies malformed extra fields are rejected, and confirms the
tools remain discoverable. A contract test ties the advertised tools to the
same validator behavior.

**Validation:** focused MCP and Worker entrypoint tests pass (41/41). The
full Sites suite passes 217 tests; the 79-module Worker graph is acyclic.
Worker build, artifact validation, D1 forward migration replay, and
`git diff --check` pass. Exact-head CI will be checked after pushing. No
Google OAuth, runtime, credential, provider setting, or experiment was
accessed or changed.

## 2026-11-29 — A0: refresh the architecture map at the current source head

**Finding:** the repository map still described a 2026-11-28 snapshot and
module sizes from before the owner-selected Colab lifecycle and recent module
extractions. Its flow diagram also omitted the hosted Colab API MCP path.

**Change:** refreshed the map to source checkpoint `ef9df7a`, remeasured the
large modules and test suites, documented generated capability-order
ownership, and added Colab runtime/artifact flow to the dependency diagram.
Updated `docs/STATUS.md` with current exact-head local and GitHub Actions
evidence while keeping release and review limits explicit.

**Validation:** verified listed module sizes with `wc -l`, confirmed the
Worker graph is acyclic across 82 modules, and checked documentation diffs for
whitespace errors. This does not change runtime behavior or claim that Colab
is deployed or live-accepted.

## 2026-11-29 — A0/A20: refresh structure after Colab artifact extraction

**Finding:** the Colab artifact boundary batch reduced the run-state module and
added a dedicated artifact lifecycle contract; the previous architecture map
no longer described the current dependency shape or module sizes.

**Change:** updated the measured map to source checkpoint `b4159bc`, recorded
84 runtime modules and the new Colab artifact owner, documented the single
MCP artifact chunk policy, and refreshed the current source/CI evidence in
`docs/STATUS.md`.

**Validation:** module counts match `wc -l`; the exact-head CI workflows and
the local 221-test, build, artifact, and migration checks passed for
`b4159bc`. This does not establish an independent security review, hosted
deployment, live Colab acceptance, or merge readiness.

## 2026-11-29 — A1: add a client-neutral conversational quickstart

**Finding:** MCP client setup described authentication and capability
verification, but did not give an owner a single natural-language example for
requesting an owner-selected repository run without handling internal IDs.

**Change:** added copyable execution and read-only prompts to
`sites/gpu-control-sites/MCP_CLIENTS.md`. The execution prompt requires current
capability discovery, a genuinely available free route where possible, no paid
fallback, same-run result/artifact/cleanup verification, and explicit reporting
of missing account or quota decisions. The guide states that registration is
not execution support and that the current release, not source code, determines
whether a route can be used.

**Validation:** `git diff --check` passes. This documentation-only change does
not enable new routes or claim that PR #70 is deployed; the MCP release and
live capability response remain authoritative.

## 2026-11-29 — A1: align the ChatGPT setup guide with the client contract

**Finding:** the ChatGPT guide instructed users to name only a registered
workload even though the intended agent path also accepts an owner-selected
repository when current capabilities report it ready. That wording could lead
users to search for internal workload IDs or assume the PR source was live.

**Change:** the guide now accepts either a registered workload or a GitHub
repository only when current capabilities advertise owner-selected readiness.
It links to the common copyable prompt and reiterates that deployed capability,
not an open PR, is authoritative.

**Validation:** `git diff --check` passes. Documentation only; no runtime,
provider, authorization or deployment state changed.

## 2026-11-29 — A6/A13: separate RunPod reservation from provider billing

**Finding:** RunPod plan preparation priced only the 300-second request TTL
and 5-second idle window, omitting the documented default 420-second worker
initialization window. Its Japanese summary also called the estimate a worst
window and the GPU Control reservation a loss cap, which could be read as a
provider-enforced charge limit. Endpoint-specific initialization overrides and
automatic retry attempts are not currently bound into the plan.

**Change:** plans now estimate 725 seconds from the documented default
initialization timeout, actual submitted job TTL, and configured idle timeout.
They mark `provider_charge_hard_capped: false`, state the assumptions, and
distinguish the $1.00 Sites reservation from RunPod billing. The plan schema is
versioned so old 305-second plans cannot be submitted after rollout. ADR 0008
records that a true hard cap remains blocked on provider-enforced retry and
endpoint bounds. The hosted Colab MCP remains the single Colab provider path;
the standalone CLI remains suitable for direct local/CI use, not a second
GPU Control ledger.

**Validation:** focused RunPod and MCP contract tests pass (28/28); all Sites
tests pass (222/222); the Worker graph is acyclic across 85 modules; registry
freshness, Worker build, artifact validation, D1 forward-migration replay,
and `git diff --check` pass. No RunPod job, Colab runtime, credential, provider
setting, or deployment was changed. Exact-head CI passed on the preceding
RunPod estimate change; the shared-policy follow-up is pending its own CI after
push.

**Follow-up normalization:** added `runpod_execution_policy.js` as the single
source for execution, TTL, idle, initialization estimate, and cost-window
values shared by plan preparation and the provider request. The plan response
summary now renders its assumption values from the immutable plan. A focused
test binds the estimator formula to this policy.

## 2026-11-29 — A0/A22: refresh release and architecture snapshots

**Finding:** after the shared RunPod policy extraction, the architecture map
still measured the prior 84-module tree and `docs/STATUS.md` named a stale PR
head, test count, and CI runs. The old status could misstate which source was
actually verified.

**Change:** refreshed the status record to source checkpoint
`7fd3f0d0517daf19b96987d7d89d72148195ccf5`, 222 Sites tests, an acyclic
85-module Worker graph, and the exact CI workflow run IDs. The architecture map
now includes the RunPod policy authority and labels the same measured source
checkpoint. It continues to distinguish the PR source from hosted release.

**Validation:** file line counts match `wc -l`; `git diff --check` passes. The
code checkpoint's full Sites tests, build, artifact validation and migration
replay pass; all seven exact-head GitHub checks pass. No runtime or provider
state changed. PR #70 still requires review and is not deployed.

Approved-plan validation now also reads the per-run reservation ceiling from
the canonical workload registry instead of repeating the `$1.00` literal.

**Verification update:** this reservation-ceiling normalization is at runtime
source head `78a2a17`. Focused RunPod/MCP tests pass 28/28; the full Sites
suite passes 222/222, the graph remains acyclic across 85 modules, and build,
artifact validation, and migration replay pass. Exact-head CI runs
`46170711441`, `46170711445`, and `46170711444` all pass. PR #70 remains open
with review required and is not deployed.

## 2026-11-29 — GitHub authorization revocation enforcement

**Finding:** Security Review found that a saved GitHub repository-name snapshot
did not observe a later permission revocation. The owner could still ask the
Site to read source while the App installation retained access.

**Change:** GitHub user authorization now requests expiring access and rotating
refresh tokens, encrypts them with a dedicated Worker secret, and revalidates
the current GitHub identity and repository IDs before listing or minting a
source token. Source access is intersected by immutable repository ID across
the original authorized scope, the user's current access, and the current App
installation. Migration 0042 clears stale bindings so the owner reconnects.

**Validation:** all 225 Sites tests pass, including revocation and refresh
coverage; D1 migration replay passes; the Worker dependency graph remains
acyclic across 85 modules. Hosted migration, deployment, and live source reads
were not performed. PR #70 remains the source candidate and is not deployed.

## 2026-11-29 — A39: cancel unsubmitted owner plans

**Problem:** `experiment_cancel` required an existing `runs` row. An agent that
prepared a plan but chose not to submit it had no ordinary lifecycle action to
clear that plan; it remained prepared until expiry.

**Change:** `worker/local_run_cancellation.js` now arbitrates cancellation
against submit with an owner-scoped D1 batch. A still-prepared plan receives one
terminal cancelled tombstone and transitions to expired. Repeated cancellation
returns that same terminal state. If submit has already created a run, the
existing provider-aware cancellation path continues. The MCP description now
distinguishes pre-submit cancellation from provider termination and cleanup.

**Validation:** prepared-plan cancel/idempotency and cross-owner denial pass
with SQLite-backed integration coverage. The complete Sites suite passes 242
tests; the Worker import graph is acyclic across 86 modules. No provider, GPU,
credential, budget, admission, deployment or live account state was changed.

**A38 live boundary update:** the authenticated ChatGPT plugin's read-only
capabilities call reported `allowed_owner_count=1` and the current owner
authorized. A direct unauthenticated POST to the public Site with an arbitrary
forged `oai-authenticated-user-id` returned HTTP 401 with a bearer challenge.
This verifies the owner's current path and anonymous spoof rejection only; a
second genuinely signed-in ChatGPT account still must be tested before claiming
cross-account denial.

## 2026-11-29 — A40: linearize RunPod cancellation before provider creation

**Finding:** prepared-plan cancellation could race with RunPod submission after
budget reservation or after the D1 run entered `queued`. The submit path could
then fail with an authorization error, retain an unused reservation, or move
past a cancellation recorded while pre-submit checks were still running.

**Change:** queued RunPod cancellation now atomically marks the run terminal
and expires its plan before account-lease allocation. Submit rechecks that
owner-bound tombstone after its D1 batch, safely releases an unused per-run
reservation, and uses a conditional cancellation checkpoint after provider
preflight. Cancellation recorded before the submit claim stops the request;
if the submit claim wins first, cancellation is in-flight and existing same-run
status/cancel/cleanup recovery must confirm whether a provider resource was
created and cleaned up. Queued-run cancellation records a terminal
`not_submitted` receipt so status can release a reserved account lease after an
interruption between cancellation and submit recovery.

**Validation:** SQLite-backed tests cover cancellation after budget
reservation, after queued-run creation, and during pre-submit checks; each
asserts that no provider job is created and that unused reservations and
leases are cleared. The full Sites suite passes 247 tests; Worker graph, build,
artifact validation, D1 replay, and diff checks are verified separately in
this batch. No RunPod or other provider was contacted.

## 2026-11-29 — refresh owner boundary and release truth

**Purpose:** align the current project record with the user's actual goal:
normal ChatGPT use by the owner, with public visibility allowed and no third
party access to the owner's provider authority or GPU budget.

**Live evidence:** Sites reports GPU Control Version 95 as successfully
deployed with MCP enabled at environment revision 69. Its Sites access mode is
`public`, with one explicitly allowed account and zero external visitors. The
authenticated ChatGPT capabilities response reports `allowed_owner_count=1`
and `current_owner_authorized=true`. An unauthenticated direct `tools/list`
POST carrying the actual owner account ID in `oai-authenticated-user-id`
returned HTTP 403 (17-byte body). This proves the direct forged-header request
was denied; it does not prove denial from a genuinely separate signed-in
ChatGPT account or behavior after revocation.

The live D1 overview contains the OAuth, owner-identity, training, provider
budget and account-lease tables, including tables from the recent migration
series. Only table names were inspected; no rows or migration ledger were
read. Live capabilities show Kaggle and Hugging Face fixed workloads enabled
without paid fallback, RunPod restricted to its registered workload, Modal
CPU enabled, Modal GPU disabled, owner-selected GitHub training blocked by
`GITHUB_APP_NOT_CONFIGURED`, and Colab unconfigured/disconnected. No experiment,
provider health probe, credential or admission change, or deployment occurred.

Sites records Version 95's source identifier as
`1910c7cf70c337386791eba0fbd5ebcf384c7b06`. It is not a commit in
`Unjuno/gpu-control`; prior source-reconciliation evidence establishes that
the Site has a separate source history. Therefore it is not evidence that PR
#72 is deployed.

**GitHub reconciliation:** PR #70 is already merged into `main` at
`7c4ea0b`. PR #73 was squash-merged into PR #72's branch. PR #72 is open against
`main`; its runtime code is at `f69ed8a`, with later documentation-only
release-status updates on the same branch. Exact runtime-code CI run 1120 and
Project bridge run 916 passed; the first docs-only update also passed run 1121
and Project bridge run 917. The full local Sites suite reports 247 passing
tests, and build, artifact, migration-replay, and diff checks pass. GitHub has
no submitted review for PR #72; an attempted squash merge was rejected by
protected-branch policy because approval from someone other than the latest
pusher is required. The final RunPod race changes followed the prior
independent Security Review, so those changes have test/CI coverage but no
fresh independent review.

**Current boundary:** implementation, live authentication and actual user
readiness are different states. Existing fixed free GPU workloads remain
available through the authenticated ChatGPT connection, but owner-selected
source execution is not ready. Keep the goal active until the GitHub App and
provider configuration gaps are resolved, exact current review/protected
merge gates pass, Sites runs the intended source, a normal ChatGPT conversation
completes an owner-selected experiment through cleanup, and a genuinely
separate signed-in account is denied.

## 2026-11-29 — A41: suppress provider details before cleanup

**Finding:** live read-only status checks for four existing MAP-44M runs
reported two succeeded with GPU evidence and two failed, all with cleanup
unknown. The deployed response for a succeeded run still exposed checkpoint
metadata and a provider download locator before cleanup confirmation.

**Change:** the PR #72 candidate now returns only run execution state and
cleanup state while cleanup is pending or uncertain. Provider checkpoint,
artifact, output, metric, and download-reference fields are returned only
after cleanup is confirmed and the bounded terminal result is persisted.
Added a regression covering checkpoint, artifact, and output suppression.

**Validation:** focused training lifecycle tests pass 5/5; the full Sites
Worker suite passes 247/247; the Worker graph is acyclic across 86 modules;
build, artifact validation, forward D1 migration replay, and `git diff
--check` pass. No new provider job was started. The candidate fix is not
deployed, and the four existing runs' cleanup remains unknown.

## 2026-11-29 — A42: publish one authoritative budget projection

**Finding:** live `experiment_capabilities` included the Site's provider
budget and a second adapter-provided budget projection. Those could disagree.
It also labeled the Modal budget policy `unavailable` when the provider policy
was readable but the owner-selected runtime profile was missing.

**Change:** the response now exposes provider budgets only at the Site-level
source of truth. Nested adapter capability data retains adapter readiness only.
The owner-selected projection reports the actual provider budget state and
limits separately from `plan_budget_admissible`, so a missing runtime profile
does not make an available provider budget appear unavailable. A regression
injects contradictory adapter values and verifies the public capability
projection excludes them.

**Validation:** focused capability and training lifecycle tests pass 44/44.
The full Sites suite passes 247/247; the Worker graph is acyclic across 86
modules; build, artifact validation, forward D1 migration replay, and
`git diff --check` pass. No provider or production state was changed.

## 2026-11-29 — A0: make Project status the release-state authority

Architecture index, backlog, repository map, and provider topology pages no
longer name an active PR or repeat changing CI, deployment, account, or provider
state. Those facts now point to `docs/STATUS.md`; `policies/repository-state.yaml`
remains authoritative for the parked activation gate. The current status
checkpoint was refreshed to PR #72 head `5407fd7`, with exact-head CI run 1143
and Project bridge run 939 successful. An earlier same-day snapshot is now
explicitly labeled historical.

Validation: live GitHub MCP reports PR #72 open/unmerged at `5407fd7`; both
exact-head workflows completed successfully. The source head since A47 changed
only architecture documentation. `git diff --check` and targeted searches for
stale current-source claims pass. No runtime code, provider configuration,
credentials, deployment, or experiment was changed.

## 2026-11-29 — A7: give Worker secure randomness one implementation

**Finding:** Worker modules independently implemented the same `crypto.getRandomValues`
to lowercase-hex conversion. GitHub, Colab and MCP OAuth separately combined
secure bytes with base64url encoding. AES-GCM IV generation was repeated at
three credential-sealing boundaries.

**Change:** `worker/secure_random.js` now owns bounded Web Crypto byte
generation, canonical lowercase hex, and unpadded base64url generation. All
Worker runtime call sites for OAuth state/verifiers, authorization challenges,
provider nonces, idempotency keys, RunPod completion keys, and AES-GCM IVs use
it. Callers specify their original byte lengths; old local helpers were
removed. The existing `worker/base64url.js` remains the single encoder/decoder
for non-random payloads. The Worker architecture check rejects direct
`crypto.getRandomValues` calls outside the random-generation owner.

**Validation:** Sites test suite passes 251/251; the static Worker graph is
acyclic across 87 runtime modules and has no unreachable module; the architecture
guard rejects local random generators; registry freshness, Worker build,
artifact validation, and `git diff --check` pass. Security Review found no
actionable issue in the changed random-generation paths. No provider, account,
credential, budget, admission, deployment or experiment state was changed.

**Remote validation:** committed as `e27fc7067334afeeebd117e42074a3854fef3316`
and pushed to PR #72. Exact-head CI run 1146 and Project bridge run 942 both
passed; PR #72 remained open and unmerged at the refresh.

## 2026-11-29 — A7: normalize Worker byte-to-hex encoding

**Finding:** lowercase byte-to-hex conversion was independently repeated by
SHA-256 output, provider account HMAC, adapter request signatures, RunPod
completion verification, training artifact IDs, and secure random token
generation.

**Change:** `worker/hex.js` now owns canonical byte-to-hex encoding and rejects
non-byte inputs. All listed runtime callers use it, removing local conversion
loops. The Worker architecture check fails if another runtime module embeds a
byte-to-hex conversion, including numeric or quoted zero-padding forms.

**Validation:** Sites test suite passes 253/253; the static Worker graph is
acyclic across 88 runtime modules and has no unreachable module; random/hex
ownership guards, registry freshness, Worker build, artifact validation, and
`git diff --check` pass. No provider, account, credential, budget, admission,
deployment or experiment state was changed.

**Remote validation:** committed as `6e403c261ce1baf42c62bf53a0c93f71d8e9e721`
and pushed to PR #72. Exact-head CI run 1148 and Project bridge run 944 both
passed; PR #72 remained open and unmerged at the refresh. Live service readiness
was not rechecked.

## 2026-11-29 — A8: use D1 migrations in the Colab operation-store test

**Finding:** `google_colab_operation_store.test.js` recreated abbreviated
versions of both `gateway_delegated_plans` and `google_colab_run_operations`.
The operation journal migration's state, size, identity, and foreign-key
constraints were therefore absent from the store's direct tests.

**Change:** the fixture now applies the ordered repository migrations in a
fresh SQLite database, then seeds a plan using the actual delegated-plan
columns. Removed the parallel handwritten table definitions. Did not add a
generic D1 adapter; neighboring tests expose different operations and do not
share one stable test contract.

**Validation:** focused operation-store tests pass 2/2; the full Sites suite
passes 253/253, including the 88-module acyclic/reachable Worker check,
registry freshness, and test-support packaging boundaries. `git diff --check`
passes. This test-only batch does not change runtime behavior or external state.

**Remote validation:** committed as `516600133429d3616d6580d703bc25e88bfb1f39`
and pushed to PR #72. Exact-head CI run 1150 and Project bridge run 946 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: use migrated D1 schema in Colab lifecycle recovery tests

**Finding:** the Colab lifecycle recovery integration test also recreated
partial `gateway_delegated_plans` and `google_colab_accounts` tables. Its
cleanup, retry, and cancellation assertions could therefore bypass production
foreign keys and column constraints.

**Change:** both Colab lifecycle test suites now call
`test-support/apply_sites_migrations.js`, which enables SQLite foreign keys
and applies the repository's ordered migration set. The lifecycle test seeds
plans through the migrated contract, and repeated plan insertion uses one
domain-specific helper. Runtime/Provider behavior is untouched.

**Validation:** three focused Colab tests pass; the complete Sites suite passes
253/253 with an acyclic/reachable 88-module Worker graph and current registry.
`git diff --check` passes.

**Remote validation:** committed as `3f8e983ccb5a2fda65c9e6c40bc53988bff52d5c`
and pushed to PR #72. Exact-head CI run 1152 and Project bridge run 948 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A10: use the canonical encoder for completion HMAC payloads

**Finding:** `completion.py` repeated the canonical JSON option set in both
completion v2 and v3 HMAC payload builders. This duplicated the byte contract
owned by `gpu_control.canonical_json` and could drift independently.

**Change:** both versioned payload builders now call the shared canonical JSON
implementation. The version-specific field sets remain distinct. Fixed v2 and
v3 MAC vectors verify that the signed bytes and external signatures are
unchanged. The canonical-serialization architecture guard now covers these
signing functions.

**Validation:** focused completion/canonical JSON tests pass 26/26; the full
Python suite passes. `git diff --check` passes. The change does not alter the
completion schema or provider execution behavior.

**Remote validation:** committed as `89feb8acfdab039a5c1bd8150742407b389110f1`
and pushed to PR #72. Exact-head CI run 1154 and Project bridge run 950 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: migrate provider projection fixtures through D1 schema

**Finding:** the delegated run-state projection and provider adapter store tests
also carried abbreviated handwritten `gateway_delegated_plans` tables.

**Change:** both now use the shared `applySitesMigrations` test helper and seed
rows that satisfy the real delegated-plan schema. The fixture sources now have
one migration-loading implementation, while purpose-built read-only DB stubs
remain for tests that specifically isolate owner authorization or query
parameters.

**Validation:** 11 focused projection/store tests pass; the full Sites suite
passes 253/253, with an acyclic/reachable 88-module Worker graph and fresh
registry. No production code or external state changed.

**Remote validation:** committed as `c8c61a80517c8e4821e1bb0dbfabb0f2c489e7c2`
and pushed to PR #72. Exact-head CI run 1156 and Project bridge run 952 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: share migration-backed training plan fixtures

**Finding:** the terminal training-state and training-tool test modules each
recreated partial `training_plans` tables and nearly identical SQLite D1
bindings. Their local schemas omitted migration-owned registration and
authorization relationships and did not exercise the real JSON check.

**Change:** `test-support/training_plan_fixture.js` now creates the fully
migrated Sites schema, seeds one owner registration/plan, and provides the
minimal D1 binding used by both modules. Removed duplicate DDL and binding
wrappers. The fixture stays outside Worker packaging and preserves the
domain-specific scenario assertions.

**Validation:** seven focused training plan/tool tests pass; the full Sites
suite passes 253/253, including the 88-module acyclic/reachable graph and
registry freshness. `git diff --check` passes.

**Remote validation:** committed as `b6b1195f2e35448f142dc3c3ec20c9a17ac637b0`
and pushed to PR #72. Exact-head CI run 1158 and Project bridge run 954 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: migrate prepared-plan cancellation fixtures

**Finding:** both prepared-plan cancellation integration cases created partial
handwritten `plans` and `runs` schemas, bypassing the production migration
constraints and duplicating the SQLite/D1 adapter.

**Change:** both cases now use the shared ordered migration fixture, including
owner-bound plan rows. The tests still exercise cancellation idempotence and
cross-owner denial against the real schema.

**Validation:** focused cancellation tests pass 7/7; the full Sites suite passes
253/253, with the 88-module acyclic/reachable Worker graph and registry freshness.
`git diff --check` passes. No runtime or external state changed.

**Remote validation:** committed as `6d1e9fef4137b23ef00e3951ba9d0eb771ed1134`
and pushed to PR #72. Exact-head CI run 1160 and Project bridge run 956 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: share the migrated Sites D1 test adapter

**Finding:** migration loading had one helper, but SQLite D1 bindings were
still reimplemented in training and cancellation fixtures. Provider budget
integration tests also used partial handwritten policy, run, and reservation
tables, allowing them to bypass production constraints.

**Change:** `test-support/migrated_sites_database.js` now owns ordered migration
application, bound D1 statements, and transactional batches for tests. Training
plan and prepared-plan cancellation fixtures use it. Provider budget
reservation and cancellation-release cases now use migrated schema rows,
including real foreign keys and the production $30 monthly/$1 per-run Modal
constraints; the monthly-ledger case seeds 29 valid $1 reservations before
checking the remaining dollar.

**Validation:** focused provider-budget, cancellation and training tests pass
20/20; full Sites passes 253/253; the 88-module Worker graph is acyclic and
reachable; migration replay, Worker build, artifact validation, and
`git diff --check` pass. The helper remains outside the packaged Worker graph.
No runtime or external state changed.

**Remote validation:** committed as `b8e0d8ec2317c7be80ee08bc008fdfc6137102a8`
and pushed to PR #72. Exact-head CI run 1162 and Project bridge run 958 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: run registration fixtures on the complete schema

**Finding:** the split training-registration integration fixture kept its own
allowlist of selected migration filenames, hand-built budget tables, and D1
binding implementation. Those schemas could silently omit later constraints.

**Change:** the fixture now uses `createMigratedSitesDatabase()` for every
ordered migration and the shared transactional D1 adapter. The test explicitly
seeds the admission setting it needs; provider budget policy and foreign-key
constraints come from migrations.

**Validation:** all three registration, selected-source, and MAP plan
integration cases pass on the complete current schema; full Sites passes
253/253; migration replay, Worker build, artifact validation, and
`git diff --check` pass. No runtime or external state changed.

**Remote validation:** committed as `64cb12079c94803adede7f24389118bd7fb43134`
and pushed to PR #72. Exact-head CI run 1164 and Project bridge run 960 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: share the migrated D1 adapter in Colab/provider stores

**Finding:** Colab operation-store and provider-adapter store tests already
applied all migrations, but each maintained its own simplified D1 binding.

**Change:** both now use `createMigratedSitesDatabase()` for prepared
statements and result projection as well as schema setup. Their domain-specific
seed rows and ownership assertions remain local.

**Validation:** five focused tests pass; full Sites passes 253/253; migration
replay, Worker build, artifact validation, and `git diff --check` pass. No
runtime or external state changed.

**Remote validation:** committed as `b25429f86156138e7e0137fa7b97799b7484fd96`
and pushed to PR #72. Exact-head CI run 1166 and Project bridge run 962 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: reuse the D1 test adapter in RunPod lifecycle tests

**Finding:** `runpod_lifecycle.test.js` loaded every migration and maintained a
second D1 adapter with its own SQL result behavior and transaction code.

**Change:** the suite now uses `createMigratedSitesDatabase()`. Its one special
case—injecting a failure before an account-lease batch—is retained as a small
decorator around the shared transactional adapter.

**Validation:** all 13 RunPod lifecycle tests and all 253 Sites tests pass;
migration replay, Worker build, artifact validation, and `git diff --check`
pass. No runtime or external state changed.

**Remote validation:** committed as `fbf79eb5e7aec07298c9a9ae723eb7d7262d603b`
and pushed to PR #72. Exact-head CI run 1168 and Project bridge run 964 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A8: share the migrated adapter in RunPod account lease tests

**Finding:** `provider_account_lease.test.js` duplicated complete migration
loading and a second SQLite D1 binding despite having no fixture-specific
database behavior.

**Change:** the tests now use `createMigratedSitesDatabase()` and keep only
RunPod account intent seeding local.

**Validation:** all three account-lease tests and the full 253-test Sites suite
pass; migration replay, Worker build, artifact validation, and
`git diff --check` pass. No runtime or external state changed.

**Remote validation:** committed as `a261b2534b6f756f85f15061c97ce31f37ade90c`
and pushed to PR #72. Exact-head CI run 1170 and Project bridge run 966 both
passed. Live service readiness was not rechecked.

## 2026-11-29 — A59: align canonical JSON key ordering across runtimes

**Finding:** Worker `Object.keys(...).sort()` compares UTF-16 code units while
the Python Modal and core encoders sort Unicode code points. Existing shared
vectors used ASCII object keys, so they did not expose divergent signed bytes
for a supplementary-plane property name.

**Change:** the Worker canonical encoder now compares Unicode code points. The
shared Worker/Modal byte-vector corpus includes U+E000 and U+10000 in the same
object and fixes the expected code-point order. Python core tests consume the
same vector's `canonical_keys` while retaining its compatibility-preserving
ASCII-escaped fingerprint bytes. ADR 0016 records the distinct byte and key
ordering contracts; no runtime implementations were merged across packages.

**Validation:** the full Sites suite passes 255/255, including the 89-module
acyclic/reachable Worker graph and exact Worker/Modal vector comparison. Python
core canonical tests pass 6/6, Modal provider-adapter core tests pass 15/15,
and `git diff --check` passes. No provider call or external configuration
changed.

**Remote validation:** source commit `58f900c27135ce1f876d67f24dbf20d56cfc183b`
is pushed to PR #72. Exact-head CI run 1191, Project bridge 987, and Sites
provider runtime 730 pass. Independent security review was not performed for
this batch; the previous A57 scan attempt did not create a review, so it
remains outstanding and is not reported as a clean scan.

## 2026-11-29 — A60: centralize GitHub App configuration access

**Finding:** `mcp_oauth.js` and `github_oauth_routes.js` read the GitHub App
client ID and callback binding directly even though `github_app_connection.js`
already owns app/OAuth validation and exchange. `github_tools.js` also read the
app slug directly. This left connection policy sensitive to changes in three
separate modules.

**Change:** the connection owner now provides a validated OAuth client
projection containing only the public client ID and callback URL, plus a
validated public app slug. The client secret, app private key, and token
encryption key remain inside `github_app_connection.js`. The Worker
architecture check rejects raw GitHub App binding reads outside that owner.
An explicit test confirms the public projection contains no secret material.

**Validation:** the full Sites suite passes 256/256, including the new
configuration projection test, the 89-module acyclic/reachable graph, build,
artifact validation, and `git diff --check`. No provider call or external
configuration changed.

**Remote validation:** source commit `250451a5ee20353b8215b2bdddfaab5a615acfd9`
is pushed to PR #72. Exact-head CI run 1193, Project bridge run 989, and
Sites provider runtime run 732 all pass.

## 2026-11-29 — A61: centralize provider-adapter configuration status

**Finding:** the RunPod transport read adapter URL and proxy token bindings to
distinguish missing setup from invalid setup, then separately delegated full
configuration validation to the adapter client. This split the adapter
configuration contract across two modules.

**Change:** `provider_adapter_client.js` now returns a safe status projection
(`not_configured`, `configured`, or `invalid`). The RunPod transport maps that
projection to its existing public error codes, preserving the established
missing-versus-invalid distinction. The architecture guard rejects direct
provider-adapter binding reads outside the adapter client. A focused test
covers the missing-proxy-secret error path.

**Validation:** full Sites suite passes 256/256, including the configuration
boundary guard and RunPod provider tests; the Worker graph remains acyclic
across 89 runtime modules. No provider calls or external configuration changes.

**Remote validation:** exact source commit
`64183011c14203808a0346437ce1252e04185ed3` passes all seven required jobs:
CI run `46253032189` (Python 3.11/3.12/3.13, Sites Worker and D1 contract,
Trusted reference container), Project bridge run `46253032085`, and Sites
provider runtime run `46253032072`.

## 2026-11-29 — A62: give authenticated Sites owner IDs one syntax rule

**Finding:** the exact same owner-ID syntax predicate was implemented in six
places: GitHub App connection, Google Colab connection and operation storage,
training authorization, RunPod owner validation, and provider-adapter signing.
Any format change could make a valid authenticated subject work in one route
but fail in another.

**Change:** added `owner_identity.js` as the canonical syntax check and changed
all six consumers to call it. Existing caller-specific errors and return
behavior are preserved. Focused tests cover valid alphabet/bounds and invalid
or unsafe identities; the architecture check rejects duplicate regex copies.
The repository map now distinguishes syntax validation from caller
authentication.

**Validation:** full Sites suite passes 258/258; the Worker graph is acyclic
and reachable across 90 runtime modules; build, artifact validation, and
`git diff --check` pass. Source commit
`4785030e0fcbfeb906160cad932b21e478af3f70` is pushed to PR #72; exact-source CI
run `46253745341`, Project bridge run `46253745338`, and Sites provider runtime
run `46253745339` all pass. ADR 0017 records that syntax validation is separate
from authentication and other identifier domains. No provider, credential,
budget, admission, or deployment state changed.

## 2026-11-29 — A63: centralize lowercase hexadecimal syntax

**Finding:** fixed-width lowercase-hex checks and regex fragments were repeated
across Worker input validators, provider plans, artifact paths, signed
identifiers, and MCP JSON Schemas. This duplicated encoding syntax even though
the values represent different domain concepts.

**Change:** `hex.js` now owns canonical lowercase-hex validation by byte length,
regex fragments for byte/digit lengths, and anchored schema patterns. Runtime
callers and schema definitions consume the shared syntax, while domain
semantics and compound formats remain local. The architecture guard rejects
copies of the lowercase-hex character class outside `hex.js`. ADR 0018 states
the scope and limits of the shared rule.

**Validation:** full Sites tests pass 260/260; the Worker graph is acyclic and
reachable across 90 modules. D1 forward migration replay, Worker build,
artifact validation, and `git diff --check` pass. Source commit
`a73d8ce0a9e8373996de01569272d0e6635a16e0` is pushed to PR #72. Exact-head CI
run `46255736318`, Project bridge run `46255736470`, and Sites provider runtime
run `46255736324` all pass. No provider calls or external configuration
changes occurred.

## 2026-11-29 — A64: align schema and runtime end-of-input checks

**Finding:** JavaScript's `$` can match before a final line terminator. The
MCP schema pattern generated by A63 could therefore accept a lowercase-hex
value with trailing LF/CRLF even though `isLowercaseHex` rejects it by byte
length.

**Change:** `lowercaseHexPattern` now combines its anchored lowercase-hex
fragment with an absolute end-of-input assertion. Focused tests confirm exact
lengths and reject trailing LF and CRLF. This keeps the public JSON Schema and
runtime validation consistent.

**Validation:** full Sites tests pass 260/260; the Worker graph is acyclic and
reachable across 90 modules; Worker build, artifact validation, and
`git diff --check` pass. Source commit
`c2059985f76330484f288b17b48b43c0fa6baf24` is pushed to PR #72. Exact-head CI
run `46256156831`, Project bridge run `46256156818`, and Sites provider runtime
run `46256156899` all pass. No provider calls or external configuration
changes occurred.

## 2026-11-29 — A65: centralize R2 artifact binding capability checks

**Finding:** Colab lifecycle and readiness and Modal CPU readiness each
inspected the raw R2 `BUCKET` binding independently, even though
`run_artifacts.js` already owned object reads and writes. This duplicated the
storage capability contract and allowed provider configuration projections
to drift from the artifact operations they depend on.

**Change:** `run_artifacts.js` now exposes a narrow capability check for the
requested read/write operations and remains the sole Worker module that reads
the raw bucket binding or performs object operations. Colab requires both
read and write capability before allocation; Modal CPU requires write
capability for result persistence. A static architecture guard prevents new
raw bucket access elsewhere. ADR 0019 records the boundary and its caller
semantics.

**Validation:** the full Sites suite passes 261/261; the Worker graph is
acyclic and reachable across 90 runtime modules; D1 migration replay, Worker
build, artifact validation, and `git diff --check` pass. No provider calls,
credential operations, budget/admission changes, database mutations, or
deployments occurred. Source commit
`9c7e01eb8b2a451fb8dd4971d0d78cfe6d19dd1a` is ready for exact-head remote
checks. An independent read-only review found no concrete regression in the
changed boundary; it did not run tests or a Codex Security scan.

## 2026-11-29 — A66: centralize Python control-plane lowercase-hex syntax

**Finding:** the reusable Python core and Gateway independently defined fixed
hex widths, ranged identifiers, `sha256:` digests, and embedded hex fragments
for run identities, fingerprints, artifact metadata, provider evidence, and
completion receipts. This duplicated the same lexical contract in runtime
validators and Pydantic schemas.

**Change:** `src/gpu_control/hex.py` now owns fixed-width and ranged lowercase
hex fragments/patterns plus SHA-256-prefixed forms. The core and Gateway use
these shared patterns in runtime checks, Pydantic schemas, and compound
container/image identifiers. Public repository SHA normalization continues to
accept uppercase input and lowercases it, since that is a distinct boundary.
A package architecture test rejects copied lowercase-hex syntax in the core
or Gateway. ADR 0020 records the owner and scope.

**Validation:** root Python tests pass 644 with one skipped and five subtests;
Gateway tests pass 575 with 26 skipped. The package-boundary guard passes,
including its no-duplicate-hex rule; `git diff --check` and Python compilation
pass. No provider, credential, budget, admission, database, or deployment
operation occurred. Source commit
`26051b4643a26b494ecf224a38561e884fef1c1c` is pushed to PR #72; exact-head
CI run `46258415719`, Project bridge run `46258415731`, and Sites provider
runtime run `46258415725` all pass. Independent read-only review found no
concrete regex or dependency regression; it did not run tests or a security
scan.

## 2026-11-29 — A67: share fixed-width lowercase-hex conformance vectors

**Finding:** the Python core and Worker helper tests used separately authored
examples, and the first shared-vector draft exercised helper-derived patterns
rather than production contract consumers. That would prove helper parity but
could miss drift in MCP schemas or Gateway's Pydantic result model.

**Change:** added a shared JSON corpus covering 16-byte run IDs, 20-byte commit
SHAs, and 32-byte SHA-256 values. It includes valid lowercase values and
wrong-width, uppercase, non-hex, LF, and CRLF invalid values. Worker tests now
exercise the actual `experiment_status`, `training_preview`, and
`experiment_provider_health` MCP schema patterns together with the runtime
validator. Gateway tests validate the same cases through `ResultV2`; core
Python tests retain helper-level pattern checks. ADR 0021 records that the
corpus is conformance evidence, not generated implementation.

**Validation:** root Python tests pass 645 with one skipped and five subtests;
Gateway tests pass 576 with 26 skipped; Sites tests pass 262/262. The Worker
graph is acyclic and reachable across 90 runtime modules; D1 migration replay,
Worker build, artifact validation, and `git diff --check` pass. A validation
attempt run concurrently with build briefly observed the build's directory
replacement; rerunning validation after build completed passed. Source commit
`85a0f67e7b0047ba9417d3d7035caf4037eaf987` is pushed to PR #72. Read-only
independent review found no concrete regression. The containing PR head
`ca4f5cc72f5f5384b69e7ff22716e2344be91b15` passed exact-head CI run
`46259617755`, Project bridge run `46259617753`, and Sites provider runtime run
`46259617737`. No experiments, credential or provider changes, migrations
against hosted data, or deployment occurred.

## 2026-11-29 — A68: centralize Colab token-encryption readiness

**Finding:** Colab OAuth setup checked only that the token-encryption binding
was nonempty, and the callback checked only OAuth client settings. The
connection owner already had the exact 256-bit key validator, so route-local
checks duplicated and weakened configuration readiness.

**Change:** setup and callback both use
`googleColabConnectionConfigured(env)`. Misconfigured OAuth or encryption
settings now fail before D1 access. A focused test covers both routes; the
Worker architecture guard confines direct reads of
`GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY` to `google_colab_connection.js`. ADR 0022
records the owner and route semantics.

**Validation:** the full Sites suite passes 263/263; the Worker dependency
graph is acyclic and reachable across 90 runtime modules; D1 migration replay,
Worker build, artifact validation, and `git diff --check` pass. Independent
read-only review found no concrete regression. The Codex Security diff scan
could not start because the tool did not resolve this linked worktree; no
security scan result is claimed. Source commit
`56bdbc6a37aaf5fbedb0f9c2c7430c9303965f5` is pushed to PR #72 and exact-head
checks pass: CI run `46260340394`, Project bridge run `46260340401`, and Sites
provider runtime run `46260340478`. No provider call, credential operation, hosted data
mutation, or deployment occurred.

## Historical notes migrated from the backlog — 2026-11-30

The following implementation notes were moved verbatim from `refactoring-backlog.md` so the task pool contains current work and acceptance criteria only. Dates and claims remain historical evidence for their recorded batches.

- **Progress:** the separate Project Checks workflow remains owned by
  `project_control/runner.py`; the retired legacy bridge has been deleted from
  active source while its decision/history note remains in `gateway/COMMENT_BRIDGE.md`.
  The Python control library, Sites-owned provider runtime, and Project Checks
  no longer import the bridge package.
- **Work:** continue inventorying exact service/deployment callers. Remove or
  archive the legacy API/OAuth/store/queue/deploy stack only after its required
  contracts and historical evidence are preserved and the now-unused tests
  and build dependencies are migrated or retired.
- **Done when:** no current doc suggests deploying Gateway for ChatGPT GPU
  Control; CI names the behavior it truly checks;

- **Progress (2026-11-28):** the Sites projection now groups Modal CPU and GPU
  compute under one D1 reservation ceiling of $30 per UTC month and $1 per run.
  Migration `0032_modal_compute_budget.sql` carries forward prior CPU, fixed
  GPU and claimed training reservations, then removes the superseded Modal
  route-specific ledgers. Owner-selected and MAP training reserve their exact
  plan ceilings in the same D1 batch as dispatch claim and authorization
  consumption; a failed claim removes the reservation. Existing lane-specific
  limits remain additional ceilings. RunPod remains separate at $1 per run
  with no product monthly cap; Kaggle and Hugging Face remain zero-cost with
  paid fallback disabled. The total is a conservative Sites reservation sum,
  not Modal billing usage or a provider-side charge stop. Modal control-function
  fees, adapter hosting for Kaggle/Hugging Face, external provider costs, and
  usage outside this Sites D1 are excluded. Unit and migration tests pass
  locally; live migration, deployment, and provider acceptance are not done.
  See ADR 0005. Broader provider capability generation, quote freshness and
  workload compatibility remain open.
- **Capability inventory (2026-11-28):** Sites workload capability rows now
  derive common identity, resource, cost, and cleanup fields from the generated
  workload registry. Only the five existing workload IDs are eligible for
  route-specific enablement; additional entries remain visible but disabled
  until explicitly supported. Response order is preserved. This removes a
  duplicate inventory without treating provider configuration as execution
  support. The generated provider catalog now owns route/provider IDs, billing
  class, credit eligibility, adapter hosting and fixed route metadata;
  capability readiness remains dynamic and does not imply execution support.
  **Colab artifact boundary (2026-11-29):** download, D1 index persistence,
  and owner-scoped chunk retrieval now live in
  `worker/google_colab_artifacts.js`. Raw R2 reads/writes stay in the existing
  artifact storage owner. One `artifact_transfer_policy.js` value now owns the
  24 KiB MCP response chunk limit across schemas, validation, and storage, with
  an architecture guard against reintroducing copies. Run-state and provider
  recovery remain in the Colab lifecycle owner.
  **Capability ordering (2026-11-29):** the public capability response order
  is now owned by `workloads/registry.json` as unique `capability_order`
  metadata. Sites no longer repeats the five workload IDs in a presentation
  array; new registry entries are automatically included in their declared
  order. The generator validates that every entry has a unique non-negative
  order. The existing response order is preserved.
- **RunPod admission contract (2026-11-28):** transport verification and
  workload admission now share one `runpodAdmissionBlocker` decision across
  capability projection, plan creation, and submission. The dispatcher no
  longer owns provider admission rules, and the plan boundary blocks before
  D1/provider access when called directly. This does not change current
  admission values or enable the provider.
- **MAP account gate:** ADR 0013 adds a separate L4 Workspace evidence contract
  to prevent the Sites reservation from being mistaken for the actual Modal
  account cap. The candidate rejects a MAP monthly configuration above $1 and
  binds/rechecks the exact account evidence at submit. This evidence remains
  operator-supplied and does not replace verification of the provider-side
  usage limit.
- **Work:** extend the canonical contract only for concrete cross-runtime
  needs: quote/quota freshness, task compatibility, cancellation and cleanup
  evidence. Avoid static catalog fields that no consumer enforces. Generate
  client/server constants where runtime parity is required.
- **Done when:** adding/removing a provider or workload requires one canonical
  definition plus its adapter implementation and acceptance evidence

- **Progress (2026-11-28):** added a Worker HTTP integration test for protected
  resource and authorization-server discovery, DCR, consent-page creation,
  and rejection of a bearer header at the token endpoint. OAuth module tests
  cover the full local PKCE/owner-binding/token lifecycle. A current-schema
  HTTP integration case now mints real OAuth access tokens for two independent
  clients through the linked GitHub-owner flow, calls the same MCP Worker as
  the ChatGPT identity, and verifies identical tools and owner-filtered run
  history. Revoking one client grant leaves the other usable. This is local
  end-to-end protocol evidence, not a deployed external-client

**Progress:** owner-selected source inspection/error projection now lives in
`worker/training_inspection.js`; registration, plan, submit, status/cancel and
bounded result routing live in `worker/training_tools.js`. The MAP repository
slug is centralized in `training_source.js`. Historical checkpoints measured
2,333 and 2,175 lines before later lifecycle and transport extractions; the
entrypoint was subsequently reduced to 397 lines and is 147 lines at source
checkpoint `eaf3b678`. Provider-specific Colab OAuth,
external-MCP OAuth, and the shared GitHub owner-proof callbacks now have
dedicated route modules. Stable MCP tool error projection now has its own
contract module. The 2026-11-28 RunPod policy review moved admission decisions
from the MCP dispatcher to a shared provider policy consumed by capability,
plan, and submit domains. Remaining A7 work is to review dispatcher/domain
coupling and retain the current boundary unless a concrete contract can absorb
complexity without duplicating transport behavior.
`experiment_capabilities.owner_selected_training` now advertises the custom
GitHub journey, current connection/adapter/admission gates, no paid fallback,
and the fact that registration IDs are agent-carried internals. Prepare and
status only advertise submit when both admission and the provider adapter are
configured. Training inspection and preview share one owner-runtime config
projection so an admitted profile is not mislabeled as disconnected. Sites and
Modal adapter readiness use the same versioned JSON conformance cases and canonical
profile fingerprint to catch drift in independently validated runtime/quote
bounds before owner-selected runs consume authorization or monthly budget. See
[ADR 0003](decisions/0003-owner-training-profile-readiness.md). The rest of the
  worker/router decomposition remains open. In the latest batch, exact
  environment-bound experiment validators and registered-input normalization
  moved to `worker/experiment_input_contract.js`, reducing the entrypoint by
  211 lines while keeping the existing MCP schemas and runtime behavior.
  Owner-scoped repository token issuance also moved behind the GitHub
  connection module. Runtime cryptographic random generation is now owned by
  `worker/secure_random.js`; OAuth states, authorization challenges, provider
  nonces, idempotency keys, and AES-GCM IVs use that shared bounded contract.
  The Worker architecture check rejects direct `crypto.getRandomValues`
  calls outside that owner module. Canonical byte-to-hex encoding is owned by
  `worker/hex.js` and used for digests, HMACs, artifact IDs and random tokens;
  the same architecture check rejects local byte-to-hex loops.

**Progress (2026-11-28):** immutable training lane limits and MAP defaults now
have one authority in `worker/training_policy.js`; owner-selected Modal runtime
configuration is normalized by `worker/training_runtime_profile.js`. The MCP
and input-contract modules no longer import the training plan orchestrator to
read policy constants. The Worker architecture check now rejects direct
contract-to-plan dependencies. This improves the provider boundary. Owner-
selected Modal and Colab source lanes were merged via PR #70; current
deployment and admission remain release-state questions in
[Project status](../STATUS.md).

**Progress (2026-11-28):** the ordinary custom-repository route is now
The default source-run path is now `experiment_capabilities` →
`training_register` → `training_prepare` → `training_submit`. A user-named,
connected repository goes directly to registration; repository listing is
reserved for ambiguous requests or an unselected repository. Prepare validates
the same immutable manifest and dependency lock as inspection/preview while
also checking the current provider, GPU, runtime, quote and budget. Inspection
and preview remain optional for diagnostics or plan-only requests. This avoids
duplicate source and provider reads in the ordinary run path.

**Progress (2026-11-28):** authenticated MCP tool-to-domain/provider routing
now lives in `worker/mcp_tool_dispatch.js`. `index.js` retains request parsing,
MCP metadata/scope checks, HTTP routing and response envelopes, then passes the
normalized call and bounded submission callbacks to the dispatch interface.
Unused provider/workload imports and constants were removed from the entrypoint.
The Worker graph remains acyclic and all 178 Sites contract tests pass;
`index.js` is now 397 lines. Colab's provider-specific OAuth setup/callback
handlers live in `worker/google_colab_oauth_routes.js`; external MCP discovery,
registration, consent, token and revocation routes live in
`worker/mcp_oauth_routes.js`; GitHub App and MCP client owner proof flows live
in `worker/github_oauth_routes.js`. Stable errors exposed to MCP callers are
mapped in `worker/mcp_tool_errors.js`, keeping provider-internal messages out
of public results. `worker/mcp_protocol.js` owns protocol negotiation, request
metadata/name validation and per-tool OAuth scope selection. These modules
preserve shared HTTP composition contracts. `worker/mcp_tool_result.js` owns
the schema-v2 tool envelope and protocol-version-specific result projection.

**Progress (2026-11-28):** Colab OAuth setup and callback handlers now live in
`worker/google_colab_oauth_routes.js`; `index.js` supplies the shared HTML
renderer and `escapeHtml` helper. The PKCE cookie, callback origin/path check,
state/code validation, response headers, and public messages are preserved.
All 166 Sites tests pass and the runtime graph is acyclic across 59 modules.
Independent security review found no actionable issues. No Google account,
provider, run, credential, deployment, or admission state was touched.

**Progress (2026-11-28):** external MCP OAuth discovery and HTTP flows now live
in `worker/mcp_oauth_routes.js`; `index.js` retains only GitHub OAuth callback
identity proof needed to bind both the GitHub App and MCP-client flows. OAuth
business rules remain in `mcp_oauth.js`; request parsing is reused from the
Worker. Invalid consent submissions now reliably clear their one-time CSRF
cookie (the old four-argument `htmlPage` call silently ignored its cookie
argument). The full 167-test suite passes and the 60-module graph is acyclic.
Independent security review found no actionable issues. No live OAuth,
provider, deployment, or admission action occurred.

**Progress (2026-11-28):** GitHub App setup and the callback shared with
external MCP owner proof now live in `worker/github_oauth_routes.js`. The route
chooses the existing owner-proof flow from its persisted state, while GitHub
installation verification, OAuth exchange, and MCP authorization state remain
in their respective domain modules. The original PKCE cookie separation and
callback/error behavior are preserved. All 169 Sites tests pass; the 61-module
graph is acyclic. Independent security review found no actionable issues. No
GitHub identity, credential, provider, run, deployment, or admission state was
changed.

**Progress (2026-11-28):** MCP version negotiation, header/metadata matching,
resource-name matching and read-versus-execute scope selection now live in
`worker/mcp_protocol.js`. `index.js` receives either a validated protocol
request or a protocol response before tool routing. The existing supported
versions and scope behavior remain unchanged. All 175 Sites tests pass; the
Worker graph is acyclic across 63 modules. Independent security review found
no actionable issues and confirmed validation runs before dispatch.

**Progress (2026-11-28):** schema-v2 tool result normalization and the
protocol-specific MCP success/error result projections now live in
`worker/mcp_tool_result.js`. Domain tools return their values; the result
module applies the canonical envelope, preserves the 2025-03-26 text-only
compatibility behavior, adds structured content for later versions and the
current protocol's completion metadata, and formats only sanitized error
codes. All 178 Sites tests pass; the Worker graph is acyclic across 64 modules.
Independent security review found no actionable issues. No external service,
provider, or deployment was contacted.

**Progress (2026-11-28):** stable MCP tool error projection now lives in
`worker/mcp_tool_errors.js`. The dispatcher error envelope remains in the MCP
transport, while the error-code authority has a single module-level allowlist
for known domain errors, typed bounded RunPod failures, and the legacy adapter
collapse. Unknown exceptions return only `INTERNAL_ERROR`. All 172 Sites tests
pass; the Worker graph is acyclic across 62 modules. Independent security
review found no actionable issues. Public error strings remain compatible.

**Progress (2026-11-28):** bounded byte collection for external HTTP response
bodies now has one implementation in `worker/http_response_body.js`. GitHub,
Google OAuth/Colab MCP, the source-contract reader, Modal and RunPod clients
retain their own status handling, parsing and public error codes. The shared
reader owns declared/streamed size enforcement, body cancellation and optional
abort handling. The Worker architecture check rejects raw response-stream
readers outside this module. Sites passes 186 tests across 67 acyclic runtime
modules; the exact pushed head and CI are recorded in the progress log.

- **Progress (2026-11-28):** moved the 631-line owner-selected training
  registration integration test out of `index.test.js` into
  `training_registration.integration.test.js`. The test keeps the SQLite/D1
  behavior and assertions; it now owns only the minimal worker environment it
  needs. It is 680 lines at current head. The full suite has grown to 163 tests
  and the Worker graph to 52 modules. Further lifecycle groups and repeated
  fixture shapes still need inventory before introducing shared builders.

- **Progress (2026-11-28):** moved the public anonymous-request challenge and
  OAuth bearer audience/scope HTTP route tests into
  `worker/mcp_request_auth.integration.test.js`. Its local D1 fixture is
  purpose-built for token lookup and empty run listing, so it no longer depends
  on the broad `index.test.js` environment builder. Focused tests pass (2/2),
  the full suite remains 163/163, and `index.test.js` shrank by 48 lines.

- **Progress (2026-11-28):** moved seven owner-scoped run-list and status/result
  HTTP integration cases to `worker/experiment_read_models.integration.test.js`.
  The new file uses a minimal per-case D1 fixture rather than the provider-heavy
  general environment. All seven focused cases and the complete 163-test Sites
  suite pass. `index.test.js` shrank by 201 lines to 2,435 lines; the extracted
  file is 222 lines. Filtering, pagination, provider provenance, terminal
  cleanup state, and cross-owner privacy assertions remain intact.

- **Progress (2026-11-29):** the ChatGPT identity-allowlist denial test now
  lives in `worker/mcp_request_auth.integration.test.js`, beside anonymous,
  OAuth scope/audience, and shared-owner transport cases. It proves rejection
  happens before D1 access. Assertions and request contract are unchanged; the
  general `index.test.js` no longer owns this authentication concern.

- **Progress (2026-11-29):** five Worker integration suites now use the shared
  `test-support/mcp_tools_call.js` helper for the same authenticated JSON-RPC
  `tools/call` envelope. The helper centralizes only request construction;
  each suite retains its own owner identity, tool arguments and assertions.
  It is outside the Worker runtime inventory and does not affect packaging.

- **Progress (2026-11-29):** extracted the embedded SQLite/D1 and authenticated
  MCP setup from the 707-line training registration integration test into
  `test-support/training_registration_fixture.js`. Split the scenario into
  three tests for basic owner-scoped registration, owner-selected GitHub
  source inspection, and MAP plan authorization/budget/cleanup. Every test
  receives a fresh database. The focused file passes 3/3, all 249 Sites tests
  pass, the 86-module Worker graph is acyclic, D1 migration replay/build/artifact
  validation pass, and the fixture stays outside Worker packaging.

- **Progress (2026-11-29):** refreshed `repository-map.md` after A47 so its
  source reference and measured test file sizes match the measured source
  snapshot. The map continues to distinguish source structure from release
  and hosted behavior.

- **Progress (2026-11-29):** the helper now also owns the exact Site-owner
  `tools/call` construction for capabilities, malformed-input and artifact
  integration cases. Six Worker test files share the contract. OAuth bearer
  and protocol-negotiation requests remain locally explicit because their
  transport/authentication contracts differ.

- **Progress (2026-11-29):** `google_colab_operation_store.test.js` no longer
  recreates abbreviated `gateway_delegated_plans` and Colab journal schemas.
  It applies the repository's ordered D1 migrations before inserting its plan,
  so schema constraints and forward changes are part of the test contract. The
  focused tests pass 2/2 and the complete Sites suite passes 253/253; no generic
  SQLite adapter was introduced because adjacent fixtures have different D1
  operations and transaction needs.

- **Progress (2026-11-29):** Colab recovery/cleanup integration cases now also
  use the migrated D1 schema instead of hand-written plan/account tables. The
  lifecycle suite uses `test-support/migrated_sites_database.js`; the focused
  operation-store suite keeps `apply_sites_migrations.js` because its own
  fixture exposes a narrower D1 surface. Focused tests pass 3/3 and the
  complete Sites suite passes 253/253.

- **Progress (2026-11-29):** delegated run-state projection and provider
  adapter store tests also use the same migration-backed SQLite setup. Their
  shortened `gateway_delegated_plans` schemas were removed. Focused read-model
  and adapter-store tests pass 11/11; the full Sites suite remains 253/253.

- **Progress (2026-11-29):** terminal training-state and training-tool tests
  now share `test-support/training_plan_fixture.js` for a migrated
  `training_registrations`/`training_plans` schema, seeded owner plan, and D1
  binding. The two test modules no longer duplicate the terminal-result schema
  or binding adapter. Focused training-state tests pass 7/7; full Sites suite
  passes 253/253.

- **Progress (2026-11-29):** prepared-plan cancellation integration cases now
  use the ordered migration fixture instead of partial handwritten `plans` and
  `runs` tables. Owner cancellation/idempotence and cross-owner denial remain
  covered. Focused cancellation tests pass 7/7 and the full Sites suite passes
  253/253.

- **Progress (2026-11-29):** `test-support/migrated_sites_database.js` now
  owns ordered migration loading and the transactional SQLite D1 test adapter.
  Training-plan and cancellation fixtures share it. Provider-budget reservation
  cases were moved from partial handwritten tables to current migrations,
  exercising production foreign keys and monthly/per-run policy constraints.
  Full Sites tests pass 253/253, migration replay, Worker build, and artifact
  validation pass; the helper remains outside Worker packaging.

- **Progress (2026-11-29):** the training-registration integration fixture now
  uses the complete ordered migration set and shared D1 adapter, removing its
  copied migration list, hand-built provider-budget tables, and duplicate
  adapter. The three registration/source/plan cases pass against current schema
  constraints; the complete Sites suite remains 253/253.

- **Progress (2026-11-29):** Colab operation-store and provider-adapter store
  tests now share the migrated Sites D1 adapter, keeping only their domain
  seeding and assertions local. Five focused tests and the full 253-test Sites
  suite pass; migration replay, build, and artifact validation pass.

- **Progress (2026-11-29):** RunPod lifecycle integration tests now use the
  shared migration-backed D1 adapter. Only their lease-transition fault
  injection remains local. All 13 lifecycle cases and the complete 253-test
  Sites suite pass; migration replay, build, and artifact validation pass.

- **Progress (2026-11-29):** RunPod account-lease tests now use the same
  migrated D1 adapter rather than a duplicated migration loader and binding.
  The three lease tests and all Sites tests pass.

- **Progress (2026-11-29):** Colab lifecycle recovery tests now use the shared
  migration-backed D1 adapter as well. The focused lifecycle case passes; all
  253 Sites tests, D1 forward migration replay, Worker build, artifact
  validation and the 88-module acyclic/reachable architecture check pass.
  Exact-head CI and Project bridge both pass for the source commit. The test
  helper remains outside Worker packaging.

- **Progress (2026-11-29):** GitHub App connection and external MCP OAuth tests
  no longer keep their own selected migration lists or transactional D1
  adapters. The 23 focused OAuth tests and full 253-test Sites suite pass;
  exact-head CI 1174/Project bridge 970 and CI 1175/Project bridge 971 pass.

- **Progress (2026-11-29):** Colab account connection and training submit
  authorization tests now use the same complete migrated DB adapter. Their six
  focused tests and the full Sites suite pass; exact-head CI 1176 and Project
  bridge 972 pass.

- **Progress (2026-11-29):** the Colab hosted-MCP client tests now share that
  D1 fixture, removing the final duplicate one-migration adapter in this
  group. Focused tests pass 5/5; the full Sites suite passes 253/253, migration
  replay, Worker build and artifact validation pass. Exact-head CI 1176 and
  Project bridge 972 pass.

- **Progress (2026-11-29):** migrated the remaining SQLite-backed read-model
  and Worker route tests onto the shared current-schema adapter. All 253 Sites
  tests, migration replay, Worker build, artifact validation, and the 88-module
  reachability/cycle check pass. Source head `c4d534a` passes exact-head CI
  1178 and Project bridge 974.

- **Progress (2026-11-29):** the Worker architecture check now enforces one
  owner for SQLite-backed Sites test databases. No Worker test or other
  test-support module may import `node:sqlite` directly; the current fixture
  remains outside the runtime package. Architectur

- **Progress (2026-11-28):** the loader resolves either the repository
  checkout's Sites-owned runtime or the copy packaged in the Gateway image;
  both Gateway Dockerfiles copy that canonical directory. The five Gateway
  facades replace their `sys.modules` entry with the canonical implementation.
  Added an identity contract test for all five paths to the provider-runtime
  CI workflow, and the full workflow test selection passes locally. This
  confirms no second implementation is being maintained; Gateway callers still
  justify the import facades, so removing them now would spread migration work
  or break callers. T

- **Progress (2026-11-28):** Python core plan, workload, capability,
  lifecycle, and result fingerprints now delegate canonical JSON bytes and
  SHA-256 formatting to `src/gpu_control/canonical_json.py`. A focused
  architecture test prevents those model modules from reintroducing direct
  `json.dumps`/`hashlib.sha256` implementations. The Worker keeps its own
  runtime-local serializer; matching persisted contracts still need
  cross-runtime fixtures before claiming end-to-end normalization.
  Worker signing/fingerprint test fixtures now import the runtime-owned
  `worker/canonical_json.js`; four local serializer copies were removed. The
  Worker architecture check prevents those fixture-local copies from
  returning. A shared byte-vector corpus now exercises the actual Worker and
  Modal adapter encoders for their signed HTTP request contract; the Modal
  runtime's duplicate canonical encoders were consolidated behind
  `modal/canonical_json.py`. Other persisted cross-runtime contracts still
  require their own conformance fixtures. Completion v2/v3 HMAC payloads now
  use the Python core canonical JSON authority; fixed MAC vectors preserve both
  existing wire contracts, and the source guard covers the signing functions.
  RunPod pricing, occupancy, and reconciliation timestamps now share
  `providers/runpod_time.py`; a package-boundary AST test keeps direct parsing
  and duplicate UTC `Z` formatting in that owner. Provider-specific input
  messages remain at their existing call boundaries. Other provider families
  and cross-runtime lifecycle schemas remain open. Persisted execution,
  lifecycle, result, and provider-capture objects now share `json_object.py`
  for duplicate-key rejection and JSON object decoding; their distinct size
  limits and error classes remain owned by each d

- **Progress (2026-11-28):** owner-selected runtime image, hourly/staging
  rates, quote expiry, runtime, and cost/monthly ceilings are parsed only by
  `worker/training_runtime_profile.js`. The training plan consumes that
  normalized object, and the architecture check forbids raw reads elsewhere.
  Focused validation covers configured and missing values. MAP-specific
  source, image, quote, runtime, and monthly settings now have the same
  normalization boundary and guard. The MAP admission flag is parsed at that
  boundary but remains a separate live gate from profile validity. RunPod
  relay readiness now delegates to the provider adapter's full URL, HMAC-key,
  and proxy-token validator, so configuration reporting cannot accept relay
  strings that dispatch will reject. Modal provider-health cooldown policy is
  now owned by `provider_health_policy.js`, and its lifecycle test derives the
  elapsed time from that owner. In the Modal adapter, owner-selected
  admission is also parsed through one literal-true configuration function
  shared by capability status and dispatch. MAP's Modal function entrypoint
  and submit backend now share one parser for the pinned source, image, runtime,
  price, and quote-expiry profile. Other provider configuration still needs
  the wider inventory. Modal packaging tests now enforce those two established
  configuration ownership boundaries with an AST check over runtime modules.
  The Worker Modal CPU Admission flag is also interpreted once by
  `modal_cpu_policy.js`; capability, health, and submit paths consume the same
  fail-closed predicate, and the Worker architecture check rejects direct
  reads elsewhere. Google Colab OAuth callback validation and request matching
  now share `google_colab_connection.js`; the a

**Progress:** `npm test` runs `scripts/check-worker-architecture.mjs`, which
uses the same static Worker import graph as packaging. It checks static in-tree
imports and static re-exports, rejects dynamic imports and entrypoint backedges,
and fails on cycles. Script-level fixtures now guard named/wildcard re-export
edges and reject semicolonless re-export syntax.
The check also enforces that only `runpod_admission.js` reads RunPod's live
completion-transport and admission bindings; a direct read in another Worker
module fails with a local actionable error.
The build copies the modules reachable from `index.js` and fails if a runtime
module is orphaned. This establishes Worker dependency and packaging rules.
Modal runtime packaging tests also build a static import graph across adapter
modules and its packaged provider runtime, reject cycles with a path, and
exercise the cycle failure using a synthetic two-module fixture. Literal
`importlib.import_module` references to in-tree modules are included;
non-literal dynamic imports and the broader legacy Gateway Python service
graph remain outside this check. Cross-runtime schema parity remains open. A D1 migration guard now
compares the branch against its event base and rejects edits, removals, renames,
or insertion before committed history; local regression fixtures cover these
cases and appended migrations. Hosted verification is pending for this change.

**Progress (2026-11-28):** `tests/test_package_boundaries.py` parses the reusable
`src/gpu_control` package and rejects imports from Gateway or the Sites-owned
provider runtime. The root Python suite passes 616 tests and five subtests (one
skipped). The D1 replay test now treats the migration directory as its
authoritative filename inventory and checks only that version prefixes remain
ordered, unique, and gap-free.

**Progress (2026-11-29):** the Python package-boundary suite now asserts that
RunPod evidence timestamp parsing and UTC `Z` formatting have one implementation
in `providers/runpod_time.py`. A regression fails with the offending source
path if a RunPod module reintroduces direct `datetime.fromisoformat` parsing or
UTC formatting.

**Progress (2026-11-29):** execution, lifecycle, result-manifest, and provider
capture decoders now share `gpu_control.json_object`; the AST guard rejects
direct `json.loads` in those four domain modules. Their size limits remain
different because the persisted contracts have different bounded payloads.

**Progress (2026-11-28):** Gateway's legacy Kaggle/Hugging Face deployment
fixture and the Sites registry repeat provider identity, immutable source,
image, resource, and GPU pins. A focused Gateway contract test now checks those
shared facts against the Sites registry. Gateway-specific resource limits,
transport, cleanup, and cost policy remain independently owned because their
meanings and lifecycle differ; the two JSON files are not interchangeable
runtime registries. Retiring or generating the legacy deployment contract is
still gated by A4 and the external-operator decision.

**Progress (2026-11-28):** the legacy Gateway worker image no longer copies a
second Kaggle/ZeroGPU payload tree. The adapter's `provider_runtime` directory
is the actual source consumed by its staging code; Gateway's duplicate payloads
were only read by a stale source test. Tests now inspect the canonical payload,
and Gateway CI runs those payload contracts plus its previously uninvoked
systemd-template tests and syntax verifier. CPU smoke and tiny-LM assets remain
separate because they have independent consumers.

**Progress (2026-11-28):** `validate-artifact.mjs` no longer maintains a
hand-written list of historical migration filenames and SQL fragments. It
verifies that every source migration is copied byte-for-byte into the built
artifact. Schema behavior belongs to the SQLite migration replay tests, which
exercise persisted rows, constraints, provider budget transitions, and
forward compatibility. The complete source history remains protected by the
append-only CI guard above.
The validator also compares the packaged hosting manifest byte-for-byte with
`.openai/hosting.json`, leaving project ID and binding names with one owner.

**Progress (2026-11-28):** read-only provider/workload capability projection
now lives in `worker/provider_capabilities.js`; fixed Modal CPU resource and
cost policy lives in `worker/modal_cpu_policy.js`. The Worker entrypoint now
composes the capability query instead of owning its provider matrix and
owner-training readiness logic. This preserves the current behavior and does
not enable GPU admission or add a provider. The composition root remains large;
next A7 work should extract coherent domain operations with explicit ports,
while the end-to-end external-GPU acceptance and provider security gates stay
separate completion requirements.

**Progress (2026-11-28):** D1/R2 result artifact persistence, cancellation-race cleanup, owner-bound lookup, metadata/checksum verification, and bounded base64 chunk reads now live in `worker/run_artifacts.js`. The entrypoint delegates both Modal result finalization and `experiment_artifact`; a static architecture check keeps direct R2 get/put/delete calls inside this module. Existing artifact identifiers remain readable for stored runs. Focused module tests cover writes, cancellation cleanup, integrity, chunking, and size bounds. `index.js` is now 2,119 lines; the import graph is acyclic across 35 Worker runtime modules.

**Progress (2026-11-28):** fixed registered-workload ID validation and translation to immutable provider plan defaults now live in `worker/registered_prepare.js`. It owns the optional Kaggle-to-ZeroGPU artifact-reference resolution and uses the workload registry as the source for CPU/Kaggle/RunPod/Modal defaults. Existing `experiment_prepare` input and result contracts are unchanged. The entrypoint fell from 2,119 to 2,022 lines from parent `6cc311a`; direct module tests cover fixed defaults and fail-closed unknown IDs.

**Progress (2026-11-28):** owner-authorized Modal health checking now has one
authority in `worker/provider_health_diagnostic.js`. Both `experiment_provider_health`
and `experiment_submit` use the same workspace rate limit, plan one-use gate,
provider probe and persisted readiness result; submit can reuse a successful
plan health check. The existing submit contract is adapted at the caller so its
error codes remain compatible. `worker/index.js` fell from 2,022 to 1,875
lines from parent `30c77fc`; the 37-module graph remains acyclic.

**Progress (2026-11-28):** bounded Modal CPU plan validation, fingerprinting,
owner/idempotency persistence and response projection now live in
`worker/prepare_modal_cpu_plan.js`. The 10-minute single-use human
authorization lifetime has one authority in `worker/human_authorization_policy.js`
shared with the confirmation routes. Provider routing stays in the Worker
dispatcher; CPU plan creation is now its own domain operation. `index.js` fell
from 1,875 to 1,854 lines from parent `36935b3`.

**Progress (2026-11-28):** all Worker production SHA-256 digest generation now
uses `worker/sha256.js`, which defines the text-or-byte input contract and
canonical lowercase hex encoding. PKCE callers use the same byte digest before
base64url encoding. Removed parallel implementations from the entrypoint,
OAuth, provider, artifact and training modules. Known-vector tests cover text,
bytes, the empty digest and invalid input. The worker graph is acyclic across
40 runtime modules; `index.js` is 1,850 lines.

**Progress (2026-11-28):** `worker/experiment_list.js` now owns the shared
read model that merges owner-scoped local and delegated-provider runs, projects
their lifecycle/cleanup evidence, and applies filters and cursors. The MCP
contract and persisted state are unchanged; this reduces dispatch composition
without creating a second provider lifecycle. All 148 Worker tests pass and
the Worker import graph remains acyclic across 41 runtime modules.

**Progress (2026-11-28):** `worker/experiment_status.js` now owns local
owner-scoped run status/result reads, bounded output projection, and provider
sync callbacks for the common Sites ledger. Delegated plans retain their
existing adapter lifecycle and take precedence before this local path. The
Worker dispatcher shrank from 1,752 to 1,707 lines; all 148 Worker tests and
the 42-module acyclic import-graph check pass.

**Progress (2026-11-28):** execution-origin classification now has one
authority in `worker/execution_origin.js`, shared by the run-list and
status/result read models. It accepts only a run-bound cleanup receipt for the
retired local Runner classification. All 148 Worker tests pass and packaging
includes the 43-module acyclic Worker graph.

**Progress (2026-11-28):** `worker/provider_adapter_run_store.js` now owns
owner-scoped delegated-plan lookup, bounded adapter-state persistence and
redaction of private provider handles from MCP responses. Provider submission
policy remains in the orchestrator. Focused storage tests and the complete 151
Worker tests pass; the 44-module import graph is acyclic.

**Progress (2026-11-28):** `worker/local_run_cancellation.js` now owns local
queued/running cancellation transitions and dispatches RunPod cancellation
through its lifecycle adapter. Delegated cancellation remains adapter-owned;
Modal CPU cancellation remains a persisted cooperative request. The shared
151-test suite passes with an acyclic 45-module graph.

**Progress (2026-11-28):** `worker/run_reconciliation.js` now owns recovery
selection and result aggregation for existing delegated and RunPod runs. It
invokes existing lifecycle adapters and never submits new work. The complete
151-test suite, D1 migration check, Worker build and artifact verification
pass; the import graph is acyclic across 46 runtime modules.

**Progress (2026-11-28):** the owner-bound Modal CPU submit workflow now lives
in `worker/modal_cpu_submission.js`. It centralizes exact plan and single-use
authorization matching, health gating, budget reservation, idempotent run
creation and lost-submit recovery behind explicit provider/helper ports. All
151 Worker tests pass; the 47-module graph is acyclic and the packaged artifact
validates.

**Progress (2026-11-28):** Modal CPU status/submit/cancel synchronization,
bounded missing-Sandbox recovery, result verification and artifact finalization
now live in `worker/modal_cpu_lifecycle.js`. The dispatcher composes lifecycle
operations through narrow imports, and provider result trust rules stay with
their provider. All 151 Worker tests, D1 migration checks, build and artifact
validation pass; the 48-module graph remains acyclic. Exact-head CI is pending.

**Progress (2026-11-28):** adapter-backed prepare, authorization, provider
budget/lease claims, submit recovery and existing-run lifecycle routing now live
in `worker/delegated_experiment_lifecycle.js`. The dispatcher supplies the
short-lived Modal account evidence and secure random source, and chooses the
native or delegated lifecycle. This keeps the shared D1 run and authorization
contracts intact for all compatible MCP clients. All 151 Worker tests pass;
the 49-module graph is acyclic; D1 migration, build and artifact validation
pass. Independent Security Review found no actionable findings.

**Progress (2026-11-28):** provider-specific D1 reservation checks now share
the authoritative `worker/provider_budget_policy.js` module with budget
projection and shared Modal reservation construction. Added SQLite-backed
checks for RunPod per-run ceilings, exact retry binding and fail-closed unknown
providers. All 152 Worker tests, migration checks, build and artifact
validation pass; the graph remains acyclic across 49 modules.

**Progress (2026-11-28):** `worker/mcp_request_auth.js` now owns ChatGPT Sites
identity-header interpretation, allowlist resolution, OAuth principal
verification and bearer challenge construction. A static architecture guard
restricts those identity sources to the dedicated request-auth boundary. All
156 Worker tests, migration checks, build and artifact validation pass; the
acyclic Worker graph contains 50 runtime modules. Independent Security Review
found no actionable findings.

**Progress (2026-11-28):** moved public MCP schema/description assertions to
`worker/mcp_tool_contract.test.js`, GitHub source pinning cases to
`worker/training_source.test.js`. `worker/index.test.js` shrank from 3,445 to
3,326 lines at that checkpoint without dropping coverage. At head `ae2f1fc`,
it is 2,435 lines; all 163 Worker tests pass locally and the graph is acyclic
across 52 runtime modules. The 7-test read-model and 2-test request-auth route
slices pass on their own.

**Progress (2026-11-28):** the shared `MAP_TRAINING_CONTROL_PLANE_SHA`
authorization identity now has one Worker binding reader in
`worker/training_security_configuration.js`; capabilities, plan submission,
and Site confirmation routes use that boundary. A static architecture check
prevents direct reads elsewhere. All 163 Worker tests, migration checks,
build, and artifact validation pass; the 52-module graph is acyclic.

## 2026-11-30 — A187: prove Colab runtime and session identity fail-closed behavior

**Finding:** the Colab lifecycle already compares persisted runtime and session
names with the exact IDs derived from the owner-bound run before calling Google.
The SQLite-backed integration suite covered response-loss recovery, cancellation
and missing journals, but did not prove those two cross-run identity guards.

**Change:** added two cases to
`worker/google_colab_lifecycle.integration.test.js`. Each starts from the real
migrated D1 schema, corrupts one persisted provider identity, and invokes the
normal status lifecycle. Both cases assert the stable identity blocker, unknown
cleanup, zero provider requests, unchanged operation state and nonterminal run
state. Runtime behavior and public contracts are unchanged, so no new ADR was
needed. Source commit: `fe45d2d1`.

**Validation:** focused Colab lifecycle integration passes 4/4 tests; the full
Sites suite passes 290/290, including the Worker architecture check (105 modules,
acyclic), generated contract freshness checks and workload registry checks.
`git diff --check` passes. No live Colab request, credential, admission,
deployment or compute was used. All nine exact-head CI checks pass on PR head
`666faa6f`; independent review is not claimed.

## 2026-11-30 — A188: preserve Colab cancellation while fencing a foreign runtime

**Finding:** the status path correctly stopped on a persisted runtime ID that
did not match the run, but the cancellation path has a separate cleanup guard.
It must retain the owner's cancellation intent without ever deleting a runtime
belonging to another run.

**Change:** extended the migrated-SQLite lifecycle case to cancel the same
corrupted runtime record. It verifies `cancelled_at` is persisted, the operation
stays `cleanup_pending`, the response remains uncertain with unknown cleanup,
and no provider call is made. This exercises a distinct entry point without
changing the runtime implementation or public lifecycle contract; no new ADR is
needed. Source commit: `0c04dc75`.

**Validation:** the focused Colab lifecycle integration passes 4/4 tests and
the full Sites suite passes 290/290; the Worker graph is acyclic across 105
modules and generated contract/registry freshness checks pass. `git diff --check`
passes. No Google request, credential, admission, deployment or compute was
used. All nine exact-head CI checks pass on PR head `4341dfa8`.

## 2026-11-30 — A189: serialize Colab execution and preserve untrusted outcomes

**Finding:** a Colab `execute_code` response that arrived but failed receipt
validation left the operation in `execution_pending`. A later status call could
therefore issue the same execution again, even though Colab documents that a
completed execution ID can rerun code. A lost response past the lease is equally
ambiguous: the execution may have completed, so a replay could run it again.
Concurrent status callers also lacked a journal claim to prevent two calls from
racing into `execute_code`.

**Change:** added an owner/run/fingerprint-bound D1 execution lease with
compare-and-set claim, bounded expiry, and stale-owner fencing. Valid provider
responses are persisted before lifecycle processing. Untrusted receipts and
responses lost past the lease are recorded as bounded uncertain outcomes; the
exact run-owned runtime is cleaned up without replaying user code. ADR 0081
records this availability-versus-duplicate-execution boundary. The additive
migration is included in the packaged Site artifact.

**Validation:** focused Colab lifecycle, operation-store, and MCP client tests
pass 14/14; full Sites tests pass 293/293; D1 migration replay, Worker build,
packaged artifact validation, and `git diff --check` pass. No live Colab
request, credential, admission, deployment, or compute was used. Source commit
`4e2873ae` and this architecture record are pushed to PR #72. All nine exact-head
checks pass at `cfd25bcb`: CI `46413158530`, provider/Gateway contracts
`46413158523`, and Project bridge `46413158815`. PR #72 remains open with review
required; independent review is not claimed.

## 2026-11-30 — A190: give artifact capacity checks a focused test owner

**Finding:** `gateway/tests/test_deploy_units.py` mixed systemd deployment
contracts with filesystem-capacity behavior, machine-readable CLI output, and
capacity-event schema validation. The latter form one separately runnable
contract around `deploy/check_artifact_capacity.py`.

**Change:** moved those five tests and their schema/probe imports to
`gateway/tests/test_capacity_monitor.py`. Kept the systemd timer and service
wiring check in `test_deploy_units.py`; added the new file to the existing
provider/Gateway CI job. The duplicate top-level test-name guard includes all
`test_*.py` modules automatically. Runtime code and service configuration did
not change.

**Validation:** deployment-unit, capacity-monitor, and duplicate-module tests
pass 18/18 locally. All nine exact-head checks pass at PR #72 head `479169c6`:
CI `46414360652`, provider/Gateway contracts `46414360718`, and Project bridge
`46414360656`. `git diff --check` passes. No provider, credentials, deployment,
or experiment was involved.

## 2026-11-30 — A191: preserve the RunPod lease-loss boundary

**Finding:** RunPod uses an account-scoped D1 lease as the authority for
provider reconciliation and cleanup. If that row is lost while the owner-bound
run still says `running`, reconstructing a lease from the provider job ID could
race another allocation or claim cleanup without its generation and evidence.

**Change:** added a SQLite-backed fault-injection case that removes the active
lease row while retaining its run and provider job ID. It verifies the stable
`RUNPOD_ACCOUNT_LEASE_MISSING` failure, no provider receipt/status/cancel call,
no replacement submit, and no mutation of the still-running D1 record. Existing
error mapping already exposes that bounded code. Recovery from actual journal
loss remains an explicit manual reconciliation case; the test does not pretend
to restore missing evidence.

**Validation:** focused RunPod lifecycle and MCP error tests pass 19/19 locally;
the full Sites suite passes 294/294; `git diff --check` passes. No provider
request, credential, deployment or experiment was used. Source commit
`2c73ee89` is pushed to PR #72. All nine exact-head checks pass at
`2c73ee89683f0252c64b31f7c598c3259c4bec53`: CI `46415129073`, provider/Gateway
contracts `46415128835`, and Project bridge `46415128911`. PR #72 remains open
with review required; independent review is not claimed.
## 2026-11-30 — A192: isolate Gateway readiness contracts

**Finding:** `gateway/tests/test_http_auth.py` mixed MCP request authentication
and OAuth transport behavior with liveness/readiness, worker freshness,
artifact-storage, and local CPU admission checks. Gateway CI did not include
this module, so neither contract group was exercised by the provider/Gateway
job.

**Change:** moved the readiness and local CPU admission cases into
`gateway/tests/test_readiness.py`; the authentication module now owns only
HTTP/MCP/OAuth request contracts. Added both test modules to the provider/Gateway
CI invocation. No application code, endpoint, schema, or external behavior
changed.

**Validation:** authentication, readiness, and duplicate-module contract tests
pass 34/34 locally. `git diff --check` passes. Source commit
`d236b0d2a106b1aaab41035eea8ea648dcff2f6d` and architecture-record commit
`c2a8207e632efd81b9ec2525736327abe3ac7405` are pushed to PR #72. All nine
exact-head checks pass at `c2a8207e`: CI `46416297437`, provider/Gateway
contracts `46416297459`, and Project bridge `46416297533`. No provider,
credential, deployment, or experiment was involved.
## 2026-11-30 — A193: put core Gateway boundary contracts in CI

**Finding:** a repository/workflow comparison found Gateway contract modules
for heartbeat freshness, trusted-proxy client identity, provider admission,
and extension composition that were not selected by `gateway-ci.yml`. Those
tests cover core safety and modular-extension boundaries, so omission meant
they could regress without a CI failure.

**Change:** added `test_health.py`, `test_client_ip.py`, `test_registry.py`, and
`test_extensions.py` to the in-process Gateway API contract job. No application
code or runtime behavior changed. The architecture backlog now describes the
actual CI split and its explicitly selected subset rather than claiming the
Gateway service had no CI coverage.

**Validation:** the four focused modules plus the duplicate-module guard pass
26/26 locally; `git diff --check` passes. Source commit
`b962a1150cc92907bec3e86ad80ecdae7162a245` passes all nine exact-head PR checks:
CI `46417077225`, provider/Gateway contracts `46417077035`, and Project bridge
`46417077068`. PR #72 is open and still requires review. No provider,
credential, deployment, or experiment was involved.
## 2026-11-30 — A194: cover signed run evidence and free inventory in CI

**Finding:** the Gateway had contract tests for verifying signed candidate
receipts, detecting tampered persisted run results, signing/freshness-checking
provider observations, and withholding free-provider candidates when quota is
unknown or over quota. None were part of the explicit Gateway CI test list.
These boundaries determine which results and resource options agents may trust.

**Change:** added `test_candidate_receipts.py`,
`test_candidate_result_read.py`, `test_provider_evidence.py`, and
`test_free_provider_inventory.py` to the in-process Gateway API contract job.
No runtime code or external behavior changed.

**Validation:** the four focused modules and duplicate-module guard pass 36/36
locally; `git diff --check` passes. Source commit
`791268da83f95ed07993e4167121dc4683a90555` passes all nine exact-head PR checks:
CI `46417850307`, provider/Gateway contracts `46417850022`, and Project bridge
`46417850066`. PR #72 remains open and requires review. No provider,
credential, deployment, or experiment was involved.
## 2026-11-30 — A195: share the Gateway signed-authorization codec

**Finding:** paid-execution and provider-credit verifiers own distinct
authorization policies, but each independently validated the same bounded flat
JSON shape, loaded Ed25519 PEM keys, decoded the same URL-safe signature shape,
and verified signatures. This duplicated trust-boundary implementation could
drift while both boundaries decide which agent-visible execution may proceed.

**Change:** added `gpu_gateway.signed_authorization` as the sole owner of the
shared bounded canonical envelope and Ed25519 verification contract. Both
domain verifiers delegate to it and preserve their existing public error types.
Their issuers, audience and claim schemas, paid-vs-credit cost rules, provider
bindings, revocation policy, and admission wiring remain distinct. ADR 0082
records this boundary. The Gateway import graph remains acyclic at 41 modules
and 103 edges.

**Validation:** the shared codec, paid and credit bridge, coordinator, store,
and duplicate-module tests pass 69/69 locally. The complete Python package
boundary suite passes 18/18; the Gateway graph is acyclic and the Sites Worker
architecture guard passes across 105 modules. `git diff --check` passes. Source
commit `23587a5a56faf3e4fe3fe63e71c8c2e5c75f7240` plus follow-up architecture
guard fix `fb943868faa4a31032014de6cf0d3d73840b9b91` are pushed to PR #72. All
nine exact-head checks pass at `fb943868`: CI `46420064549`, provider/Gateway
contracts `46420064558`, and Project bridge `46420064631`. PR #72 remains open,
unmerged, and review-required. No provider, credential, deployment, or
experiment was used.

## 2026-11-30 — A196: give custom-training handles one parser

**Finding:** the owner-selected Modal backend and lifecycle module duplicated
the same deterministic Sandbox-handle validator. The lifecycle also carried a
third inline copy for newly created handles. This made one persistent identity
contract depend on multiple regex readers.

**Change:** added `custom_training_handles.require_custom_training_handle` as
the sole owner of `custom-training-<32 lowercase hex>` syntax and its stable
error. The backend and lifecycle now delegate to it; the direct copies are
removed. Stage-Sandbox names remain a distinct identity contract. CI selects a
focused shape and ownership guard in both the main and provider/Gateway jobs.
ADR 0083 records the boundary.

**Validation:** focused handle/backend/lifecycle/dependency/packaging tests
pass 50/50; the Gateway test-selection contract passes 1/1, and
`git diff --check` passes. Source `9815931b1d6d3f28bc0f4a018570ed3074fb17c7`
passes all nine exact-head checks: CI `46422166309`, provider/Gateway
contracts `46422166380`, and Project bridge `46422166473`. The initial
independent Codex review found a P2 public-state leak in the existing submit
observation path; A197 below fixes it. No provider, credential, deployment, or
experiment was used.

## 2026-11-30 — A197: map internal dispatch claims to public queued state

**Finding:** while the Modal worker had not started, its durable journal state
`claimed` was returned directly from status and cancellation observations. The
Sites Worker correctly rejects states absent from the public lifecycle
contract, so this normal startup window surfaced as
`GATEWAY_DELEGATION_INVALID_RESPONSE`.

**Change:** the Modal submission boundary now projects only its internal
`claimed` state to public `queued`. The journal remains `claimed` until the
worker transition, and unknown state values remain unchanged so Sites can
reject them. Added status/cancel regression cases on the producer and an
explicit rejection case on the Worker consumer.

**Validation:** Modal submission/packaging tests pass 26/26; Worker delegated
run-store tests pass 5/5 and delegated lifecycle integration tests pass 7/7;
`git diff --check` passes. Source
`e457987efc7803bf721e3d6c908d392b08cfe81d` passes all nine exact-head checks:
CI `46422873986`, provider/Gateway contracts `46422873844`, and Project bridge
`46422874020`. Independent Codex review of this exact head reports no findings;
the prior P2 is resolved. PR #72 remains open and unmerged. No provider,
credential, deployment, or experiment was used.

# 2026-11-30 — A198: give RunPod Pod ID validation one owner

The REST v1 and v2 clients each rejected empty or whitespace-containing Pod
IDs and URL-encoded valid IDs before placing them in a request path. Added
`providers.runpod_pod_id.encode_runpod_pod_id` as the sole owner of those
shared mechanics. Both clients provide the existing `RunPodV2Error` factory,
preserving the public error contract while keeping API-version behavior local.
An AST regression test guards against restoring local parsers; ADR 0084 records
the boundary.

Validation: package-boundary, Pod ID owner, RunPod v1/v2, and reconciliation
tests pass locally; `git diff --check` passes. Source commit
`0f99ca9cc33fca9ffa3c48abde16b1905b90c166` is pushed to PR #72 and passes all
nine exact-head checks: CI `46424663692`, provider/Gateway contracts
`46424663664`, and Project bridge `46424663637`. Independent Codex review of
that exact head found no major issues. No provider, credential, deployment, or
experiment was used.

# 2026-11-30 — A199: give RunPod's default clock one owner

Five RunPod provider boundaries duplicated `datetime.now(timezone.utc)` for
their default clock. Added dependency-free `providers.runpod_clock.utc_now` and
migrated the v1/v2 adapters, S3 result client, and live-create authorization
check. Explicitly injected clocks remain unchanged, and the leaf avoids the
RunPod API error import cycle. ADR 0085 records the ownership boundary.

Validation: all RunPod and Python package-boundary tests pass locally, as does
`git diff --check`. Source `1cf71d6d0e54b2c67a0c9c98b1eb0b912a1e4d89` is pushed
to PR #72. All nine exact-head checks pass: CI `46426112061`, provider/Gateway
contracts `46426112675`, and Project bridge `46426112190`. Independent Codex
review of the exact source head found no major issues. No provider, credential,
deployment, or experiment was used.

# 2026-11-30 — A200: remove RunPod timestamp forwarding facades

Pricing, account occupancy, and Pod reconciliation wrapped shared timestamp
formatting/validation in helpers that supplied only fixed field names; three
also aliased `require_utc` under local private names. Removed those no-op
forwarders and changed callers to invoke the established `runpod_time` codec
directly. Keep provider-specific timestamp parse adapters and their distinct
error messages because those enforce real boundary contracts. ADR 0086 records
the deletion boundary.

Validation: the full Python test suite passes locally, with the repository's
single existing skip; `git diff --check` passes. Source
`e1d4133e19e585110e4f442ca67780a765aec2fa` is pushed to PR #72. Exact-head CI
and independent Codex review are pending. No provider, credential, deployment,
or experiment was used.

# 2026-12-01 — A209: give the shared RunPod lifecycle a version-neutral owner

Renamed the shared lifecycle base to `RunPodAdapter` and its common exception
to `RunPodAdapterError`. REST v1 and V2-current adapters now inherit the
provider-neutral base directly. Preserved `RunPodV2Adapter`, the V1/V2 error
names, and their identity/compatibility relationships at the public package
boundary. REST-specific clients, payloads, and price evidence remain
version-owned. ADR 0093 records the boundary and compatibility requirement.

Validation: `uv run --locked pytest` passes (712 passed, 1 skipped, 5 subtests);
targeted RunPod adapter/reconciliation/listing and Python package-boundary tests
pass. `git diff --check` passes. Source
`975b44c462dfdac5e551567738e3ee8185f7e6a6` and documentation commit
`5a7875d56ae9207388f2628842b5b292a6934ef1` are pushed to PR #72. All three
exact-head checks pass for both commits: source CI `46448291335`,
provider/Gateway `46448291292`, Project bridge `46448291564`; documentation CI
`46449820794`, provider/Gateway `46449820883`, Project bridge `46449820782`.
No provider, credential, deployment, budget, admission, or experiment was used.

# 2026-12-01 — A210: give shared RunPod errors a provider-neutral owner

Moved the canonical error class to `runpod_errors.py`. Shared provider modules
now raise and catch `RunPodError`; `runpod_v2.RunPodV2Error` remains the same
class object as a compatibility alias. Added a package-boundary AST check that
prevents provider modules from importing the versioned error symbol, plus an
identity regression test. REST clients, wire payloads and status translation
remain in their respective modules. ADR 0094 records the ownership decision.

Validation: `uv run --locked pytest` passes (714 passed, 1 skipped, five
subtests); `python -m compileall -q src/gpu_control/providers` and
`git diff --check` pass. Source `5b9541e12113edda1bfb21ee9149ae33416c7c63` is
pushed to PR #72. All three exact-head checks pass: CI `46450906694`,
provider/Gateway `46450905865`, and Project bridge `46450905916`. No provider,
credential, deployment, budget, admission, or experiment was used.
Documentation commit `381738a528e66b8a1eee859eeeb0ba8f00108c37` also passes all
three exact-head checks: CI `46451587710`, provider/Gateway `46451587702`, and
Project bridge `46451587653`.

# 2026-12-01 — A211: type the shared RunPod lifecycle against a neutral client

Added the structural `RunPodClient` protocol for the create/get/terminate
operations consumed by the common lifecycle. The shared base now depends on
that normalized interface; the V1 and V2-current adapters retain their
concrete client types. Runtime conformance tests cover both clients and an AST
guard prevents the shared base from importing the V2 HTTP client directly.
ADR 0095 records the boundary.

Validation: `uv run --locked pytest` passes (716 passed, 1 skipped, five
subtests); focused RunPod and package-boundary tests pass, as do provider
compilation and `git diff --check`. Source `be69342be778fae6aebc385cb0a9cde1d193a860` is
pushed to PR #72. All three exact-head checks pass: CI `46452251615`,
provider/Gateway `46452251549`, and Project bridge `46452251489`. No provider,
credential, deployment, budget, admission, or experiment was used.

Documentation commit `1a64f4113b8044c119a5e28a32bc33432a9560da` also passes all
three exact-head checks: CI `46452617792`, provider/Gateway `46452619142`, and
Project bridge `46452617648`.

# 2026-12-01 — A212: move shared RunPod evidence and status out of REST v2

Moved the shared `PublishedImageEvidence` and `RunPodCompletionLaunch` values
to `runpod_contracts.py` and normalized Pod status translation to
`runpod_status.py`. REST v1 and the shared lifecycle now import those neutral
owners directly. `runpod_v2` retains identity-preserving class and function
aliases for existing imports. Added static boundary and identity regression
checks. ADR 0096 records the scope.

Validation: `uv run --locked pytest` passes (718 passed, 1 skipped, five
subtests); focused RunPod and package-boundary tests, provider compilation,
and `git diff --check` pass. The reusable core graph is acyclic at 50 modules
and 189 edges. Source `1e41e0f7bb5a1235e2af406e7f4143ca7c97de46` is pushed to
PR #72. All three exact-head checks pass: CI `46453253479`, provider/Gateway
`46453253492`, and Project bridge `46453253440`. No provider, credential,
deployment, budget, admission, or experiment was used.

Documentation commit `871e6f85ca56c3b5d05fe593db7279168fe88d32` passes all
three exact-head checks: CI `46453791907`, provider/Gateway `46453792076`, and
Project bridge `46453791868`. Follow-up `285d6777a4235cdf293312ab910bebe8728650c3`
restores the pre-refactor validation error text and adds an exact wording
regression; its full Python suite passes (719 passed, 1 skipped, five
subtests). Its exact-head checks pass: CI `46454228181`, provider/Gateway
`46454228290`, and Project bridge `46454228315`.

# 2026-11-30 — A201: start the Colab execution lease at dispatch

**Finding:** exact-head Codex review of A200 found that the Colab execution
claim used the request-start timestamp. A slow runtime/session startup could
consume most of the 630-second lease before `execute_code` began, allowing a
concurrent status request to expire the active claim and delete its runtime.

**Change:** the Colab lifecycle now samples its clock at state transitions,
claims immediately before `execute_code`, and samples again after the provider
response before persisting it. Existing numeric time injection remains
supported; a clock-function seam enables deterministic elapsed-time tests. ADR
0087 records the timing contract.

**Validation:** the full Sites suite passes 295/295 locally, including a
regression simulating 500 seconds of provisioning followed by 131 seconds of
execution; architecture graph, contract generation checks, and `git diff
--check` pass. Source `2dbc574adf4a32b54ba5d7525aa306d44c4d0d18` is pushed to PR
#72. Exact-head CI is queued (CI `46429371870`, provider/Gateway contracts
`46429371755`, Project bridge `46429371902`); follow-up Codex review is
complete with no findings for the exact source head. A200's exact-head CI also
remains queued. No provider, credential, deployment, budget, admission, or
experiment was used.

# 2026-11-30 — A202: remove identical Colab operation reread branches

The runtime-create transition selected between two identical reads of the
owner-bound operation journal based on the compare-and-set result. Removed the
meaningless branch; the unconditional read still reconciles either a successful
transition or a concurrent winner. This is a control-flow cleanup only, with
no lifecycle contract change.

Validation: the full Sites suite passes 295/295; D1 migration replay, Worker
build (105 reachable runtime modules), artifact validation, and
`git diff --check` pass. Source commit is pushed to PR #72; exact-head CI is
queued and exact-source Codex review is pending. No provider, credential,
deployment, budget, admission, or experiment was used.

# 2026-11-30 — A204: normalize shared workload source identity

The Kaggle training and Hugging Face evaluation workloads share one Orbitune
repository and immutable commit. Added a canonical `sources.orbitune` record
to the workload registry and changed both workloads to reference it by ID.
The registry generator validates references and source syntax, then expands
the record into the existing Worker and Modal runtime contract. The Modal
adapter derives its pin from the generated registry, and standalone provider
templates render source identity markers during trusted staging. The staging
boundary rejects unregistered SHAs and verifies the exact checkout commit.
Gateway compatibility tests resolve the normalized record before comparing
the expanded provider contract. ADR 0089 records the authority and
compatibility boundary.

Validation: focused Modal runtime/adapter/packaging tests pass (52 tests); the
focused Gateway workload suite passes (10 tests); the full Sites suite passes
(295/295), Worker graph is acyclic across 105 reachable modules, Worker build
and artifact validation pass, and `git diff --check` passes. Source
`09e400d0441d1710255cceac0a056a6c89ddbf6b` is pushed to PR #72. All three
exact-head checks pass: CI `46436150930`, provider/Gateway contracts
`46436150910`, and Project bridge `46436150939`. Exact-head Codex review found
no major issues. No provider, credential, deployment, budget, admission, or
experiment was used.

# 2026-11-30 — A203: remove the duplicate Modal lifecycle-state module

The shared lifecycle-state JSON generator emitted identical Python modules at
the Modal root and in `provider_runtime`. Repository search showed the root
copy was only imported by `provider_adapter_core.py`, which already depends on
the packaged runtime namespace for its artifact contract. Moved that import to
the `provider_runtime` copy, removed the root generated artifact and generator
target, and added packaging assertions that the adapter consumes the remaining
module and the obsolete path stays absent. ADR 0088 records the package-boundary
decision.

Validation: the focused Modal adapter/runtime/packaging set passes (51 tests);
the complete Sites suite passes 295/295; Worker build and artifact validation
pass; generator check and `git diff --check` pass. Exact-head CI `46432449046`,
provider/Gateway contracts `46432449176`, and Project bridge `46432449061` all
pass; exact-source Codex review found no issues. No provider, credential,
deployment, budget, admission, or experiment was used.

# 2026-11-30 — A205: give registered source SHA validation one owner

Centralized the registered Orbitune commit check in
`_require_registered_source_sha` inside the existing staging module. Kaggle
staging, ZeroGPU staging, and standalone source-marker rendering all use the
same validator; checkout cleanliness, exact Git HEAD, and tracked-file checks
remain in staging because they answer separate integrity questions. ADR 0090
records the boundary.

Validation: focused Modal runtime/adapter/packaging tests pass (52 tests),
focused Gateway workload tests pass (10 tests), and `git diff --check` passes.
Source `caf6746838cda332b6e918c76913bf8da4771c3f` is pushed to PR #72. All
three exact-head checks pass: CI `46437743877`, provider/Gateway contracts
`46437743741`, and Project bridge `46437743801`. Exact-head Codex review found
no major issues. No provider, credential, deployment, budget, admission, or
experiment was used.

# 2026-11-30 — A206: give Modal Git commit SHA syntax one owner

Moved repeated lowercase 40-hex Git commit checks into
`provider_runtime.git_commit.is_git_commit_sha`. The Modal control endpoint,
MAP and owner-selected training path, Kaggle/Hugging Face runtime, and canary
now share this syntax owner while retaining their provider-specific errors and
independent authorization, registry membership, and checkout-integrity checks.
The MAP training image explicitly packages the helper with
`map_training_configuration`. The generated cross-runtime artifact contract
and isolated ZeroGPU payload retain their own required representations. ADR
0091 records these boundaries.

Validation: the focused Modal test selection covering training plan/fetch/
staging, canary, provider runtime, adapter core and packaging passes; the full
Sites suite passes 295/295; Worker architecture is acyclic across 105 modules;
Worker build, artifact validation, Python compilation and `git diff --check`
pass. The repository-defined Modal/MAP selection was also run with pinned
Modal 1.6.4 and pytest 9.0.2; the provider/Gateway test selection was run with
the workflow's requirements. All pass. At documentation candidate
`2a32f348ee1e2a026e86a4d09ffc7b2eb84cb642`, exact-head CI `46441489773`,
provider/Gateway contracts `46441489705`, and Project bridge `46441489647` all
pass. Source `6b7e7bebe65ed5e65c4e584b0504f3bde4512397` is pushed to PR #72. No
independent review is claimed. No provider, credential, deployment, budget,
admission, or experiment was used.

# 2026-11-30 — A207: check Modal commit syntax against shared vectors

Extended the Modal provider-runtime regression to consume the existing
`lowercase-hex-vectors.json` `commit-sha-20-bytes` cases. The same accepted and
rejected commit boundary inputs now exercise the Worker schema, Python control
plane, and isolated Modal validator, so separate deployment packages cannot
silently diverge on width, uppercase hex, non-hex characters, or trailing
newlines. ADR 0091 records the cross-runtime conformance check.

Validation: the focused Modal provider-runtime/packaging tests pass; the full
Sites suite passes 295/295; Python compilation and `git diff --check` pass.
Source `e52c972112b9a562ee83e7027e65400e2e3a7a39` is pushed to PR #72. All
three exact-head checks pass at documentation candidate
`77a728ceb8445fb4c86f724b83105fad24cffc21`: CI `46443938828`, provider/Gateway
contracts `46443938865`, and Project bridge `46443938833`. No provider,
credential, deployment, budget, admission, or experiment was used.

# 2026-12-01 — A208: give Colab run-owned resource naming one authority

Moved the deterministic runtime/session ID and resource-name builders into
`google_colab_mcp_contract.js`, beside the provider's accepted-name validators.
Colab create, recovery, persisted-identity checks, and cleanup now use that
single source. Added a static architecture guard against reintroducing the
formatting in the lifecycle module and literal expected-value tests that also
pass the existing provider validators. ADR 0092 records the boundary and
unchanged persisted names.

Validation: focused Colab lifecycle and contract tests pass 11/11; all Sites
tests pass 296/296; Worker architecture remains acyclic across 105 modules;
Worker build, artifact validation, and `git diff --check` pass. Source
`e2621304c4e07805f5a375a43e6ef5d45b52d665` is pushed to PR #72. Exact-head
CI `46445184082`, provider/Gateway contracts `46445184132`, and Project bridge
`46445184401` all pass. No provider, credential, deployment, budget, admission,
or experiment was used.
# 2026-12-01 — A223: separate Sites delegated operations and lease ownership

Moved delegated status, cancellation, and artifact routing from
`delegated_experiment_lifecycle.js` into `delegated_experiment_operations.js`,
leaving prepare and submit in the lifecycle module. Centralized every
`modal_gpu_active_lease` mutation in `modal_gpu_active_lease.js`; both modules
call its focused transition operations, and the architecture guard enforces
the table's single writer. Existing tool routing and persisted plan behavior
remain unchanged.

Validation: all 296 Sites Worker tests pass; architecture and generated
contract checks pass; Worker graph is acyclic across 107 modules and 400 edges;
`git diff --check` passes. Source `f32dbbf537d87869bc3876e5759a4831852472f0`
is pushed to PR #72; all nine exact-head checks pass (Project bridge, Trusted
reference container, gateway API/Postgres contracts, Python 3.11/3.12/3.13,
gateway, and Sites Worker/D1). No provider, credential, budget, admission,
deployment, or experiment changed. See ADR 0106.
# 2026-12-01 — A224: give Sites experiment routing a feature boundary

Moved experiment tool membership, provider selection, and lifecycle routing
from `mcp_tool_dispatch.js` into `experiment_tool_dispatch.js`. The MCP
dispatcher retains authentication, GitHub/Colab/training family dispatch, and
delegation into the experiment feature. The owner-selected source-token
resolver is constructed once at the authenticated boundary and passed into
training and experiment paths. Added architecture checks that keep individual
experiment branches and provider selection out of the transport dispatcher.

Validation: all 296 Sites Worker tests pass; architecture and generated
contract checks pass; Worker graph is acyclic across 108 modules and 402 edges;
`git diff --check` passes. Source `92847ac498a11f79d8528153f2657264abea4d63`
is pushed to PR #72; all nine exact-head checks pass. No provider, credential,
budget, admission, deployment, or experiment changed. See ADR 0107.
# 2026-12-01 — A225: separate Sites MCP OAuth client registration

Moved public OAuth client registration, per-IP/global registration quotas,
client ID and redirect URI validation, and OAuth discovery metadata from
`mcp_oauth.js` into `mcp_oauth_client_registry.js`. Consent, GitHub identity,
PKCE authorization-code exchange, refresh-token rotation, revocation, and
bearer authentication remain in the authorization/token protocol module.
Migrated route and test imports to the new owner and added a guard preventing
the protocol module from mutating the client registry or its quota ledger.

Validation: all 296 Sites Worker tests pass; architecture and generated
contract checks pass; Worker graph is acyclic across 109 modules and 406 edges;
`git diff --check` passes. Source `3090049db12572c325472b78889b324a962a42ae`
is pushed to PR #72; all nine exact-head checks pass. No provider, credential,
budget, admission, deployment, or experiment changed. See ADR 0108.
# 2026-12-01 — A226: give GitHub installation access one verifier

The GitHub OAuth completion path and later owner repository discovery each
implemented pagination of `/user/installations/{id}/repositories`, the same
500-row/page-size bounds, row identity validation, duplicate rejection, and
complete-result check. Moved this behavior into
`listUserAccessibleInstallationRepositories`; both security-sensitive call
sites now use that one verifier. Added boundary tests for pagination,
incomplete counts, duplicate identities, malformed names, over-limit results,
and invalid installation IDs, plus a static guard against restoring local
copies.

Validation: all 303 Sites Worker tests pass; architecture and generated
contract checks pass; Worker graph is acyclic across 110 modules and 409 edges;
`git diff --check` passes. Source `eed41d87466bac75770d2bca3b8ace6a4be75449`
is pushed to PR #72; all nine exact-head checks pass. No provider, credential,
budget, admission, deployment, or experiment changed. See ADR 0109.

# 2026-12-01 — A227: give Gateway experiment contracts and readiness a boundary

Moved strict request models and the versioned response-envelope builder into
`experiment_api_contracts.py`, which MCP protocol schema discovery now imports
directly. Moved the owner-scoped capabilities projection into
`experiment_capabilities.py`; `experiment_api.py` remains the operation
facade and preserves its `invoke` entry point and imported schema names.
Added focused architecture checks for the new owners and updated the one test
that imported provider selection through the API facade to use its canonical
module.

Validation: Gateway tests pass (587 passed, 26 skipped); Python core/Gateway
package-boundary tests pass (29 passed); compileall and `git diff --check`
pass. Gateway's statically imported graph remains acyclic at 48 modules and
137 edges. Source `8b077789` is pushed to PR #72 and passed 9/9 exact-head
checks. The GitHub page showed 0/9 checks started on documentation commit
`02a69cb8` when refreshed. No provider, credential, budget, admission,
deployment, or experiment changed. See ADR 0110.

# 2026-12-01 — A228: give Gateway provider-observation persistence one owner

Moved signed observation persistence, monotonic version replacement, stored
digest/index integrity checks, and current-signature reads from the general
`Store` into `ProviderObservationStore`. The collector and provider selector
now use its focused `read`, `write`, and `read_verified` interface. The
repository reuses `Store.transaction`, preserving SQLite writer serialization
and PostgreSQL transaction semantics. Removed the old `Store` methods after
repository-wide caller search; migration schemas and provider-evidence signing
remain distinct owners. Added a static architecture guard.

Validation: Gateway suite 588 passed, 26 skipped; Python core/Gateway package
boundary suite 29 passed; Gateway's AST graph is acyclic at 49 modules/139
edges; compileall and `git diff --check` pass. Source `ca1332c9` is pushed to
PR #72 and exact-head checks pass: Gateway run `46482093858`, Project bridge
run `46482093893`, and CI run `46482094285`. No provider calls, credentials,
budget, admission, deployment, or experiment state changed. See ADR 0111.

# 2026-12-01 — A243: expose the accumulated refactor as a review stack

PR #72 had grown to 457 commits and 548 changed files (34,663 additions /
15,679 deletions), beyond GitHub's 300-file PR diff limit. Preserved its
existing head and exposed the linear history as seven ordered Draft PRs:
#74–#80. Each stage targets the preceding stage branch, keeping the original
commit ancestry and making each PR diff 57–143 files. Retargeted PR #72 to
branch `codex/gpu-control-refactor-stack-07`, making it stage 8 (97 files).
The stage sequence is dependency-ordered and must be reviewed/merged in order;
this topology does not make the stages independently mergeable into `main`.

Validation: GitHub reports exact-head checks passing for #74 and #75; checks
were still running for #76–#80 at publication. PR #72's existing nine checks
pass for head `0fb74c57633866b856cf420bee4462a4b3c24b89`. All eight PRs are
open; #74–#80 are Draft. No source/runtime behavior, provider, credential,
budget, admission, deployment, or experiment changed. See ADR 0263.

# 2026-12-01 — A244: give provider challenge binding one owner

Moved canonical JSON serialization, size/depth bounds, secret-key rejection,
and SHA-256 binding for untrusted provider allocation challenges from
`ProviderAccountLeaseStore` into `provider_challenge.py`. Lease persistence,
submission intent, and recovery now consume the explicit
`ProviderChallengeBinding` result (`payload`, `sha256`) rather than interpreting
an anonymous tuple. Migrated the one test that depended on the store's private
digest helper to the canonical contract function; no public runtime behavior or
database representation changed. The lease store is now 700 lines (down from
741); the extracted contract is 70 lines.

Validation: focused lease and submission-intent tests pass (11); the full
Gateway suite passes (605 passed, 26 skipped); package-boundary and acyclic
import graph checks pass (29). The new module is included in the Gateway
package graph. The first full-suite attempt omitted the Gateway CI `PYTHONPATH`
and failed collection for two provider-runtime imports; rerunning with the
workflow's configured import paths passed. No provider calls, credentials,
budgets, admission, deployment, or experiment state changed. See ADR 0264.

# 2026-12-01 — A245: give run-intent and provider-lease matching one owner

Extracted the repeated persisted binding checks into
`provider_account_lease_binding.py`. The helper verifies shared provider,
account, run, owner, plan, authorization, attempt, phase, challenge digest,
lease state and (when supplied) lease-token fields. Lease reads, fenced
transitions, provider-cleanup completion, and pre-submission abort now call
that same verifier. SQL row-lock order and the distinct cleanup/abort
conditions remain in their transaction owners. Added a field-drift regression
test against the pure contract. `provider_account_lease_store.py` is 683 lines,
down from 741 before A244-A245; the two binding contracts are 74 and 70 lines.

Validation: focused lease/intention tests pass (12); full Gateway suite passes
(606 passed, 26 skipped); package-boundary/acyclic-import checks pass (29);
compileall and `git diff --check` pass. No provider calls, credentials,
budgets, admission, deployment, or experiment state changed. See ADR 0265.

# 2026-12-01 — A246: package the canonical workload registry in Gateway images

Reproduced the legacy Gateway image failure by staging the same copied files
as its Dockerfiles and importing `gpu_gateway.orbitune_workload`:
`ModuleNotFoundError: No module named 'workload_registry'`. Both the API and
worker images copied `provider_runtime/` but omitted the generated sibling
`modal/workload_registry.py` imported by the canonical Orbitune module. Added
that registry copy to both Dockerfiles and added a regression test that checks
both recipes and imports the runtime from a temporary image-layout directory.
The registry remains generated from `workloads/registry.json`; no data copy was
introduced.

Validation: the image-layout regression and deployment-unit tests pass (19);
full Gateway suite passes (607 passed, 26 skipped); package-boundary/acyclic
import checks pass (29); `git diff --check` passes. The initial failing import
was observed before the fix and the new container-layout import passes after
it. No provider calls, credentials, budgets, admission, deployment, or
experiment state changed. See ADR 0266.

# 2026-12-01 — A247: separate Gateway owner authentication from OAuth protocol

Moved owner bootstrap, scrypt password verification, login KDF admission,
source/global login throttles, and browser sessions from `LocalOAuth` into
`LocalOwnerAuth`. The OAuth module now owns public-client registration,
redirect validation, consent, authorization-code/PKCE exchange, access and
refresh grants, revocation, and discovery. `Auth` composes both owners; HTTP
browser-session checks use the owner-auth contract, and OAuth endpoints use
the protocol contract. The bootstrap CLI now uses `LocalOwnerAuth` directly.
Migrated internal tests and added a repository architecture guard against
responsibility drift. Both owners use the single `digest_opaque_token`
implementation in `opaque_token.py`. Database table definitions remain in
`oauth_schema.py`.

Validation: Gateway suite passes (607 passed, 26 skipped); repository
package-boundary tests pass (30); compileall and `git diff --check` pass. The
Gateway graph is acyclic at 64 modules / 184 explicit edges. Source commit
`fa623e2c` is pushed to PR #72. No URLs, cookies, token formats, database
schema, migrations, or external OIDC behavior changed. No provider calls,
credentials, budgets, admission, deployment, or experiment state changed. See
ADR 0267.

# 2026-12-01 — A248: align Gateway login-limit tests with owner-auth responsibility

Moved the two source/global password-login abuse-limit contracts from
`test_local_oauth_limits.py` to `test_local_owner_auth.py`. The new module has
only owner-auth dependencies, names both tests for that owner, and patches the
clock in `local_owner_auth`. Existing OAuth registration expiry tests continue
to patch the OAuth module; the integrated reauthorization journey patches both
owners because it exercises both clocks. Gateway CI now explicitly runs the
new owner-auth module beside the OAuth protocol suites.

Validation: focused owner-auth and OAuth suites pass (11 tests); compileall and
`git diff --check` pass. This batch changes only test organization and its CI
selection; runtime code and behavior are unchanged. No provider calls,
credentials, budgets, admission, deployment, or experiment state changed. See
ADR 0268.

# 2026-12-01 — A249: give external OIDC its own Gateway owner

Moved bounded OAuth JSON parsing, bounded JWKS retrieval, configured-issuer
JWT validation and owner allowlisting, PKCE browser login/callback, and
encrypted external browser sessions from the `Auth` facade to
`ExternalOIDC`. `Auth` now composes the local owner-auth/OAuth services with
the external OIDC owner and retains request-level bearer, origin, CSRF, and
mode selection. Centralized the session and OIDC login-state cookie names in
`auth_cookies.py`, migrated the HTTP routes and tests, and added architecture
guards that keep OIDC transport/crypto imports out of `Auth` and reject
duplicate cookie literals. No authentication rules, URLs, cookies, token
formats, or persistence changed.

Validation: the full Gateway suite and package-boundary suite pass (638
passed, 26 skipped); compileall and `git diff --check` pass. The Gateway graph
is acyclic at 66 modules / 192 explicit edges. Hosted CI is recorded after the
candidate push. No provider calls, credentials, budgets,
admission, deployment, or experiment state changed. See ADR 0269.

# 2026-12-01 — A250: keep provider behavior tests on the canonical runtime

Migrated the Kaggle, Hugging Face, Orbitune, bridge, and registry behavior
suites from five legacy Gateway import aliases to the Sites-owned
`gpu_gateway._provider_runtime` namespace. The dedicated compatibility suite
remains the only test caller of the old paths; it verifies each path resolves
to the exact canonical module and now imports all five from the Gateway image
layout. Added an architecture guard against domain tests regressing to the
aliases. Runtime imports and packaging were unchanged in that historical batch.
ADR 0313 later superseded the compatibility decision and removed the aliases
after confirming there was no repository caller or documented external import
contract.

Validation: focused provider/runtime/package-boundary suites pass (110
passed); full Gateway and package-boundary suites pass (639 passed, 26
skipped); compileall and `git diff --check` pass. The existing Gateway CI
already selects every migrated behavior suite and compatibility suite. No
provider calls, credentials, budgets, admission, deployment, or experiment
state changed. See ADR 0270.

# 2026-12-01 — A251: give Gateway public-key maps one parser

Extracted the repeated JSON/PEM/Ed25519 validation for provider-evidence,
candidate-receipt, paid-authorization, and credit-authorization public-key
maps into `public_key_config.load_ed25519_public_key_map`. Each `Settings`
property still supplies its own key-ID grammar and purpose-specific error
label. The common owner enforces the 16-key map limit, 8192-character PEM
limit, ASCII PEM encoding, and Ed25519 public-key type. Added tests for all
four settings bindings, malformed JSON/object input, count/entry bounds,
wrong key-ID namespace, invalid PEM and wrong key algorithm, plus a structural
guard against reintroducing per-property parsers. Added the suite to Gateway
CI; issuer rules, key namespaces, private-key verification, and authorization
semantics did not change.

Validation: focused configuration and authorization suites pass (108 tests
before the final structural guard); full Gateway and package-boundary suites
pass (647 passed, 26 skipped); Gateway graph is acyclic at 67 modules / 193
edges; compileall and `git diff --check` pass. No provider calls, credentials,
budgets, admission, deployment, or experiment state changed. See ADR 0271.

# 2026-12-01 — A252: give Gateway Ed25519 signing keys one loader

Moved Ed25519 private-key PEM loading and algorithm enforcement into
`ed25519_key_config.load_ed25519_private_key`, the same key-format owner as
the four trusted public-key maps. Candidate-receipt and provider-evidence
Settings now share this loader. Their missing-key rules, purpose-specific error
messages, key-ID namespaces, trusted public-key matching, provider scoping,
and authorization policy remain at their existing owners. Renamed the
public-key module to reflect its expanded key-parsing responsibility and
updated its focused Gateway CI test path.

Validation: focused key configuration, candidate receipt, and provider
evidence suites pass (38 tests); full Gateway suite passes (617 passed, 26
skipped); package-boundary tests pass (32); compileall and `git diff --check`
pass. The Gateway graph remains acyclic at 67 modules / 193 edges. Exact-head
CI is pending push. No provider calls, credentials, budgets, admission,
deployment, or experiment state changed. See ADR 0272.

# 2026-12-01 — A253: give Gateway HMAC key decoding one owner

Moved strict Base64 decoding and the shared 32–4096-byte bound for
provider-account-scope and Sites-delegation HMAC keys into
`key_config.load_base64_hmac_key`. Both `Settings` properties delegate to
this parser with their own purpose labels, preserving their established error
messages. Missing-key behavior, delegation key-ID validation, provider account
scope identity, and each HMAC protocol remain at their current owners. Renamed
the module and focused CI suite to reflect the complete configuration boundary
now owned there.

Validation: focused key-config, account-scope, and Sites-delegation suites pass
(34 tests); full Gateway suite passes (620 passed, 26 skipped); package
boundaries pass (32 tests); compileall and `git diff --check` pass. Gateway
graph remains acyclic at 67 modules / 193 edges. Exact-head CI is pending push.
No provider calls, credentials, budgets, admission, deployment, or experiment
state changed. See ADR 0273.

# 2026-12-01 — A254: isolate Gateway signing keys to the worker environment

Moved candidate-receipt and provider-evidence Ed25519 private keys into the
dedicated optional `worker-signing.env`, loaded only by
`gpu-control-worker.service`. Removed those values from the broad
`worker-secrets.env` and evidence-switch/credential file. Public trust maps,
key IDs, provider switches, and provider credentials retain their existing
owners. Deployment-unit tests enforce which units load the private-key file
and which example files contain signing settings. Corrected the evidence
example's installation mode to `root:root` 0600.

Validation: focused deployment/config ownership checks pass (26 tests); full
Gateway suite passes (620 passed, 26 skipped); Python package-boundary tests
pass (32); compileall and `git diff --check` pass. The Gateway graph remains
acyclic at 67 modules / 193 edges. Local `systemd-analyze` is unavailable;
the Gateway CI workflow runs the repository's systemd unit verifier. Source
commits `819bbe96` and `dc1a063b` are pushed to PR #72; exact-head CI passes
(CI `46521313235`, Gateway `46521313266`, Project bridge `46521313220`). No
provider calls, credentials, budgets, admission, deployments, or experiment
state changed. This limits routine process environment exposure but is not a
hard compromise boundary because Worker and Supervisor share Docker socket
authority. See ADR 0137.

# 2026-12-01 — A255: keep Gateway environment reads in explicit owners

Extended the Gateway configuration ownership guard beyond environment names
already present in `Settings.from_env()`. The test now rejects process
environment reads in newly introduced Gateway modules and recognizes direct
and aliased `os.environ` / `os.getenv` imports. The existing four owners stay
separate: general Settings, workload registry input, local CPU policy, and the
minimal local subprocess environment. A fixture verifies module and function
aliases are included in the scan.

Validation: Gateway configuration ownership suite passes (16 tests); full
Gateway and package-boundary suites pass (32 package tests); compileall and
`git diff --check` pass. Exact-head CI is pending. No provider calls,
credentials, budgets, admission, deployments, or experiment state changed. See
ADR 0138.

# 2026-12-01 — A256: give worker cryptographic configuration one boundary

Renamed the worker-only file from `worker-signing.env` to
`worker-crypto.env` and moved the RunPod provider-account-scope HMAC key into
that same root-owned, normal-Worker-only boundary. The Supervisor no longer
receives that key through its broad worker secret file. Kept API credentials
in their existing files. Added `GATEWAY_MAX_JOB_COST_USD=1` and
`GATEWAY_MODAL_APP=gpu-control` to the Gateway deployment example so the
estimated job ceiling and app default are visible; the comment explicitly
states that the estimate is not a provider billing stop. Updated deployment
contracts to enforce these placements.

Validation: focused deployment and configuration-ownership suites pass
(28 tests); full Gateway and package-boundary suites pass (32 package tests);
compileall and `git diff --check` pass. Source `26423e38` is pushed; exact-head
CI passes at `1102af9f` (CI `46523596155`, Gateway `46523596108`, Project
bridge `46523596221`). No provider calls, credentials, budgets, admission,
deployments, or experiment state changed. See ADR 0139.

# 2026-12-01 — A257: reject dormant PAID/CREDIT runtime settings

Removed the PAID and provider-credit issuer, policy-version, and trusted-key
fields from Gateway `Settings`: the runtime only validated these settings and
never used them to authorize routes, workers, provider registration, or
admission. The six former environment names are now held in one denylist;
`Settings.from_env()` fails with a value-free error if any is configured. The
pure verifiers and storage/coordinator utilities remain injectable and are
clearly documented as non-production integration pieces.

Validation: focused configuration/key/PAID/CREDIT suites pass (78 tests); full
Gateway tests, package-boundary tests, compileall, and `git diff --check` pass.
Source `10cfc59a` and documentation `2d7d09c4` are pushed to PR #72; exact-head
CI passes (Gateway `46525403403`, Project bridge `46525403416`, CI
`46525403494`). No provider calls, credentials, budgets, admission, deployments,
or experiment state changed. See ADR 0140.

# 2026-12-01 — A258: parse Gateway boolean settings strictly

Added one boolean environment parser for all eight Gateway feature/hosted
switches. Unset values retain the default; case and surrounding whitespace are
normalized for explicit `true`/`false`; empty and unknown values raise a
value-free configuration error instead of silently disabling a feature.
An AST contract requires every boolean setting in `Settings.from_env()` to use
the parser, while runtime tests cover defaults, accepted values, and malformed
inputs.

Validation: focused configuration ownership and key suites pass; full Gateway
tests, package-boundary tests, compileall, and `git diff --check` pass. Exact-
head checks pass at `6d67991` (Gateway `46526533066`, Project bridge
`46526532924`, CI `46526533078`). Source `5f12eff7` and documentation
`6d67991f` are pushed to PR #72. No provider calls, credentials, budgets,
admission, deployments, or experiment state changed. See ADR 0141.

# 2026-12-01 — A4: refresh legacy Gateway caller inventory

Confirmed the repository's concrete Gateway callers and launch contracts:
provider/Gateway/PostgreSQL CI groups, API and worker Docker images, Compose,
systemd units, the optional scheduled `gateway/modal_worker.py`, and Python
compatibility/package-boundary tests. Sites remains the intended product and
ChatGPT boundary. These source references do not establish whether Modal or
external Gateway resources are currently deployed, so Gateway service deletion
is not safe to classify as dead-code cleanup. Recorded the decision in ADR 0152
and kept resource reconciliation open in A4. No external account was queried;
no service, credential, provider, database, deployment, or experiment state was
changed.

# 2026-12-01 — A3: keep provider failures out of the adapter auth boundary

Scoped invalid-signature, malformed-envelope and replay mappings to the signed
request verification stage. Exceptions from authenticated provider operations
now retain typed adapter errors or become bounded operation failures; artifact
and checkpoint failures receive the stable `artifact_retrieval_failed` code.
Internal failure logs include only the verified tool, contract-allowlisted
error code, and exception type, not exception text. Added shared HTTP
error-code generation and MCP category mapping, plus tests for
pre/post-verification exception behavior.

Validation: focused Modal adapter core, packaging and auth suites pass (55
tests); MCP error mapping tests pass (3); generated HTTP error bindings are
current and `git diff --check` passes. This is source-only; no adapter deploy,
provider call, credential, budget, admission, or experiment state changed.
See ADR 0153.

# 2026-12-02 — A360: give comma-separated Gateway settings one normalizer

Replaced five repeated comma-splitting comprehensions in `Settings.from_environment()`
with `_comma_separated_values()`. It preserves the prior behavior exactly:
trim entries, omit empty entries, and preserve order and duplicates. The fields
retain their existing independent domain validation. A focused AST ownership
test requires all five fields to use the shared helper and rejects another
comma split in `config.py`.

Validation: the focused Gateway configuration ownership suite and full Gateway
suite pass with the CI runtime `PYTHONPATH`; `git diff --check` passes. Running
the suite without that path fails collection for two existing provider-runtime
imports (`workload_registry`), so the CI-compatible invocation is the recorded
full-suite result. No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0199.

# 2026-12-02 — A361: give Gateway settings validation explicit domain owners

Kept `Settings.validate()` as the stable entry point and moved its existing
contiguous rules into ordered private checks for client IP policy,
endpoint/storage settings, resource limits, signing keys, provider evidence,
and provider execution. The orchestration preserves the prior first-error
order, and the moved checks retain their existing validation expressions and
messages. The AST contract locks the orchestration order. Existing key and
candidate-receipt ownership tests now inspect the cryptographic validation
owner after the extraction.

Validation: focused configuration, Settings, provider evidence, candidate
receipt, Sites delegation, RunPod/Kaggle inventory, client IP and extension
tests pass; the complete Gateway suite passes with the CI runtime `PYTHONPATH`.
The initial full-suite run exposed an AST test coupled to the old method body;
it now checks the new domain owner. No provider, credential, budget, admission,
deployment, or experiment state changed. See ADR 0200.

# 2026-12-02 — A363: give Gateway authorization IDs one lexical owner

Added `gpu_gateway.authorization_id.is_authorization_id` and migrated the paid
authorization persistence boundary, RunPod submission coordinator, and all
provider-account-lease identity paths. Reservation, binding, transitions,
terminal finalization, and lease release now share the same bounded grammar;
release no longer has a weaker nonempty-only check. The test pins valid/invalid
length and character cases and asserts that the three consumers import the
owner without embedding a copy. Sites delegation IDs remain separately owned
because their capability format is a lowercase-hex token.

Validation: the complete Gateway suite passes (641 passed, 26 skipped), the
root Python suite passes (791 passed, one skipped, five subtests), and module
compilation succeeds; no database migration or persisted representation
changed. `git diff --check` passes. No provider, credential, budget, admission,
deployment, or experiment state changed. See ADR 0202.

Exact-head GitHub checks passed for Python 3.11/3.12/3.13, Gateway and
Postgres/API contracts, Sites Worker/D1, project bridge, trusted-reference
container, and the RunPod image build. The image-publish job skipped; no image
was published.

# 2026-12-02 — A362: give cross-runtime namespace/name identifiers one grammar authority

Added `contracts/namespace-name.json` and a generator for the Python core,
Sites Worker, and Modal provider runtime. Migrated human authorization, Modal
Hugging Face resource allowlists, Worker plan/approval checks, CPU workload
repository configuration, registered Hugging Face artifact references, and
MCP schema patterns. The provider artifact-reference generator now derives its
repository pattern from the shared grammar. The workload registry generator
and source-authority test consume the Worker matcher rather than restating it.
GitHub's narrower repository owner grammar, GitHub API identity checks,
path-component validation, and retired Colab record grammar remain separate.

The exact runtime matcher rejects a trailing line terminator that the old
Worker `$`-anchored checks could accept; the generated MCP JSON Schema now uses
the same absolute-end pattern. Tests document the corrected boundary. The
generated schema pattern and runtime checks are exercised across JS and Python,
and the existing Modal contract tests verify generated artifact bindings.

Validation: generated namespace and artifact contracts pass `--check`; focused
Node grammar/workload-source tests pass (3); focused Python authorization and
repository-validation tests pass (38); the full Sites Worker/npm test suite
passes (308 Worker tests plus 15 architecture/script tests), and the Worker
graph remains acyclic with 104 reachable modules. Modal provider adapter tests
pass (32). No provider, credential, budget, admission, deployment, or
experiment state changed. See ADR 0201.

The first exact-head CI run found one status-document test tied to an exact
sentence after the status page began recording observed check results. Updated
that test to assert the GitHub-authority invariant instead of a phrase. The
rerun passed Python 3.11/3.12/3.13, Sites Worker and D1, Gateway, Gateway API
and Postgres contracts, project bridge tests, trusted-reference container, and
the image build job. The image-publish job was skipped; no image was published.

# 2026-12-02 — A364: give Gateway provider identifiers one lexical owner

Added `gpu_gateway.provider_identity` as the source of Gateway provider ID
syntax and exact runtime validation. Migrated provider evidence, account scope,
observation and lease stores, submission intent persistence, candidate receipt
key parsing, Pydantic plan/result/binding contracts, and workload manifests.
The reusable Python core retains its distinct provider grammar. Public accepted
syntax is unchanged; no stored representation or migration changed. ADR 0203
records the boundary.

Validation: the complete Gateway suite passes (642 passed, 26 skipped); focused
identity, key configuration, and v2 contract tests pass (31). `git diff --check`
passes. The Gateway source graph measures 71 modules and 207 explicit import
edges (previous recorded baseline: 70 modules and 198 edges). No provider,
credential, budget, admission, deployment, or experiment state changed. Exact-
head CI has not yet been run for this batch.

# 2026-12-02 — A365: give Gateway artifact IDs one lexical owner

Added `gpu_gateway.artifact_identity` and migrated private artifact storage and
`ArtifactMetadata` validation to its runtime predicate and anchored schema
pattern. The prior grammar and bounds are preserved; run IDs, media types, and
other identifiers remain separate. ADR 0204 records the boundary.

Validation: the complete Gateway suite passes (643 passed, 26 skipped); focused
artifact identity, storage, and contract tests pass (31); the full root Python
suite passes (791 passed, one skipped, five subtests). The Gateway source graph
measures 72 modules and 209 explicit import edges (previous batch: 71 modules
and 207 edges). `git diff --check` passes. No stored artifact layout,
migration, credential, provider, budget, admission, deployment, or experiment
state changed. CI passed on PR #81 head `814186c5`, containing code revision
`635a5f28`: Python 3.11/12/13, Gateway, Gateway API/Postgres, Sites
Worker/D1, Project bridge, and trusted-reference container passed. The
RunPod image-publish step was skipped; no image was published.

# 2026-12-02 — A366: share canonical USD amount parsing across authorization envelopes

Added `gpu_gateway.canonical_usd_amount.parse_canonical_usd_amount` and
migrated the Paid and Credit authorization verifiers to the shared decimal
syntax and conversion. The Paid verifier still rejects zero; Credit retains
its zero allowance and both retain their own field-specific errors. ADR 0205
records the semantic boundary.

Validation: the full Gateway suite passes (644 passed, 26 skipped); focused
canonical-amount and both authorization bridge suites pass (51); the full root
Python suite passes (791 passed, one skipped, five subtests). The Gateway
source graph measures 73 modules and 211 explicit import edges (previous batch:
72 modules and 209 edges). `git diff --check` passes. No authorization policy,
credential, provider, budget, admission, deployment, or experiment state
changed. Exact-head CI passed on PR #81 head `79998f85` (code revision
`b1abb02f`): Python 3.11/12/13, Gateway, Gateway API/Postgres, Sites
Worker/D1, Project bridge, and trusted-reference container passed. The
RunPod image-publish step was skipped; no image was published.

## A365 consumer audit follow-up

A post-batch repository search found two remaining copies missed by the initial
A365 scope: the MCP `ArtifactInput` schema and both backup-generation manifest
verification paths. Migrated them to the existing artifact identity owner and
expanded the regression guard to cover storage, persisted metadata, MCP input,
and backup verification. A repository search now finds the grammar only in
`artifact_identity.py` among runtime Python sources. Focused storage, API
contract, backup, and archive-integrity tests pass (55 passed, one skipped); the
full Gateway suite passes (644 passed, 26 skipped), and the root Python suite
passes (791 passed, one skipped, five subtests). Gateway graph is now 73 modules
and 212 explicit edges. No artifact layout, migration, provider state, or
credentials changed. Exact-head CI passed on PR #81 head `5ae72c1d` (containing
code revision `dff43311`): Python 3.11/12/13, Gateway, Gateway API/Postgres,
Sites Worker/D1, Project bridge, and trusted-reference container passed. The
RunPod image-publish step was skipped; no image was published.

# 2026-12-02 — A367: give authorization issuer IDs one lexical owner

Added `gpu_gateway.authorization_issuer` and routed Paid/Credit authorization
issuer checks, both namespaced signing-key patterns, and Paid authorization
persistence through it. The authorization ID owner and unrelated key/provider
identifier grammars remain distinct. ADR 0206 records the trust-boundary
ownership.

Validation: the full Gateway suite passes (645 passed, 26 skipped); focused
issuer and both authorization bridge/persistence suites pass (58); the full
root Python suite passes (791 passed, one skipped, five subtests). The Gateway
source graph measures 74 modules and 215 explicit import edges (previous batch:
73 modules and 212 edges). `git diff --check` passes. No authorization,
credential, provider, budget, admission, deployment, or experiment state
changed. Exact-head CI passed on PR #81 head `80c261cd` (code revision
`f6afb607`): Python 3.11/12/13, Gateway, Gateway API/Postgres, Sites
Worker/D1, Project bridge, and trusted-reference container passed. The
RunPod image-publish step was skipped; no image was published.

# 2026-12-02 — A368: share bounded text validation across authorization envelopes

Added `gpu_gateway.authorization_text.is_authorization_text` and migrated the
Paid and Credit authorization verifiers to the shared length, control-character,
and outer-whitespace predicate. Verifier-specific field selection and public
errors remain local. ADR 0207 records the boundary.

Validation: the full Gateway suite passes (646 passed, 26 skipped); focused
text and authorization bridge suites pass (51); the full root Python suite
passes (791 passed, one skipped, five subtests). The Gateway source graph
measures 75 modules and 217 explicit import edges (previous batch: 74 modules
and 215 edges). `git diff --check` passes. No authorization policy,
credential, provider, budget, admission, deployment, or experiment state
changed. Exact-head CI passed on PR #81 head `5c909c5a` (code revision
`b5d31511`): Python 3.11/12/13, Gateway, Gateway API/Postgres, Sites
Worker/D1, Project bridge, and trusted-reference container passed. The
RunPod image-publish step was skipped; no image was published.

# 2026-12-02 — A369: migrate Gateway namespace/name checks to the generated contract

Audited Gateway repository syntax and found duplicate broad `namespace/name`
patterns in plan/result contracts, Hugging Face artifact references, MCP
prepare/list inputs, and workload manifests. Migrated the Gateway models to the
existing `sites/gpu-control-sites/contracts/namespace-name.json` authority.
Added a generated Pydantic-compatible anchored field pattern because the
strict JSON Schema pattern uses lookahead unsupported by Pydantic's Rust regex
engine. The Gateway workload runtime uses the canonical predicate; GitHub's
stricter source authorization and path grammars remain distinct. ADR 0208
records the boundary.

Validation: generated contract freshness passes; Sites npm suite passes (308);
Gateway suite passes (647 passed, 26 skipped); root Python suite passes (791
passed, one skipped, five subtests). Focused Gateway namespace, plan, artifact,
and API tests pass (45). The Gateway internal module graph remains 75 modules
and 217 edges; the dependency now targets the existing Python core grammar
owner. `git diff --check` passes. No migration, provider, credential, budget,
admission, deployment, or experiment state changed. Exact-head CI passed on PR #81 head `34068bf7` (code revision
`039949e6`): Python 3.11/12/13, Gateway, Gateway API/Postgres, Sites
Worker/D1, Project bridge, and trusted-reference container passed. The
RunPod image-publish step was skipped; no image was published.

# 2026-12-02 — A370: centralize Gateway-owned experiment run states

Added `gpu_gateway.run_state` as the authority for Gateway-owned run-state
values and terminal membership. Migrated the `experiment_list` input schema,
service and MCP lifecycle checks, run-slot release, artifact pruning,
delegated approval validation, and provider-account lease completion. A schema
and ownership test guards the public allowed-state enum and shared terminal
set. Provider observations and cross-runtime provider lifecycle state machines
remain separate. ADR 0209 records the boundary.

Validation: full Gateway suite passes (649 passed, 26 skipped); focused state,
API architecture/owner, delegation, provider-lease cleanup, and tool-surface
suites pass (29). The Gateway graph gains one owner module and seven internal
import edges (from 75 modules/217 edges to 76/224). `git diff --check` passes.
Exact-head PR #81 checks passed on code commit `70443e1d`: Python 3.11/12/13,
Gateway, Gateway API, Gateway/Postgres contracts, Sites Worker/D1, Project
bridge, trusted-reference container, and the RunPod canary image build. The
RunPod image publication job was skipped; no image was published. No
migration, provider, credential, budget, admission, deployment, or experiment
state changed.

# 2026-12-02 — A371: share Gateway prepare field constraints

Added `gpu_gateway.experiment_input_fields` as the source of the maximum-cost
string pattern and idempotency-key pattern/length bounds used by the
service-level `Prepare` and ChatGPT-facing `PrepareInput`. Each model keeps its
own defaults and remaining fields. Schema parity and accepted/rejected
boundary tests guard the shared language. ADR 0210 records the decision.

Validation: full Gateway suite passes (667 passed, 26 skipped); focused field,
service, experiment admission, and API architecture tests pass (55).
`git diff --check` passes. The Gateway source graph adds one shared-owner module
and two import edges (from 76 modules/224 edges to 77/226). Exact-head PR #81
checks passed on code commit `79a092a5`: Python 3.11/12/13, Gateway, Gateway
API/Postgres contracts, Sites Worker/D1, Project bridge, trusted-reference
container, and RunPod canary image build. The image-publication job was skipped;
no image was published. No provider, credential, budget, admission, migration,
deployment, or experiment state changed.

# 2026-12-02 — A372: align backup quiescence with Gateway run states

Removed the backup generator's duplicated terminal-state SQL list and now
render it from `gpu_gateway.run_state`. Added a contract check that the static
PostgreSQL slot-release function uses the same terminal values. The SQL source
remains a separately deployable DDL artifact; no migration or database
function was changed or applied. ADR 0211 records this boundary.

Validation: full Gateway suite passes (669 passed, 26 skipped); focused
Gateway run-state, backup-generation, and backup-integrity tests pass (28
passed, one skipped). `git diff --check` passes. The source module graph is
unchanged by this consumer migration. Exact-head PR #81 checks passed on code
commit `fb8312a4`: Python 3.11/12/13, Gateway, Gateway API/Postgres contracts,
Sites Worker/D1, Project bridge, trusted-reference container, and RunPod canary
image build. Image publication was skipped; no image was published. No
provider, credential, budget, admission, deployment, or experiment state
changed.

# 2026-12-02 — A373: share Gateway workload field bounds

Moved the common workload string length bounds into
`gpu_gateway.experiment_input_fields` and migrated service prepare, ChatGPT
prepare/list, and persisted plan schemas. Each consumer retains its own
requiredness, optionality, defaults, and model responsibilities. Schema tests
guard all four consumers. ADR 0212 records the boundary.

Validation: full Gateway suite passes (673 passed, 26 skipped); focused
workload/input-field, PlanV2, service, admission, and owner-list suites pass
(81). `git diff --check` passes. The Gateway module count is unchanged and the
owner has one additional import edge (77 modules/227 edges). Exact-head PR #81
checks passed on code commit `946d375a`: Python 3.11/12/13, Gateway, Gateway
API/Postgres contracts, Sites Worker/D1, Project bridge, trusted-reference
container, and RunPod canary image build. Image publication was skipped; no
image was published. No provider, credential, budget, admission, migration,
deployment, or experiment state changed.

# 2026-12-02 — A374: centralize Gateway provider-active run states

Added `PROVIDER_ACTIVE_RUN_STATES` to `gpu_gateway.run_state` and migrated the
worker claim set, provider-account lease queries/finalization, submit
idempotency check, and delegated submission validation. Queue eligibility and
terminal membership remain distinct. ADR 0213 records the subset boundary.

Validation: full Gateway suite passes (674 passed, 26 skipped); focused run
state, service, delegation, provider-account lease, worker recovery, fencing,
and cancellation suites pass (66). `git diff --check` passes. The Gateway
graph adds one internal import edge (77 modules/228 edges). Exact-head PR #81
checks passed on code commit `dcb70c6d`: Python 3.11/12/13, Gateway, Gateway
API/Postgres contracts, Sites Worker/D1, Project bridge, trusted-reference
container, and RunPod canary image build. Image publication was skipped; no
image was published. No provider, credential, budget, admission, migration,
deployment, or experiment state changed.

# 2026-12-02 — A375: share Gateway short-run runtime bounds

Moved the common 1–3600 second constraints for service prepare, ChatGPT prepare,
and registered `Workload.max_runtime_seconds` into
`gpu_gateway.experiment_input_fields`. Each field keeps its own default and
role. Persisted `PlanV2.runtime_seconds` retains its distinct 24-hour maximum.
Schema and out-of-range tests cover the three shared consumers. ADR 0214
records the decision.

Validation: full Gateway suite passes (679 passed, 26 skipped); focused field,
service, admission, and provider-inventory tests pass (67). `git diff --check`
passes. The Gateway graph adds one internal import edge (77 modules/229 edges).
Exact-head PR #81 checks passed on code commit `6c320166`: Python 3.11/12/13,
Gateway, Gateway API/Postgres contracts, Sites Worker/D1, Project bridge,
trusted-reference container, and RunPod canary image build. Image publication
was skipped; no image was published. No provider, credential, budget, admission,
migration, deployment, or experiment state changed.

# 2026-12-02 — A376: route RunPod lease finalization through its coordinator

Moved the cleanup-confirmed and pre-submission-abort lease-store calls behind
`RunPodAccountLeaseCoordinator`. Worker completion and recovery now pass their
run/lease context through the existing RunPod lifecycle owner; the store still
owns the atomic lease/run transaction, slot release, and compare-and-set checks.
Expanded the architecture test to scan all Gateway runtime modules for direct
calls to lease-store operations and to require the coordinator's corresponding
store calls. Refreshed the repository-map size measurements against product
source `b831ecdc`; the Gateway graph remains acyclic and unchanged. ADR 0215
records the boundary.

Validation: full Gateway suite passes (679 passed, 26 skipped) with the CI
provider-runtime `PYTHONPATH`; focused package-boundary and provider-account
lease/recovery suites pass (56 passed). `git diff --check` passes. The Gateway
graph remains acyclic at 77 modules/229 internal edges. No schema, migration,
provider, credential, budget, admission, deployment, or experiment state
changed. PR #81 checks passed on documentation head `e920aebc` (product code
`b831ecdc`): Python 3.11/12/13, Gateway, Gateway API/Postgres contracts, Sites
Worker/D1, Project bridge, trusted-reference container, and RunPod canary image
build. Image publication was skipped; no image was published.

# 2026-12-03 — A377: support all-repository read-only GitHub App installations

The source previously rejected GitHub App installations in `all` mode and
treated a connection-time repository snapshot as the permanent source allowlist.
Now connection accepts verified `all` or `selected` mode. For all-mode links,
repository discovery intersects the live installation repository set with the
linked GitHub user's current access, so newly added repositories become
available without reconnecting. Selected-mode links retain their saved
repository boundary. Every source read still mints a short-lived token limited
to the exact named repository with read-only Contents/Metadata permissions.
Migration 0049 expands the D1 selection constraint and copies every existing
owner binding, encrypted OAuth token, repository snapshot, and timestamp
unchanged. Setup/tool text and the architecture map now explain that broad
repository-read authority does not grant compute or spending. ADR 0216 records
the boundary.

Validation: all 309 Sites Worker tests and 15 Sites architecture/contract tests
pass (the clean base passed 308 Worker tests and the same 15 architecture tests);
the Worker import graph remains acyclic across 104 runtime modules at both
revisions. The append-only migration guard confirms 49 existing migrations
were unchanged and migration 0049 is the only addition.
Migration 0049 is exercised with both an existing selected-mode row (including
encrypted-token columns) and a valid all-mode row, and rejects an invalid mode.
The legacy selected-row fields remain byte-for-byte preserved by the forward
migration. `git diff --check` passes. The Codex Security setup validator
accepted this exact worktree and diff, but its scan launcher rejected the same
worktree as an unresolvable Git worktree before creating a scan; per its
workflow, no replacement scan was started. Manual source-to-sink review found
no issue in changed authorization paths; independent security scan remains
unverified. No secrets were created or changed; migration 0049 is not applied
and the Site is not deployed.

# 2026-12-03 — A378: link multiple GitHub App installations to one owner

The user clarified that repositories across their private GitHub accounts
should be available. One GitHub App installation can cover only its personal
account or one organization, so the existing single-installation model could
not satisfy that request. The D1 model now separates the immutable linked GitHub
user/OAuth token vault from per-account App installations. A single Sites
owner can add personal and organization installations; repository discovery
forms a bounded union of each installation's currently authorized repositories
and the user's current access. Source reads select the matching installation
and continue to mint a token for exactly one repository. Existing selected
installations retain their selection, and disconnect clears all installations
and encrypted OAuth tokens. Migration 0050 copies encrypted token bytes to the
owner identity before rebuilding the installation table.

Validation: all 310 Worker tests and 15 architecture/script tests pass; the
Worker graph remains acyclic across 104 runtime modules. Migration tests pass,
including preservation of the existing encrypted-token row and distinct
personal/organization installations; the append-only guard reports 50 existing
migrations plus only the new migration 0050; `git diff --check` passes. The
Codex Security setup validator accepted the exact working-tree diff, but the
scan launcher rejected that same worktree as an unresolvable Git worktree
before creating a scan. Following the scan contract, no replacement scan was
started; independent security-tool review remains unavailable. Manual review
of the changed authorization path and offline tests found no issue, which is
not equivalent to an independent security review. Migration 0050 is not
applied, and the Site is not deployed.

# 2026-12-03 — A379: give GitHub repository bounds one policy owner

The same repository page size and 500-item ceilings were separately encoded
in the GitHub App listing, linked-user access listing, and owner-level union.
Added `github_repository_access_policy.js` as the shared authority for page
size, per-installation/per-owner bounds, and the derived page count. All three
consumers now use it. An architecture contract checks that each consumer
imports the policy and does not reintroduce local numeric definitions. The
per-installation and per-owner caps remain separate names because they bound
different sets, even though they currently share the same value. ADR 0218
records the choice.

Validation: all 310 Worker tests and 16 architecture/script tests pass; the
Worker graph remains acyclic across 105 runtime modules. D1 migration tests
pass, the migration guard reports 50 existing migrations plus only the
already-added 0050, and `git diff --check` passes. No provider, credential,
admission, deployment, or experiment state was accessed or changed.

# 2026-12-03 — A380: refresh release and architecture evidence

Re-read current branch and GitHub state rather than carrying forward the prior
status page. PR #81 is open, Draft, unmerged, and mergeable, with exact source
head `888c1ab4`; the exact-head Actions/status queries return no runs/checks.
The local Sites suite passes 310 Worker and 16 architecture/script tests, the
D1 migration tests and append-only guard pass, and graph discovery reports 105
reachable Worker modules, 387 static imports, and no cycles. Updated
`docs/STATUS.md` with the dated source-only state and missing hosted checks;
updated the architecture map's graph count and source revision. The prior
provider/run evidence remains explicitly historical and was not refreshed.

The security diff-scan setup validator accepted the local target, but scan
launch rejected the worktree before issuing a scan ID. No substitute scan or
independent security conclusion was created. This evidence refresh does not
apply migration 0050, deploy the Site, or change provider state.

# 2026-12-03 — A381: align source authority policy with all-repository access

The owner-selected execution policy still described source repositories as
individually selected in a GitHub App installation, even though the current
source supports an **All repositories** installation and computes the live
intersection of installation coverage with the linked user's access. Reworded
the agent policy and repository-state contract to use those two authorities
explicitly. Added ADR 0219: an All repositories installation makes current and
future repositories in that personal account or organization available without
per-repository installation selection; selected installations remain narrower.
The source token remains short-lived, read-only, and scoped to one repository.
Source access still does not register or execute code or authorize provider
spend.

This is a policy/documentation alignment only. No runtime, credential,
installation, D1, provider, admission, or deployment state changed. The source
implementation is still PR #81 and migration 0050 remains unapplied, so this
does not claim the behavior is live in ChatGPT.

Validation: the repository-state contract and agent-policy tests pass;
`git diff --check` passes. Full provider or deployment verification was not
performed.

# 2026-12-03 — A382: restore status and D1 migration contracts

Exact-head CI on the preceding source candidate exposed three failures that
were already present before A381: the current-status page copied mutable PR
state contrary to ADR 0181, and the full migration replay test expected OAuth
tokens to remain on installation rows after migration 0050 had normalized them
onto `github_owner_identities`. Removed the mutable PR snapshot and made the
status page link to GitHub for current head/review/check state. Updated the
replay contract to assert the post-0050 schema on both normalized tables.

Validation: 19 focused local tests pass, including the current-status,
repository-state, agent-policy, and full migration-replay contracts;
`git diff --check` passes. Exact-head CI passes on `f6fc70226ae06af6662919bf84c38c8e1231da2a`
(Python 3.11/3.12/3.13, Sites Worker and D1, trusted reference container,
Project bridge, provider/Gateway contracts, and PostgreSQL contracts). The
image-publish workflow's actual publish-image job was skipped. This fixes
test/documentation drift and does not change runtime or migration code.

# 2026-12-03 — A383: refresh live Sites and anonymous-auth evidence

The Sites read-only `get_site` operation reports the current published Site
active and public at `gpu-control-sites.unjuno.chatgpt.site`, version 95. Its
saved-version record identifies source SHA
`1910c7cf70c337386791eba0fbd5ebcf384c7b06`; this is distinct from the PR #81
candidate and does not establish that candidate's behavior is deployed.

A direct read-only POST to `/mcp` with a synthetic non-owner
`oai-authenticated-user-id` value returned HTTP 401 from the Sites sign-in
edge, before the Worker returned an MCP response. This establishes that this
unauthenticated direct request did not pass the edge. It does **not** establish
that an authenticated caller cannot supply or forge the owner identity header,
and it is not the separate-account test required by A324. The Sites `get_site`
response included an SIWC bypass token; its value was not printed, copied, or
used.

Updated the release snapshot with the live publication/source provenance and
the precise scope of the anonymous probe. A324 remains open: authoritative
header-integrity evidence or a separately authenticated non-owner spoof test
is still required. No credentials, environment settings, permissions, D1
data, admission, provider resources, or deployment state were changed.

Validation: the four Project Status contract tests pass and `git diff --check`
passes. No production setting or runtime was changed.

# 2026-12-03 — A384: reconcile deployed GitHub connection readiness

Called the deployed Site's read-only `github_connection_status` MCP tool. It
returned `status=blocked` and `blocking_reason=GITHUB_APP_NOT_CONFIGURED`, with
`connected=false` and no next actions. No repository listing, OAuth flow,
credential, or installation identifier was requested. Therefore the current
production connection cannot read private repositories; the all-repository
support in PR #81 is source-only until the GitHub App is configured and the
candidate is released.

Updated `docs/STATUS.md` so live access evidence distinguishes the source
feature from the deployed configuration. No GitHub App registration,
permissions, Sites environment variables, secrets, migration, deployment, or
provider state was changed.

# 2026-12-03 — A385: explain all-repository access versus experiment registration

Clarified the setup guide's GitHub flow: installing the App on **All
repositories** for the personal account and each desired organization is the
ongoing source-read scope; `training_register` pins one exact repository and
commit for an experiment and is not a durable per-repository permission
allowlist. ChatGPT discovers repository choices from the authorized set and
keeps the returned registration ID internal. The guide also says that this
source connection is distinct from the currently parked Modal GPU custom-
source lane and does not grant arbitrary-code execution or make the other
fixed-workload providers execute arbitrary repositories.

This documentation change makes the intended architecture and present release
limit explicit. It does not expand the live GitHub App permission, apply
migration 0050, deploy the Site, or enable execution. Added a documentation
regression assertion for the permission/registration distinction, internal ID
handling, and execution-lane caveat. Validation: focused documentation
contract tests plus `git diff --check`.

# 2026-12-03 — A386: refresh live owner-source and provider capabilities

Read the currently connected GPU Control MCP's `experiment_capabilities` and
`github_connection_status` tools. The owner allowlist is configured for one
owner and the current caller is authorized, but the GitHub App is not
configured and no installation is connected. Owner-selected training is not
ready to prepare (`GITHUB_APP_NOT_CONFIGURED`); its owner-specific runtime
profile is also absent and admission is disabled. Modal GPU reports disabled,
while the existing Kaggle, Hugging Face, and RunPod fixed-workload entries
remain enabled in this deployed capability response. The deployed response
still contains the legacy Colab capability with OAuth unconfigured, so PR
#81's Colab retirement is not live.

Updated `docs/STATUS.md` with this fresh evidence, keeping owner authentication
distinct from GitHub repository access and compute admission. The capability
read is not a provider health probe and did not prepare or submit a run; no
provider resource, credential, permission, admission, budget, migration, or
deployment was changed. The tool description warns its adapter control call
may incur a separate control-function charge; none was measured here.

# 2026-12-03 — A387: authorize a named repository without listing the account

All-repository OAuth completion previously fetched and persisted a full linked-
user repository snapshot. The selected-source token path also enumerated the
entire user/App repository intersection for every named source. Both behaviors
made the 500-repository discovery bound a blocker for private repositories
that the owner had already named.

Changed All-repositories completion to bind the verified GitHub user and
installation without enumerating repositories. For a named source, the Worker
now checks the linked user's exact `GET /repos/{owner}/{repo}` access, checks
the installation account, preserves the immutable repository-ID snapshot for
Only-select installations, and asks GitHub for a one-repository token with
Contents/Metadata read permissions. The returned token's repository and
permissions remain validated before use. Repository discovery remains bounded
and separate; the source operation no longer requires listing the full account.

Added regression coverage for all-mode connections with no repository snapshot,
an exact private repository beyond the discovery bound, user access denial,
selected-installation scope, and training registration using only the exact
scoped token. Updated setup documentation and ADR 0221. No D1 migration was
needed. GitHub App settings, production credentials, private repository grants,
Sites deployment, and compute settings were not changed. On the isolated
candidate branch, all 314 Worker tests and 16 architecture/script tests pass;
the Worker graph remains acyclic at 105 runtime modules. `git diff --check`
passes. This is source validation, not proof of configured GitHub access or a
deployed Site.

# 2026-12-03 — A388: separate live MCP evidence from candidate contracts

Read the connected production `experiment_capabilities` and
`github_connection_status` tools, and inspected the connected MCP tool catalog
alongside exact PR #84 source. Production still reports the one configured
Sites owner as authorized, but `github_connection_status` returns
`GITHUB_APP_NOT_CONFIGURED` with `connected=false`; it does not include the
`setup_guide_url` field now returned by the candidate. The live catalog also
still exposes legacy Colab connection and capability tools even though live
capabilities mark Colab disabled and PR #81 removes Colab from new execution.
No Google API or compute action was called.

Recorded the distinction in `docs/STATUS.md` and the task pool. This is a
dated release-evidence refresh, not a source fix: GitHub App configuration,
owner-selected runtime profile/admission, migration, and Site publication
remain external gates. The stale live catalog must not be described as PR #81
or #84 behavior. The exact PR #84 head remains `343fbbdeda4f4f5cd88fd0539a0c865e5a6fffa9`;
its two exact-head workflow runs report success. The Codex Security diff-scan
setup inspector accepted the same Git range, but scan launch returned a
worktree error; therefore independent security review is still incomplete.

Validation: full Sites `npm test` passes (314 Worker tests and 16
architecture/script tests); the Worker graph is acyclic at 105 runtime
modules; `git diff --check` passes. No production state changed.

# 2026-12-03 — A389: recheck the persisted training-run projection

Read the owner-scoped `training_list` after the earlier same-run status reads.
It still returns the same four MAP training runs as `dispatching` with
`cleanup_state=unknown`, despite their earlier terminal provider observations
(two succeeded and two failed). The same response contains three registrations
(two with `can_prepare=false`) and an empty execution-spec list; the list alone
does not identify why each registration is blocked. No provider status call,
reconciliation, job creation, cancellation, or resource cleanup was attempted.
A326 remains open: this list endpoint cannot establish current Modal resource
state or cleanup.

Updated the dated release snapshot. This read-only observation incurred no
provider call; no provider setting or resource changed.
### 2026-12-03 — RunPod reservation provider binding

- Added an owner-plan provider join to the atomic RunPod reservation release predicate.
- Regression coverage confirms a RunPod-labelled reservation linked to a Modal plan remains untouched.
- Validation: `npm test` in `sites/gpu-control-sites` passed (19 architecture/script tests, 322 Worker tests).
- No external provider or billing operation was performed.

### 2026-12-03 — A451: refresh the exact candidate and CI evidence

Read PR #84 from GitHub after pushing `ce79e8ebe98295b7ea8ff901667548392fbddb50`.
The PR remains open and draft, based on PR #81; all nine exact-head checks
passed. Updated the compact status page to distinguish this source candidate
from the live Site and from the still-unconfigured GitHub App. The latest live
App/capability evidence remains the earlier 04:13 UTC read; this refresh made
no new production, credential, provider, or deployment calls.

### 2026-12-03 — A452: record installation identity-binding review finding

A targeted, read-only Security Review of PR #84 found that OAuth completion
checks the GitHub identity and App installation, but only proves that the
linked user can access the exact installation for `selected` repository
installations. For `all`, completion skips that user-to-installation check and
persists the binding. Later exact repository reads still revalidate user and
installation scope, so the review found no direct repository-read escalation;
the issue is incorrect identity binding and overstated setup assurance.

The review proposes an installation-level user access check that does not
enumerate the installation's full repository set, retaining exact-source token
scope. This is recorded as open task A452. No code was changed pending an
explicit follow-up instruction required by the active review skill. The
review was targeted, not a full audit of the 125-file PR. The official GitHub
REST reference describes `GET /user/installations` as listing app
installations the OAuth user can access; no production GitHub request was
made.

### 2026-12-03 — A452 implementation: verify All-repository installation access

Following the user's instruction to set up the integration and verify its
operation, added a one-item `GET /user/installations/{id}/repositories?per_page=1`
probe during All-repositories OAuth completion. A 404, malformed response, or
sample repository owned by a different account fails closed before the owner
identity or installation is persisted. Empty installations are supported, and
the probe does not enumerate or persist the complete repository list. The
existing per-source token remains scoped to one repository with Contents and
Metadata read only. Updated the shared OAuth fixtures and added negative,
empty, large-count, and owner-mismatch coverage. `npm test` passes all 330
Worker tests and 19 script/architecture tests; Worker architecture remains
acyclic across 109 runtime modules. Independent security re-review and exact
head CI remain pending. No production secrets, GitHub App settings, Site
runtime settings, or GPU/provider operations were changed.

### 2026-12-03 — A453: refresh runtime dependency measurements

Measured PR #84 source `ea2e0a73e24b0af70f0ec6684e52d6f81ce61744` using the
repository-owned AST and Worker graph builders. The reusable Python core is
55 modules/216 edges, Gateway is 77/229, and the Sites Worker is 109 reachable
modules/415 static edges; all three are acyclic. Compared with A442's 109/412
snapshot, two edges came from A444's shared GitHub App permission owner, and
one came from local RunPod cancellation calling the canonical reservation-
release policy in the same lifecycle path. Compared with the immediately
preceding `fc4f8db5` map snapshot (109/414), only the latter edge is new.
Updated the current architecture map; historical snapshots remain in this
progress ledger.

### 2026-12-03 — A454: refresh live GitHub App connection status

At 04:50 UTC, the deployed owner-scoped `github_connection_status` tool still
returns `GITHUB_APP_NOT_CONFIGURED`, `configured=false`, and `connected=false`.
This confirms that the PR #84 All-repositories implementation remains
source-only and that GitHub-side installation cannot yet be completed through
GPU Control. No repository listing, setup flow, provider capability, Site
environment, credential, or experiment tool was called. Updated the compact
status row with this observation.

### 2026-12-03 — A455: prepare live GitHub source-access acceptance

Pushed A452's installation identity-binding fix to PR #84 as commit
`fa2e03d264ecc0b761f3e83b097871d0f5bb532f`. Full Sites tests pass (330 Worker
tests and 19 script/architecture tests), and all nine exact-head GitHub checks
pass. The focused independent Security Review found no actionable findings;
its scope was authorization, token, OAuth error, and regression-test behavior,
not the full 125-file PR. The live GPU Control connection status remains
`GITHUB_APP_NOT_CONFIGURED`; a redacted Sites environment inventory at
revision 69 has none of the required `GITHUB_APP_*` keys. GitHub is signed in
as `@Unjuno` but requires its sudo-mode reauthentication before changing the
App installation. The owner has been asked to finish that browser prompt.
The next acceptance requires setting the GitHub App to All repositories with
Contents/Metadata read only, configuring required Site secrets without
exposing them, releasing the reviewed candidate through its PR stack, and
reading a source through the live owner-scoped MCP. No GPU experiment,
provider call, or deployment was made. This task is separate from the broader
research goal. The immediate next step awaits browser reauthentication; after
that, app installation, Site secret configuration, release, and live source
read remain to be completed.

### 2026-12-04 — A456: bind minted source token to the authorized repository ID

An independent read-only Security Review of current PR #84 head
`566ad87ee3681c86ba34a46e8128fa6e8b799aa8` found a P2: exact source access
verified the linked user's repository ID, but the ID was discarded before
minting the installation token. The token response was checked by repository
name only, leaving a delete-and-recreate name-reuse race. Token minting now
receives the authorized immutable repository ID and rejects responses whose
single returned repository has a different ID, even when its name matches. A
regression test exercises the same-name/different-ID response through the
owner-scoped access path. Updated ADR 0221 with the stable-identity invariant.

Validation: the two focused GitHub App/access test files passed (22 tests),
then the full Sites suite passed (331 Worker tests and 19 architecture/script
tests); the Worker graph remained acyclic across 109 runtime modules. The
first full-suite run exposed one stale mock response missing the new ID field;
the fixture was corrected and the complete suite passed on rerun. No production
credentials, Site configuration, provider state, or deployment were changed.
Fresh independent Security Review of the A456 diff found no actionable
findings; exact-head CI remains pending.

### 2026-12-04 — A457: reconcile live GitHub installation with ChatGPT connection

At 01:39 UTC, the production owner-scoped `github_connection_status` returned
`configured=true`, `setup_configured=true`, and `connected=false`; the
repository-list tool returned `GITHUB_CONNECTION_REQUIRED`. The signed-in
GitHub App installation page shows Contents/Metadata read-only access to All
repositories for `@Unjuno`. A fresh production `github_connection_start`
reported `repository_selection=selected`, and its link returned to the
existing installation settings instead of completing owner OAuth. An
ordinary ChatGPT conversation invoked the same read-only status and repository
tools and received the same disconnected/blocked responses. This verifies
that the ChatGPT MCP route is callable, but not that GitHub source access is
connected.

PR #84 source already accepts All-repositories installations and remains
open/Draft at `e8925873c084b80f93074da22ef4a5bac8d8dcd0`; all nine exact-head
checks pass. It is based on PR #81 and is not deployed. No repository source
was read through GPU Control, and no experiment, provider call, secret access,
configuration write, or deployment was performed. After the candidate is
released through the existing PR stack, repeat owner OAuth and verify that
`github_repositories` lists the intended repository from an ordinary ChatGPT
chat.

### 2026-12-04 — A458: make an existing GitHub App installation finish owner OAuth

The installed App already covers all `@Unjuno` repositories with Contents and
Metadata read permissions, but a fresh chat test still returns
`connected=false` and `GITHUB_CONNECTION_REQUIRED`. The previous installation
redirect uses GitHub's `setup_action=update`; the production route is still
older source, while the candidate route accepted only `install`. PR #84 now
accepts both callback actions and verifies the current installation before
continuing the same one-time owner-bound OAuth/PKCE flow. Its focused callback
test covers an All-repositories update callback.

Consolidated the implementation into the existing, more modular PR #84 stack
instead of maintaining the duplicate main-based PR #85. Closed PR #85 without
merging and retained its source branch. PR #84 remains the single active
candidate for this behavior.

Validation at code head `26491d40d4b74fb7e468c3abc85f95eb994e47a0`: full Sites
tests passed (332 Worker tests and 19 script/architecture tests), migration
checks passed, `git diff --check` passed, and the Worker graph guard passed
with 109 runtime modules. Exact-head Actions runs `47252777616` (CI),
`47252777632` (provider/Gateway contracts), and `47252777629` (Project bridge)
all succeeded. Independent read-only Security Review found no actionable
findings in installation scope, linked-user authorization, or exact-repository
token checks. No source repository was read through live GPU Control; no
provider, experiment, secret, setting, or deployment was changed.

The ordinary ChatGPT read-only retest still returns `connected=false` and
`GITHUB_CONNECTION_REQUIRED`, so configuration is ready but the owner
connection cannot be completed until PR #84 and its base stack are reviewed
and released. After release, repeat the OAuth callback and verify the repository
list in ChatGPT. This does not authorize GPU execution or spending.

### 2026-12-04 — A459: resolve GitHub installation owners by stable installation ID

The PR #84 code review found that repository-token creation matched the saved
`account_login`, while repository listing uses live GitHub names. A GitHub
account rename therefore made an advertised repository fail with
`GITHUB_REPOSITORY_NOT_SELECTED`. Token creation now resolves each already
owner-bound installation by its stable installation ID, checks the live owner,
preserves the saved owner-approved repository-selection ceiling, and relies on
the exact token endpoint to enforce current GitHub installation coverage. A
removed or invalid unrelated installation is skipped; transient GitHub API
failures still fail closed. Exact user access and the immutable repository ID
remain required. Regression tests cover renamed owners, no authorization
widening when live scope changes, and recovery through a healthy installation
when another is removed.

Validation: focused GitHub App installation/access tests pass (25 tests); the
full Sites suite passes (335 Worker tests and 19 script/architecture tests),
and migration checks pass. All nine exact-head Actions checks pass for PR #84
head `76f6e8fc3ff831b9a32cf9d005efb8185576acff`. The follow-up Code Review
reported no major issues, and all three prior P2 review threads were answered
with the corresponding fix and resolved. A fresh GitHub Security Review was
requested but has not returned; the latest recorded security result remains at
the earlier `628676ee` head. The local Codex Security diff scanner rejected
the valid isolated worktree with “requires a non-bare Git worktree with a
resolvable HEAD,” so no fresh independent diff-scan result is claimed.
The ordinary ChatGPT test remains blocked at the deployed service boundary:
the production MCP reports the owner disconnected, and the PR #84 candidate is
not deployed. No credential, provider, experiment, or production setting was
changed. Push this fix to PR #84, pass exact-head CI and review, then release
the existing stack before repeating owner OAuth and repository listing from
ordinary ChatGPT.


### 2026-12-04 — A460: retry GitHub source activation from an ordinary ChatGPT chat

The GitHub connector available in this chat is authenticated as `Unjuno` and can
list repositories independently of GPU Control. The GPU Control MCP connection
status instead reports `configured=true`, `setup_configured=true`,
`connected=false`; its repository tool returns `GITHUB_CONNECTION_REQUIRED`. A
fresh `github_connection_start` returned a URL with `repository_selection=selected`.
Opening that exact URL in the signed-in GitHub browser redirected to the existing
GPU Control GitHub App installation settings, which visibly has **All
repositories** and Contents/Metadata read-only access. The browser also contains
a previous failed callback with a different, stale state; it was not reused.

The active PR #84 is ready for review (not Draft), has exact head
`489a67899c16fa9d6a58aa71430057df2ce6830a`, and all three exact-head workflows
plus six matrix jobs succeeded. The candidate callback accepts `setup_action=update`;
the deployed Site still behaves as an older selected-only contract. PR #84
description was updated with the fresh CI and live-chat evidence. No callback
was completed, no repository was read through GPU Control, and no GitHub App
permissions, secret, experiment, provider setting, or deployment was changed.

The next required step is release of the reviewed stack, then start a fresh
owner-bound connection from ChatGPT and finish the returned OAuth flow in that
same signed-in browser context. After callback completion, call
`github_connection_status` and `github_repositories` in ordinary ChatGPT and
verify the expected repository. Current acceptance remains blocked; an
independently authenticated chat-level GitHub connector does not substitute
for GPU Control's owner-bound connection.


### 2026-12-04 — A461: verify release gates for the ChatGPT GitHub source path

Refreshed live GitHub state after pushing the A460 evidence update to the actual
PR #84 head branch. PR #84 is open, ready (not Draft), head
`fa305eaa181616b99a8837af2a48f877ae685a78`; all three current workflows and
nine jobs pass. Its base stack remains unreleased. The root PR #74 is open against
`main`, head `c4d534abbbe02211c1d08780d80262ef87dc3a02`, not Draft, and has no
submitted PR reviews. Its latest CI and Project bridge workflows pass. GitHub
Settings shows one branch-protection rule applying to `main`; the detailed rule
fields were not read, so no claim is made about its exact required-review count.
The source policy requires exact-head CI, GitHub PR reviews, Security Review,
and lifecycle acceptance before release.

The normal ChatGPT GitHub connector is authenticated separately from GPU
Control. GPU Control still reports `connected=false` and its repository list
returns `GITHUB_CONNECTION_REQUIRED`. The fresh install URL routes to the
existing App settings; the App is already All repositories / Contents and
Metadata read-only. Therefore user login and App scope alone do not complete
the deployed owner OAuth path.

No branch protection, Site version, production secret, access permission,
provider setting, or compute resource was changed. PR #84's current source
remains unreleased; an unreviewed stack merge or direct Site deployment would
bypass the repository's stated release gates. The next activation step depends
on completing the review/release sequence, then repeating owner OAuth and the
repository list from ordinary ChatGPT.

## 2026-12-04 — A462: isolate unavailable GitHub installations in repository reads

When an owner has multiple GitHub App installations, skip an installation only
when its listing-token request returns HTTP 404 or 410. Continue checking the
remaining installations against the linked GitHub user's current repository
access, and keep transient and other API failures closed. The behavior now
lives in `github_app_repository_access.js`, matching the repository-access
module boundary rather than restoring the former monolithic connection layer.
The repeated A387 number on the PR #81 base is kept as a dated historical
entry; this new task uses A462 to keep the task identity unique.

Validation: full Sites suite passes (19 architecture/script tests and 336
Worker tests), D1 migration checks pass, and `PYTHONPATH=src uv run --locked
pytest -q` passes with one skipped. `git diff --check` passes. The change is
committed on the PR #84 candidate branch; exact-head GitHub checks and review
remain pending. No provider, credential, budget, admission, permission,
deployment, or experiment was changed.

## 2026-12-04 — A463: reconcile ChatGPT connection evidence and architecture snapshot

Repeated the GitHub connection test from the user's ordinary signed-in
ChatGPT conversation using only `github_connection_status` and
`github_repositories`. The Site's GitHub App and setup are configured, but the
owner-bound connection is still false and repository listing returns
`GITHUB_CONNECTION_REQUIRED`; `Unjuno/model-as-a-paper` therefore remains
unverified through GPU Control. The installed GitHub App is All repositories
with Contents/Metadata read-only. Production's existing-installation callback
still does not match PR #84 source, which is not deployed. No connection link
was generated in the chat test and no provider or spending tool was called.

Reconciled `docs/STATUS.md` so the older `GITHUB_APP_NOT_CONFIGURED` and stale
PR-head observations remain historical rather than contradicting the latest
configured-but-disconnected state. The latest observed PR #84 head is
`fb3e62f3ee9416c41c7f0675f88014bd43e2b89b`: its three Actions workflows pass
and Code Review reports no major issues, while the Security Review receipt names
`9430fb9063ac0ed87447846afaf7dd0aa7a99a4d`. The dedicated local Codex
Security diff scan did not start: the workbench returned
`Review changes requires a non-bare Git worktree with a resolvable HEAD`, even
though Git confirms this checkout is a non-bare worktree with HEAD resolved to
the reviewed PR revision. No scan or security pass was created. Production
deployment remains behind the repository review gates.

Rechecked the main-based stack gate: PR #74 is open, non-draft and mergeable
against current `main` at head `c4d534abbbe02211c1d08780d80262ef87dc3a02`,
with no submitted formal reviews. Its four observed workflow runs all passed.
This remains a human/repository review gate; green checks do not replace it.

Refreshed the architecture graph and hotspot measurements at exact PR #84
source `fb3e62f3ee9416c41c7f0675f88014bd43e2b89b`: reusable Python core is
55 modules/216 edges, Gateway 77/229, and Sites Worker 109 reachable modules/
415 static edges; all three graphs are acyclic. GitHub App connection and
repository-access modules are 128 and 161 lines, respectively. Updated the
repository map, status snapshot, and task pool; this records source structure,
not a live release.

Validation: Python/Gateway graph measurement, Sites Worker graph measurement,
ordinary ChatGPT read-only MCP acceptance, status-contract test, and
`git diff --check`. No runtime code, migration, GitHub permission, Site
setting, provider resource, or deployment changed.

## 2026-12-04 — A464: guard Project Status against mutable PR revisions

A463 found that a 40-character PR head had been copied into the current status
section, causing the repository snapshot to age as soon as the PR advanced.
The status-contract test now requires the stable product-code SHA to be the
only full commit SHA in that section. PR head, review, and check state stay on
GitHub as the mutable authority. This preserves the stable product source pin
without turning Project Status into a second PR database.

Validation: `PYTHONPATH=src uv run --locked pytest -q
tests/test_project_status_contract.py` passes (4 tests), and `git diff
--check` passes. No product code, runtime contract, or deployment changed.

## 2026-12-04 — A465: enforce Sites Worker settings inventory parity

The Sites architecture guard already owns the complete map from statically
named environment settings to their sole reader, plus the allowlist for the
two computed Modal account-evidence settings. The architecture document
duplicated those names without a freshness check. The existing guard now reads
only the `Sites Worker settings` inventory table and requires its documented
setting-name set to match the combined owner maps exactly. A setting added,
removed, or described without an owner now fails during the normal Worker
architecture check. No runtime module, setting default, provider policy, or
hosted value changed.

Validation: full Sites `npm test` passes (19 script/architecture tests and
336 Worker tests); `check-worker-architecture.mjs` confirms 109 reachable
runtime modules and no cycles. No provider, credential, admission, budget,
resource, or deployment was changed.

## 2026-12-04 — A466: run backup commands in the installed Gateway runtime

Reproduced the PR review finding: invoking the documented backup CLI with
system Python and `PYTHONPATH` unset fails before argument parsing because
`gpu_gateway` is not installed there. Updated all three legacy backup and
restore-verification examples to use the pinned installation's
`/opt/gpu-control/venv/bin/python`. Added a smoke test that invokes the CLI
with the Gateway test interpreter and a runbook contract that rejects the
old system-Python form.

Validation: `gateway/tests/test_backup_generation.py` passes 25 tests and
`git diff --check` passes. The disposable worktree's virtual environment does
not contain pytest; the focused test used the existing repository Gateway
test interpreter with `PYTHONPATH` pointed at this exact worktree's `gateway`
and `src` directories. The earlier system-Python command fails as expected;
the installed-runtime CLI invocation succeeds. No Gateway host, backup,
database, provider, credential, permission, migration, or production state was
changed. Exact-head CI and review remain pending.
# 2026-12-04 — A467: make an explicit MCP bearer the authenticated principal

Combined the explicit MCP bearer-principal hardening with the all-repository
GitHub source candidate. An Authorization bearer is validated as the MCP OAuth
identity and cannot fall back to a Sites identity header; the existing Sites
identity path remains when no bearer is supplied. Conflicting-owner and
invalid-bearer regressions remain part of the combined source.

Validation: all 337 Sites Worker tests pass; root and Gateway Python suites
pass; D1 migration replay and Worker build pass; `git diff --check` passes.
PR #84 head `33df0e40` passed all nine exact-head checks. Independent Security
Review found no issue in the explicit-bearer precedence path. PR #84 was merged
into the four-provider stack at `f496a9c5`; no provider, credential, deployment,
budget, admission, or experiment was used.

# 2026-12-04 — A468: integrate GitHub OAuth completion with run-state persistence

Integrated the existing-installation GitHub App `update` callback from the
all-repository source branch with PR #72's compare-and-swap and monotonic
provider observation persistence. Kept the canonical
`persistProviderAdapterRunResponse` interface and generated adapter-state
validation, while normalizing the internal `claimed` state to public `queued`
without mutating the provider response. Retained all-repository read-only
authorization and the recovery-boundary observation normalization.

Validation at the integration worktree: Sites suite 338 passed; Gateway suite
684 passed, 26 skipped; root suite 792 passed, 1 skipped, 5 subtests passed;
Worker architecture remains acyclic across 109 runtime modules. No provider,
credential, deployment, budget, admission, migration, or experiment was used.
PR #84 head `33df0e40` passed all nine exact-head checks; independent Security
Review found no issue in the A468 delta. PR #84 merged into its feature-stack
base at `f496a9c5`.

# 2026-12-04 — A469: integrate architecture refactor against current contracts

Merged the architecture candidate with the latest provider stack in the isolated
PR #82 worktree. Kept current product behavior and repaired integration drift:
canonical training cleanup writes and projection, exact RunPod resource identity
at lease finalization, a single prepared-run persistence owner, shared canonical
JSON and digest functions, and one Gateway run-schema owner. Removed the
unreferenced duplicate Gateway workload registry, money parser, and five Gateway
provider import aliases after confirming no repository callers or documented
external contract (ADR 0313). Added synchronized CI configuration inventories
and refreshed the source graph counts. Renumbered parallel ADR histories without
deleting either history.

Validation: Sites 339/339 passed; Gateway suite passed with its configured
skips; root suite passed; `git diff --check` passed. No provider, experiment,
credential, deployment, production environment, or budget setting was touched.
Exact-head CI and PR review remain pending.

See [ADR 0322](decisions/0322-integrate-refactor-stack-with-current-provider-contracts.md).

# 2026-12-04 — A470: finish adapter contract integration exposed by exact-head CI

Exact-head CI for the first PR #82 integration commit exposed stale adapter
packaging assertions and a real missed application of ADR 0298: the Gateway
adapter plan and Hugging Face ZeroGPU boundary still repeated the immutable
artifact field checks. Both now use the provider-runtime canonical validator;
the Hub artifact reader continues to use the same contract. The canonical
SHA-256 predicate is shared for those artifact checks and completion fingerprints.
Updated the packaging guard to read Modal resource names from
`modal_resource_identity.py`, removed a duplicate RunPod endpoint assertion in
favor of the generated provider-catalog owner, and documented the existing
resource creation flags. Refreshed the Modal import-graph edge count.

Validation after correction: the exact Gateway provider-runtime CI command,
full Gateway suite, full root Python suite, focused adapter/runtime suite, and
Sites `npm test` pass locally. All nine exact-head GitHub checks pass on
`8de75e6fd2eb0fae6e25077b61f5af8f5c355933`; independent Security Review found
no actionable findings. Reconciled the A9 backlog evidence with ADR 0313 so it
no longer describes the retired aliases as active compatibility paths. The
initial CI failure was caused by stale assertions plus the missed shared-
validator integration; both are now covered at their canonical owners. No
provider, experiment, credential, deployment, production setting, or budget
was changed.

# 2026-12-04 — A471: reconcile historical provider-alias decisions

Cross-checked the provider-alias removal against the entire architecture
backlog and ADR history. Updated the older A172/A250 records and ADR 0312 to
state that their keep-alias choice was historical and was superseded by ADR
0313; the A9 current-state inventory now consistently describes the aliases as
removed. No source behavior changed.

Validation: architecture decision-link tests pass (2/2) and `git diff --check`
passes. Exact-head CI is rerun on push. This documentation correction was
covered by the A470 independent source review; no provider, credential,
deployment, production setting, budget, or experiment changed.

# 2026-12-04 — A472: centralize provider cleanup-envelope interpretation

Moved provider cleanup-state extraction and generated-vocabulary validation
into the existing `run_output_policy.js` lifecycle owner. Delegated status,
the owner run list, and adapter observation merge now consume the same
projection. Invalid values resolve to `unknown`; the run list still recognizes
its local pre-submit cancellation evidence, and legacy Colab/training state
continues through its separate historical contracts. Added an architecture
guard so those provider-envelope fields cannot be parsed inline again.

Validation at candidate commit `f830104d3b99ab1d2fcfb2e911b63be58e1d3eeb`:
all 341 Sites Worker tests pass, including the architecture guard, generator
checks, and Worker graph check (109 runtime modules, 415 static edges,
acyclic).
Focused delegated lifecycle, run-list, and adapter persistence tests pass
(23/23). No provider, credential, deployment, budget, admission, migration,
or experiment was used. Exact-head CI and independent review remain pending.

See [ADR 0323](decisions/0323-provider-cleanup-envelope-projection-owner.md).

# 2026-12-04 — A473: unify Modal configuration AST alias inspection

The Modal configuration ownership suite separately resolved `os.environ`
aliases when inventorying individual setting reads and whole-environment
handoffs. Moved that AST work to `modal/test_configuration_support.py`: one
alias-resolution pass now feeds both inventories. Separated app/resource/Secret
declaration tests into `test_modal_resource_ownership.py`, leaving the setting
and whole-environment-handoff owner maps with the configuration test. The CI
command includes both owners. Existing literal access and filtered
child-environment coverage is preserved.

Validation: the full Modal CI test subset passes (81 tests), including the
configuration ownership and adapter packaging contracts. Sites `npm test`
passes (339 tests); its Worker graph remains acyclic across 109 modules. No
runtime source, secret, provider, deployment, setting, migration, or experiment
changed. The first exact PR CI run caught that the helper filename caused the
Modal packaging-graph audit to count test support as a runtime module (52
instead of 51, with unchanged edges). Renamed it as an explicitly test-only
module, separated resource/secret declaration tests into their own CI-listed
owner, and verified the 51/86 package graph against the map. The corrected
source head `a68af6725d8a58391d6d160cb00691b4b3722348` passed all nine
exact-head GitHub checks, including the Modal package graph, Python
3.11/3.12/3.13, Sites Worker/D1, Gateway, Gateway API, and Gateway PostgreSQL
contracts. PR #88 remains a Draft; no deployment or provider call was made.

See [ADR 0324](decisions/0324-modal-configuration-ast-scanner-owner.md).

## 2026-12-04 — A474: separate provider observation persistence from plan-state projection

Moved provider terminal-result validation, artifact identity checks, bounded
result persistence, and monotonic provider-observation writes into
`training_provider_observations.js`. `training_plan_state.js` now owns only
owner-visible state projection and approved-plan reads; `training_tools.js`
imports provider writes directly from their owner. The persistence module
consumes generated lifecycle-state constants and does not depend on the
owner-visible projection. Worker architecture CI enforces the ownership and
one-way dependency.

Source commit `f793a9e08df999f9566be8e9591955f0d57d16e5`. Validation: Sites
`npm test` passes (341/341); the Worker dependency graph is acyclic at 110
reachable runtime modules / 417 static edges. `npm run build`
passes and packages all 110 modules. A first full run caught one leftover call
to the former terminal-state helper; the writer now reads the generated
lifecycle vocabulary directly, and the full rerun passes. Existing result
schemas, D1 fields, monotonic rules, and compare-and-swap writes are unchanged.
No migration, provider, credential, deployment, budget, admission, or
experiment was used. Exact-head CI passed all six checks on
`2f9240a6e56adb08d7859848b86e9927cf86eaca`. Independent Security Review found
no issues in the module split or its callers. PR #89 remains a Draft; no merge
or deployment occurred.

See [ADR 0325](decisions/0325-training-provider-observation-owner.md).

## 2026-12-04 — A475: give training status and cancellation reconciliation one owner

Moved status/cancel provider polling, cleanup projection, durable persistence,
and response reconciliation from `training_tools.js` into
`training_tool_reconciliation.js`. The MCP tool module now dispatches these
operations to that lifecycle owner while retaining its existing prepare,
preview, submit, registration, and source routes. The extraction preserves the
existing public envelopes, provider lifecycle semantics, cleanup gates, and
compare-and-swap persistence. Worker architecture CI now guards the direct
owner dependency and rejects lifecycle policy in the tool router. Source commit `13c0b873288c95fd4c1e237852239d4854e3c992`; the map records 111
Worker modules / 419 static edges. The first full local run caught one Python
architecture assertion that still looked for the cleanup projection in
`training_tools.js`; it now points to the new owner. Sites `npm test` passes
all 341 tests and `npm run build` packages all 111 modules. The full root suite
passes, as do focused ownership, map-count, and ADR-link checks. All six exact-head
GitHub checks passed on `02adab4dd3781f24ab382ad401c6ec8e154b8675`; PR #90 is
open as a Draft stacked on PR #89. No provider, credential, deployment, budget,
admission, migration, or experiment was used. No provider,
credential, deployment, budget, admission, migration, or experiment was used.

See [ADR 0326](decisions/0326-training-tool-reconciliation-owner.md).

Independent read-only security review of the exact PR #90 range found no new
security issues. The review covered the reconciliation owner, router handoff,
architecture guard, cleanup/state projection tests, owner/fingerprint binding,
provider polling, cancellation, and result exposure. The Codex Security scan
launcher could not resolve the worktree HEAD, so the exact Git range was
reviewed directly by an independent reviewer instead. No changes were needed.

## 2026-12-04 — A476: fail closed on conflicting cleanup evidence

An independent review of A472 found that historical provider responses can
contain cleanup assertions at multiple supported envelope paths. Conflicting
values (for example, top-level `pending` and nested `confirmed`) now project to
`unknown`, so run-list, result, and artifact reads cannot treat the run as
clean. Regression cases cover all three read paths, including a persisted
conflict that an older authenticated adapter observation cannot overwrite.
The existing legacy Colab-history projection remains separate.

Validation on source commit `caa0a4a5eb8bf70b6c28b2df8a92063a7e37ea93`:
Sites `npm test` passes (19 script/architecture and 344 Worker tests),
`npm run build` packages all 111 reachable Worker modules, root `pytest`
passes, and `git diff --check` passes. Independent Security Review confirms
the previous HIGH finding is closed and found no similar bypass. No provider,
credential, deployment, budget, admission, migration, or experiment was used.
All nine exact-head checks passed and PR #87 merged into the refactor stack at
`08f41e89`.

## 2026-12-04 — A477: reconcile the integrated stack and remove stale task duplication

Updated the architecture backlog and project status to reflect the actual
integration state: PR #84 and PR #87 are feature-stack merges, and PR #74 is the
current main-based consolidation candidate. Removed the stale A389/A390
"Active reconciliation" entries; the integrated observation and lifecycle
owners are A468/A474/A475, while historical live Modal cleanup uncertainty
remains A326. The backlog now has 437 unique task IDs with no duplicate
records.

An independent read-only Security Review of A459 at integrated PR #74 source
`8d7cf9a2` found no authorization bypass. It confirmed stable installation-ID
lookup with live owner identity, linked-user repository access, immutable
repository-ID binding, and exact one-repository read-only token scope;
transient API failures fail closed. The reviewer noted inaccessible
installation rows remain stored but are revalidated on each use.

GitHub reports PR #74 open, mergeable, and without submitted reviews. Four
workflow runs on `8d7cf9a2` passed (CI, Project bridge tests, provider/Gateway
contracts, and RunPod canary image publish). This is source validation only:
no main merge, Site deployment, owner OAuth completion, or provider execution
occurred. The documentation follow-up requires exact-head checks after push.

## 2026-12-04 — A478: reject ambiguous packaged GPU policy inputs

The Python control library's canonical GPU policy parser used `yaml.safe_load`,
which accepts duplicate keys by retaining the last value, and resource fields
were converted with `int()`, which treats booleans as integers. A single GPU
policy owner now rejects duplicate and non-string mapping keys, requires exact
integer schema version `1`, reads at most 256 KiB, and validates resource
counts, runtime, and VRAM as positive integers without boolean coercion. Cost
fields accept only finite positive numeric scalars. Canonical and packaged
policy files now pass through the same read/parse path; the policy schema and
valid policy values are unchanged.

Regression coverage in `tests/test_policy.py` exercises duplicate and
non-string keys, invalid versions, oversized files, boolean/float resource
values, boolean cost values, and existing valid/limit behavior. Focused local
validation passed for policy parsing, generated policy-resource sync, plan
validation, container policy, and RunPod v1/v2 policy contracts. No policy
value, provider setting, credential, admission flag, or external service was
changed. See ADR 0327 and `configuration-ownership.md`.

After review, the bounded read was tightened to cap raw bytes before UTF-8
decoding; invalid UTF-8 and non-mapping validator input now have explicit
regressions. The complete Python suite passed again (`PYTHONPATH=src pytest
-q`; one skipped), followed by `git diff --check`.

An independent read-only review found no material issue. It identified that
YAML merge expansion may create duplicate keys; this is now specified as
invalid in ADR 0327 and covered by a regression. Exact-head GitHub workflows
for CI, Project bridge tests, provider/Gateway contracts, and RunPod canary
image publish all passed on `99d1183b`.

## 2026-12-04 — A479: enforce effective policy at paid execution boundaries

The final plan builder and RunPod catalog offer selector consumed the
effective-policy mapping independently. They previously coerced integer
limits with `int()` or used Python equality, allowing values such as `True`,
`1.0`, or `"1"` to be interpreted as policy integers. The plan builder also
parsed its cost ceiling with a broad exception handler. Both boundaries now
reject non-mapping inputs, require exact positive integers for GPU count,
runtime and minimum VRAM, and require the plan cost ceiling to be a finite
positive decimal string. The public mapping shape is unchanged.

Regression tests cover boolean, float, numeric-string and zero limits as well
as non-mapping input. The complete Python suite passed (`PYTHONPATH=src pytest
-q`; one skipped), and `git diff --check` passed. No provider, credential,
budget, admission, deployment or experiment action occurred. See ADR 0328.

## 2026-12-04 — A480: give packaged YAML policies one strict parser

GPU resource policy, result-collection policy and paid-execution policy each
had their own YAML parser. Result and paid-execution inputs accepted duplicate
keys; `true` could satisfy an integer schema version of `1`; and the policy
files had no byte limit. Added `yaml_policy.load_yaml_policy_mapping()` as the
single 256 KiB bounded UTF-8/SafeLoader boundary, rejecting duplicate or
non-string keys including duplicates after YAML merge expansion. The three
domains keep their existing schema and semantic validators, with domain-owned
errors. Result and paid-execution versions now require exact integer `1`, and
paid concurrency requires exact integer `1`.

`tests/test_policy_resource_sync.py` now prevents policy owners from importing
PyYAML directly or bypassing the shared parser. The core graph changed from
56/225 to 57 modules/228 edges; the repository map now reports checked-out
source counts guarded by CI. Full Python tests pass (`PYTHONPATH=src pytest
-q`; one skipped), `git diff --check` passes, and the Worker graph check exits
successfully. Independent review found no material issue; the review's static
guard recommendation was incorporated. No provider, credential, budget,
admission, deployment or experiment action occurred. Exact-head GitHub checks
are pending. See ADR 0329.

## 2026-12-04 — A481: give Python schema versions one exact validator

Python treats `True` as equal to integer `1`. Direct `.validate_shape()` paths
in approved plans, lifecycle receipts/observations, result manifests, and
several RunPod evidence records therefore accepted boolean schema versions,
while loaders had separate exact checks. Completion evidence, human and
repository authorization, policy files, authenticated workload results,
Gateway signed authorization bridges, provider observations, candidate
receipts, local smoke results, and legacy plan projections also maintained
parallel version predicates. Added
`object_contracts.require_schema_version()` and routed these Python control
plane boundaries through it. Domain exceptions and established error messages
remain unchanged; serialized contracts and expected versions are unchanged.
A static ownership guard prevents local validators from returning, and
regressions cover direct plans/receipts/observations plus lifecycle JSON wrong
type and unsupported version handling. The core graph now reports 57
modules/240 edges.

The full root Python suite passes (`PYTHONPATH=src pytest -q`; one skipped),
the focused Gateway bridge/provider/local-backend suite passes (76 tests),
`python -m compileall -q src/gpu_control`, `git diff --check`, and the Worker
module graph check pass. Independent review found and prompted removal of one
remaining lifecycle parser copy; follow-up review found no issue. No provider,
credential, budget, admission, deployment, or experiment action occurred.
Exact-head PR #74 checks all passed at source `15e2e27d`; the PR remains open
and unmerged. See ADR 0330.

## 2026-12-04 — A482: give JSON-RPC request IDs one Gateway owner

The Gateway protocol dispatcher, protocol-header validator, and HTTP OAuth
challenge path each repeated the JSON-RPC identifier rule: accept strings and
integers while rejecting booleans, floats, nulls, arrays, and objects. Added
`gpu_gateway.protocol.normalize_jsonrpc_identifier()` as the single owner and
routed all three consumers through it. Existing protocol error codes and
invalid-ID behavior remain unchanged. Unit cases cover the valid and invalid
shapes, with an architecture regression preventing transport-local copies.

The full Gateway Python suite and full root Python suite pass; `git diff
--check`, core/Gateway `compileall`, and the Worker module graph check pass.
Independent review found one post-dispatch OAuth error path that still used
the raw ID; it now uses the shared normalizer, and the architecture guard
covers both OAuth error sites. Follow-up review found no issue. All exact-head
GitHub checks passed at source `2d24fcd5`; PR #74 remains open and unmerged. No
provider, credential, budget, admission, deployment, or experiment action
occurred. See ADR 0331.

## 2026-12-04 — A483: re-anchor the architecture map to PR #74

The repository map still measured Python and Sites hotspots at a PR #84 source
revision, and its training ownership paragraph described modules already
replaced by the plan-state, observation, and reconciliation owners. Refreshed
the hotspot measurements against PR #74 source `2d24fcd5`, including the
changed Gateway and result modules, and replaced the stale training layout.
Updated A455 to delegate mutable PR head/check/review state to GitHub instead
of snapshotting it, and marked A467 source-complete while explicitly retaining
the unmerged/undeployed boundary.

The document links and architecture-map graph guard pass. This is a source
documentation correction only; no provider, credential, budget, admission,
deployment, or experiment action occurred. See the repository map.

## 2026-12-04 — A484: reject ambiguous duplicate keys in Sites JSON

The shared Sites JSON codec previously delegated directly to `JSON.parse`,
which silently retained the last value for duplicate object members. Python
control-plane decoders reject duplicate keys, so equivalent JSON requests and
provider responses could be interpreted differently by the two runtimes.
Extended the codec with a structural scan that rejects duplicate decoded keys
at each object boundary before native parsing. Escaped-equivalent names such
as `"a"` and `"\\u0061"` are duplicates; equal names in sibling objects are
valid. Bounded body acquisition, UTF-8 decoding, domain shapes, and caller
error mappings remain unchanged.

Regression coverage exercises duplicates at the MCP request envelope, nested
objects, arrays, escaped names, sibling scopes, and valid JSON preservation.
The Sites architecture index, map, backlog, and ADR 0332 record the policy.
Focused JSON codec/request/response tests pass (14 tests), including an 8,000-level
valid JSON nesting regression; independent review found and prompted a fix for
the original recursive scanner's stack limit, then confirmed the iterative scan.
`git diff --check`
passes. The full Sites suite and Worker build passed before the following
A485 batch; PR #74 exact-head checks passed at `40afee60`. No provider,
credential, budget, admission, deployment, migration, or experiment action
occurred.

## 2026-12-04 — A485: share JSON-RPC request ID semantics across runtimes

Gateway rejected booleans, fractions, nulls and non-scalar IDs but accepted
integers too large for exact JavaScript representation. Sites passed arbitrary
parsed IDs through unchanged. Added one contract fixture consumed by both test
suites; both runtimes now accept strings and finite integral numbers within
the JavaScript safe-integer range, normalizing integral numeric spellings, and
reject invalid IDs before MCP authorization or tool dispatch. Invalid Sites
IDs return the existing JSON-RPC error envelope with `-32600`, a null ID, and
HTTP 400. Added direct parity and dispatch-boundary regressions. See ADR 0333
and the JSON-RPC ownership row in `repository-map.md`.

After independent review, explicit invalid IDs now take precedence over
protocol-version/header diagnostics in both authenticated runtimes. The
Gateway retains its unauthenticated ChatGPT linking challenge as the
transport-auth exception; that behavior has an integration regression. The
review found no remaining issue. Full Sites tests pass (349/349), full Gateway
and root Python suites pass, the Sites build packages all 111 reachable Worker
modules, ADR/map checks and `git diff --check` pass. Exact-head GitHub checks
will run after this batch is pushed. No provider, credential, budget, admission,
deployment, migration, or experiment action occurred.

## 2026-12-04 — A486: remove the unused duplicate Ed25519 key-ring owner

Repository-wide reference tracing found that `Settings` and every runtime
caller use `key_config.py`; the older `trusted_ed25519_keyring.py` had no
callers, while its separately assigned test module duplicated the Settings
contracts. Removed that dead implementation and consolidated its unique
domain-error checks into `test_key_config.py`. The active key-ring parser now
uses `gpu_control.json_object.load_json_value` for one strict JSON contract,
adds a 256 KiB whole-map bound, and rejects duplicate decoded keys while
preserving the existing 16-key, PEM-size, key-ID, cryptographic-type, and
public-error behavior. ADR 0278 is marked superseded; ADR 0334 records the
current ownership.

Validation: Gateway key-config/ownership and ADR/map tests pass (21 tests);
Gateway API-contract plus provider-runtime suites pass; the full root Python
suite passes. The Gateway import graph is 77 modules/229 edges and remains
acyclic; `git diff --check` passes. No credential, trust setting, provider,
admission policy, deployment, or experiment state changed.

Independent review then found that a Python string containing an unpaired
surrogate could escape the shared parser as `UnicodeEncodeError`. The key-map
boundary now maps that invalid encoding to its established `ValueError`, with a
regression case; the focused Gateway key-config, API-contract, provider-runtime,
and full root suites pass after the fix.

## 2026-12-04 — A487: give approved-plan typed fields one declaration

`ApprovedExecutionPlan.validate_shape` and `from_dict` each carried their own
integer, Decimal, and boolean field lists. Centralized those classifications
beside the wire-key contract and made both validation paths consume them.
Added an executable invariant that their groups are unique, disjoint, and
match the dataclass annotations and serialized keys. Schema-version handling
remains on its dedicated exact-version validator.

Validation: focused execution-plan, persistence, pricing, and provider
architecture tests pass; the full root Python suite passes; `git diff --check`
passes. Independent read-only security review found no actionable issue in the
field-group change. No provider execution, credential, budget, or deployment
state changed.

## 2026-12-04 — A488: reconcile live capabilities with the four-provider source

Read the connected ChatGPT GPU Control capability response at 12:26 UTC. It
reports owner access configured and authorized; Kaggle and Hugging Face free
routes enabled; RunPod enabled under its Sites $1 reservation; Modal CPU
available with a separate control-function fee; Modal GPU disabled; and paid
execution parked. Owner-selected GitHub training is blocked by
`GITHUB_CONNECTION_REQUIRED`, with its runtime profile/admission unavailable.
The deployed capability response still lists Google Colab as disabled, and
the connected tool catalog still exposes Colab connection/capability methods,
while the current source candidate removes Colab from selection and tool
contracts. This is recorded as a release mismatch, not execution readiness.

Only read-only capabilities were requested. Modal health was deferred; no
provider health probe, Sandbox, GPU experiment, cleanup, credential, admission,
deployment, or account setting was changed. The capability response does not
report whether or how much the separate control-function call was billed.

## 2026-12-04 — A490: refresh the owner training run projection

Read `training_list` through the connected ChatGPT MCP at 12:33 UTC. It
returned four MAP training attempts still projected as
`dispatching / cleanup_state=unknown`; three sources are registered, one
prepareable and two blocked by unconfigured execution profiles. This is a
read-only D1 projection, not current Modal evidence. No per-run status or
reconcile call, provider poll, submission, cancellation, cleanup, resource
deletion, credential action, or deployment occurred. Kept A326 open because
current provider terminal state and cleanup remain unverified.

## 2026-12-04 — A491: reproduce the live training projection mismatch

Rechecked the ordinary ChatGPT Sites MCP, production Site version, and Site
environment. The owner GitHub connection remains `connected=false`, and
`github_repositories` returns `GITHUB_CONNECTION_REQUIRED`. `training_list`
still reports four existing MAP runs as `dispatching / cleanup_state=unknown`.
Exact-run `training_status` calls report two succeeded and two failed, each
with cleanup unknown; a subsequent `training_list` remains unchanged. The
production status route also returns terminal/checkpoint metadata before
cleanup is confirmed. This reproduces a user-visible lifecycle inconsistency
and an output-release boundary defect.

The current Site is version 95, source SHA
`1910c7cf70c337386791eba0fbd5ebcf384c7b06`, not consolidated PR #74 head
`6ec42219dc65e8f2ed0a7fa0345342a25a768f28`. The exact-head PR candidate
already contains a shared persisted run projection, cleanup-gated results,
and reconciliation changes; `node --test
sites/gpu-control-sites/worker/training_tools.integration.test.js` passes all
14 cases. PR #74 checks remain green, but GitHub still reports
`REVIEW_REQUIRED` / `BLOCKED`, so that fix is not in production.

The production Modal GPU route is stopped by the non-secret Site setting
`MODAL_GPU_WORKLOAD_ADMISSION_ENABLED=false`. The current $30 monthly / $1
per-run Modal budget is a separate ceiling and does not enable that route.
Secret environment values were masked and were not inspected. This status
refresh changed no provider configuration, credentials, admission, budget,
run, resource, cleanup state, Site deployment, or repository state. Owner
GitHub authentication and required independent PR review remain release gates.

## 2026-12-05 — A492: distinguish GitHub browser state from GPU Control linkage

The owner-scoped `github_connection_status` and `github_repositories`
responses used `connected=false` to report that GPU Control had no persisted
owner-bound GitHub installation and linked-user authorization. Their wording
did not distinguish that record from ChatGPT owner authentication, a browser
session signed into GitHub, or an App installation performed on GitHub. That
ambiguity led the agent to describe an already authenticated browser as
unconnected.

Kept the durable connection predicate and all authorization behavior
unchanged. Updated both human summaries and the tool descriptions to define
what `connected` means, explicitly state what it cannot infer, and direct the
owner to complete the one-time callback flow. Added ChatGPT setup guidance and
an owner-scoped integration regression for configured-but-not-yet-linked
state. Recorded the contract in ADR 0336.

Validation: the owner-connection and MCP tool-contract Node tests pass (9
tests); the Worker architecture guard confirms an acyclic 111-module graph;
architecture-decision-link and status-contract Python tests pass (6 tests)
with `PYTHONPATH=src`; `git diff --check` passes. The initial Python invocation
without `PYTHONPATH=src` did not load the package and was rerun with the
repository's documented source path. This is a source/docs correction only;
no GitHub OAuth flow, connection record, credential, provider, budget,
admission, deployment, or experiment state was changed.

## 2026-12-05 — A493: reconcile GitHub source and live connection evidence

At 2026-12-05 06:05 JST, the owner-scoped GPU Control MCP returned
`configured=true`, `setup_configured=true`, and `connected=false`; the
repository-list tool returned `GITHUB_CONNECTION_REQUIRED` with no repositories.
The currently connected tool catalog still describes a selected-repository
installation flow. The owner reports that the GitHub App installation is saved
for All repositories; that GitHub-side setting alone does not establish the
owner-bound callback record in GPU Control.

Read-only GitHub inspection found PR #74 open and unmerged, based on `main`
`7c4ea0b0649c8b87ab0b92b6dc5eb528f84726cb`, with current head
`745f71137b4daf686ad7802aae7a85dc169a430c`. Its four exact-head workflow runs
completed successfully, and the pull-request review list returned no submitted
reviews. The PR description still documents an older source head, which is
stale metadata; GitHub remains authoritative for mutable review and check
state. The source at the PR head supports both `install` and `update` callbacks
and all-or-selected installation scope, while `main` and the live MCP contract
remain older. The local follow-up commit `2a3ab849` only clarifies connection
state wording and is not part of the remote PR.

The last recorded Sites version remains version 95 at source SHA
`1910c7cf70c337386791eba0fbd5ebcf384c7b06` from 2026-12-04 22:22 JST; it was
not re-read in this check. The MCP reports configuration presence, not whether
secret values are correct; secret values were not inspected. No repository was
read, and no OAuth flow, credential, provider, budget, admission, deployment,
or experiment state was changed.

Validation: `tests/test_project_status_contract.py` and
`tests/test_architecture_decision_links.py` pass after keeping mutable PR
revision/check snapshots in this append-only evidence log and leaving the
Project Status section delegated to GitHub. `git diff --check` passes.

## 2026-12-05 — A494: give owner GitHub setup instructions one source

The Sites README still said GitHub installations were selected-only, claimed
the linked-user OAuth token was discarded, and described a forward migration
as invalidating installation bindings. These claims conflicted with the
current source contract and the detailed ChatGPT setup guide. Replaced that
duplicated procedure with a concise security/lifecycle summary and a link to
`docs/CHATGPT_SETUP.md#connecting-owner-repositories-on-github`, which now owns
scope, authorization, server settings, migration, and use instructions. Added
ADR 0337 and extended the existing GitHub setup-guide ownership test to reject
the stale copies and require the canonical link.

Validation: Sites `npm test` passes all 350 Worker tests and 20 script and
architecture tests; the Worker graph remains acyclic across 111 runtime
modules. `PYTHONPATH=src pytest -q tests/test_project_status_contract.py
tests/test_architecture_decision_links.py` passes all 6 tests, and
`git diff --check` passes. No runtime behavior, migration, credential,
provider, or deployment setting changed.

## 2026-12-05 — A495: verify GitHub App runtime setting presence

At 2026-12-05 06:15 JST, Sites returned the GPU Control project as active,
with latest saved version 95 from source SHA
`1910c7cf70c337386791eba0fbd5ebcf384c7b06` and runtime environment revision
70. The owner-scoped MCP still reports `configured=true`,
`setup_configured=true`, `connected=false`; repository listing remains blocked
with `GITHUB_CONNECTION_REQUIRED`. The connected MCP catalog still describes
the selected-only GitHub flow. PR #74 contains the newer all-or-selected and
`install`/`update` callback source; it is not the source SHA of saved version
95.

The production environment inventory includes all seven GitHub App setting
names in the source setup contract: App ID, slug, private key, OAuth client ID,
OAuth client secret, callback URL, and token-encryption key. The Sites API masks
secret values, so their contents or cryptographic validity were not inspected.
Presence of these names and the MCP's `setup_configured=true` do not prove that
the user authorization callback was persisted or that migration 0050 is
deployed. The repository has no checked-in `.openai/hosting.json` or
Sites-specific Wrangler environment file; production settings are managed by
Sites, separately from this repository.

This confirms that missing environment-variable names do not explain the
current blocker. The observable mismatch is old deployed source plus the
missing owner-bound OAuth completion record. No environment variable was read
out, changed, or deployed; no database, provider, budget, admission, or
experiment state was mutated.

## 2026-12-05 — A510: reconcile saved installation scope with live GitHub tools

The owner confirmed that the GPU Control GitHub App installation was saved
with **All repositories** selected. Fresh owner-scoped production MCP reads at
08:11 JST still returned `configured=true`, `setup_configured=true`,
`connected=false`; `github_repositories` returned
`GITHUB_CONNECTION_REQUIRED` and an empty repository list. Read-only
capabilities also reported owner-selected training not ready, the Modal GPU
route disabled, and paid execution parked. No OAuth setup link was created or
opened.

The connected production tool descriptions still claim that only explicitly
selected repositories are available. The current PR #74 candidate source has
the all-or-selected installation contract, an All-repositories connection
response, and both `install` and `update` callbacks. GitHub currently reports
PR #74 open and unmerged; its `6199eb0a` head is the local worktree HEAD. The
candidate therefore has not corrected the live catalog. The saved App scope
is not the missing owner-bound OAuth record; no repository can yet be listed
through GPU Control. This is deployed-source lag plus incomplete owner
linkage, not evidence that the user's GitHub browser session is absent.

Updated `docs/STATUS.md` with the fresh evidence and kept the Site environment
inventory timestamp separate at 06:15 JST. No credential value, environment
setting, D1 migration, OAuth connection, provider, budget, admission,
deployment, or experiment was changed. No repository source was read through
GPU Control.

Validation: `git diff --check` passes. No tests were run because this batch
only refreshes the append-only evidence log and compact project status.

## 2026-12-05 — A511: separate completed task briefs from active architecture work

The architecture backlog had grown to 2,779 lines and mixed completed or
superseded task briefs with the current task pool. This made stale work appear
active and obscured the remaining release and security follow-ups. Moved 468
historical briefs to `docs/architecture/archive/refactoring-task-briefs.md`;
all 468 archived identifiers are unique. The active backlog is now 717 lines,
with only A455 (owner-bound GitHub source access after release), A324 (Sites
identity-header provenance), and A326 (existing Modal run cleanup evidence)
as open follow-ups. The architecture index and backlog link readers to the
archive and append-only evidence log.

Extended `tests/test_architecture_backlog_contract.py` to recognize both
compact and detailed task headings, enforce unique active task IDs, enforce
unique archived task IDs, and keep completed briefs outside the active pool.
Validation: focused backlog/decision-link tests pass (4/4); `git diff --check`
passes. This batch changes documentation and architecture contracts only; no
runtime, provider, credential, budget, deployment, or experiment state changed.

## 2026-12-05 — A512: refresh the repository's release-candidate pointers

The README still pointed readers to PR #81 as the current candidate, although
the consolidated main-based candidate is PR #74. Updated the README to identify
PR #74 and describe PR #81 as an earlier source-development path. Refreshed
`docs/STATUS.md` to the observed PR #74 head
`df4c61ba1881eb59d90f12f3e0aec6e229d5185b`: all exact-head checks pass,
`publish-image` was skipped after the image build, and GitHub still reports
`REVIEW_REQUIRED` / `BLOCKED`. Owner OAuth, Sites deployment, and provider
state observations retain their separate earlier timestamps. Confirmed that
`docs/RELEASE_MATRIX.md` explicitly identifies its 2026-11-23 table as
historical and points to Project Status as the current-state authority; no
matrix refresh was needed. No runtime setting, credential, deployment,
provider resource, or experiment changed.

Validation: backlog and architecture-link tests pass (4/4),
`git diff --check` passes, and the PR checks were refreshed on the exact head.

## 2026-12-05 — A513: reconcile live MCP tool and capability evidence

Fresh read-only production ChatGPT Sites MCP calls at 08:37 JST confirm that
the owner connection is configured but not linked (`connected=false`), and
repository listing remains blocked by `GITHUB_CONNECTION_REQUIRED` with no
repositories returned. The user-confirmed All-repositories GitHub App grant
therefore remains distinct from GPU Control's owner OAuth connection. The live
tool catalog still advertises selected-only repository wording and Colab
connection/capability tools; live capabilities still list Colab as disabled.
The source candidate on PR #74 has the all-or-selected callback contract and
removes Colab from active tool/provider selection, but is not deployed.

The same capability payload reports Modal GPU blocked by
`MODAL_GPU_WORKLOAD_ADMISSION_DISABLED` and owner-selected admission false,
while a nested budget projection reports `modal_gpu_admission_enabled=true`;
its owner-selected budget is unavailable while aggregate provider budgets are
ready. Recorded this as an inconsistent read model and did not treat it as
admission. No connection flow was restarted, and no health probe, provider
operation, experiment, credential, setting, budget, or deployment was changed.

Validation: read-only MCP responses and current PR/source evidence inspected;
focused status, architecture-backlog, and decision-link tests pass; no secret
or provider data was requested.

## 2026-12-05 — A514: remove dangling Git worktree registrations

The local repository had 60 registered worktrees. A read-only inventory found
one dirty primary worktree containing 125 existing changes; it was left
untouched. Eight other registrations were marked `prunable`, each because its
gitdir file pointed to a nonexistent location. `git worktree prune --dry-run
--verbose` listed exactly those eight entries. Ran the same prune without
`--dry-run`; it removed only their stale administrative registrations and
retained all branch refs. The repository now reports 52 registered worktrees.
No existing worktree directory or branch was deleted, and the current isolated
PR worktree remains clean.

Validation: pre/post `git worktree list --porcelain`; pre-prune status for all
registered paths; explicit Git dry-run; current primary-worktree status.

## 2026-12-05 — A515: bind the README candidate link to Project Status

The previous refresh corrected the README's current-candidate link, but the
project-status contract only required the README to defer mutable PR state to
GitHub. A future refresh could reintroduce a stale feature-PR pointer without
failing CI. Added a focused contract that extracts the consolidated main-based
PR URL from the canonical `docs/STATUS.md` section and requires the README to
name that same link. This adds drift detection without duplicating the PR
number as a test constant.

Validation: `tests/test_project_status_contract.py` passes (5 tests);
`git diff --check` passes.

## 2026-12-05 — A516: keep Modal setting documentation aligned with its owner map

Compared the executable `SETTING_OWNERS` registry in
`sites/gpu-control-sites/modal/test_configuration_ownership.py` with the
architecture inventory. Three declared Kaggle subprocess environment names
(`http_proxy`, `https_proxy`, and `no_proxy`) were described only as “lowercase
proxy equivalents,” so readers could not find them by name. Listed them
explicitly and added a test requiring every Modal runtime environment name in
the owner registry to appear in the architecture inventory. The test fails
with the omitted names if the docs drift again. No runtime behavior or secret
value changed.

Validation: focused Modal configuration-ownership tests pass (7 tests);
`git diff --check` passes.

## 2026-12-05 — A517: document the Gateway runtime setting inventory

The Gateway deployment-template test enforced source-to-template coverage,
but the architecture inventory did not name every Gateway runtime setting or
record its parser default and validation owner. Added a grouped inventory for
all 59 environment names across `Settings`, artifact capacity, workload
registry, local CPU policy, Modal SDK credentials, and rejected
paid/credit-authorization inputs. Added a regression test that derives the
names from their existing source owners and rejects an incomplete inventory.
The existing parser and environment ownership were not changed. This is
source-level documentation only; it does not reveal or verify hosted values,
secret grants, deployed revisions, or provider state.

Validation: `gateway/.venv/bin/python -m pytest
gateway/tests/test_deployment_environment_ownership.py -q` passes (6 tests);
`git diff --check` passes.

## 2026-12-05 — A518: reject a GitHub connection link with the wrong scope

After the owner reconfirmed the saved All repositories grant, a fresh
owner-scoped `github_connection_status` still reported `connected=false` and
`github_repositories` remained blocked. A single `github_connection_start`
call returned `repository_selection=selected`, which conflicts with the
requested scope and with PR #74's all-or-selected source contract. The
short-lived link was not completed or shared as an acceptable setup path.
Updated the operator Skill to inspect the returned selection and stop when it
does not match the requested scope, added a contract test for that instruction,
and refreshed Project Status. No OAuth callback, repository grant, credential,
provider state, or runtime setting changed. A455 remains open until release
and owner-bound repository listing succeed.

Validation: targeted operator-Skill and Project Status tests pass; Sites MCP
contract and Worker architecture checks pass; `git diff --check` passes.
## 2026-12-05 — A519: distinguish saved GitHub scope from stale Site release

At 09:15 JST, the GitHub installation page visibly showed the GPU Control
GitHub Read Access App with **All repositories** selected, read-only code and
metadata permissions, and Save disabled. This confirms the installation
setting is saved. Fresh production MCP reads still report
`connected=false` and `GITHUB_CONNECTION_REQUIRED`; that is the separate
GPU Control owner OAuth linkage, not a missing browser sign-in or unsaved
installation scope.

Sites reports version 95 (source `1910c7cf…`) as the current saved/live
version. The deployed MCP catalog still exposes Colab tools and selected-only
GitHub wording, while the consolidated PR #74 source supports all-or-selected
installation coverage and removes Colab from active selection. PR #74 remains
open and unmerged; its current exact-head Actions runs pass, the image
publication step is skipped, and the review list is empty. Updated the compact
Project Status to distinguish these layers and to use one current timestamp.

No owner OAuth flow was started, no environment or secret value was inspected,
and no repository was listed. No provider health call, experiment, credential,
setting, deployment, budget, admission, or provider resource changed. No tests
were run for this documentation-only refresh.

## 2026-12-05 — A520: rebind architecture and configuration summaries to current evidence

The repository map still labeled its measured import graph with source
`68858836`, even though the isolated consolidated PR worktree had advanced to
`76043cc7`. Re-ran the source graph guards against the current checkout: the
Python-core, Gateway, and Modal graph-count contract passes, and the Sites
Worker remains acyclic with 111 reachable modules and 419 static import edges.
Updated the map snapshot label to the exact current candidate revision.

The A11 summary also said that broad source-setting inventory remained open,
then later in the same paragraph said the Gateway's 59-name inventory and
several runtime owner maps were complete. Rewrote the summary to distinguish
completed source ownership coverage from still-unverified deployment-stage
values, hosted grants, and dynamic data flow. No configuration values or
provider state were read or changed.

Validation: `tests/test_architecture_map_graph_counts.py` passes; the Worker
architecture check reports 111 reachable runtime modules and no cycles;
`git diff --check` passes. No runtime behavior, credential, Site setting,
provider, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A521: keep Gateway authorization grammar coverage single-owned

`gateway/tests/test_provider_account_leases.py` duplicated the bounded
authorization-ID grammar and consumer-ownership assertions already covered by
`gateway/tests/test_authorization_lexical_contract.py`. Removed the duplicate
test and its now-unused imports, leaving authorization grammar ownership with
the dedicated authorization contract while the lease suite focuses on lease
identity binding, persistence, transitions, migration, and concurrency.

Validation: the two focused Gateway suites pass (12 tests); `git diff --check`
passes. No runtime behavior, provider state, credential, setting, budget,
admission, deployment, or experiment changed.

## 2026-12-05 — A522: refresh the architecture snapshot and release timestamps

The repository map still named `76043cc7` as the checked-out architecture
snapshot, although the current consolidated PR head had advanced to
`2f71aa959e499799aa54a866e5057e3d85cc0ac3`. Recomputed the map's Python core,
Gateway, and Modal graph counts from their existing source graph builders:
57/240, 77/229, and 51/86, all matching the map. The Worker architecture check
passes with 111 reachable modules and no cycles. Updated the map to the current
candidate head.

GitHub currently reports PR #74 open and unmerged at that exact head; all four
exact-head workflow runs succeeded and the review list is empty. Refreshed the
status-page GitHub timestamp separately from the still-valid 09:15 JST live
MCP/App/Sites observations and the 06:15 JST Sites environment inventory. The
provider execution policy remains `parked`; its pinned source values are
deliberate execution constraints, not deployment settings or mutable status.

Validation: source graph counts matched via the repository's graph-builder
functions, the Worker architecture check passed, and `git diff --check` passed.
The architecture-map pytest could not run because `pytest` is absent from both
the system interpreter and repository `.venv`. No runtime behavior, credential,
provider setting, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A523: separate Gateway lease lifecycle and persistence tests

`gateway/tests/test_provider_account_leases.py` mixed lease identity binding
and lifecycle transitions with schema migrations, persisted-owner boundaries,
and cross-store persistence races. Moved the latter group unchanged into
`test_provider_account_lease_persistence.py`; the original module now contains
only identity/lifecycle behavior. Added the new file to the Gateway API-contract
CI manifest. The two suites retain the same eight test functions and every
function body is byte-for-byte unchanged.

Validation: the lifecycle, persistence, and test-module-ownership suites pass
(11 tests); the Gateway test module contract confirms both files are assigned
to CI; `git diff --check` passes. No runtime behavior, database migration,
provider state, credential, setting, budget, admission, deployment, or
experiment changed.

Correction to A522's pytest note: the default interpreter and root `.venv` lack
pytest, but `gateway/.venv` has it. The architecture-map graph contract passed
in the combined focused pytest run recorded above.

## 2026-12-05 — A524: separate read-only migration preflight contracts

`test_migrations.py` combined five non-mutating `migration_status` checks with
schema changes and upgrade behavior. Moved the read-only contract tests into
`test_migration_status.py` and extracted `_legacy_v1` into
`migration_test_support.py`, the single builder shared by preflight and actual
migration tests. Added the new test module to the Gateway API-contract CI
manifest. All twelve test functions and the helper body remain byte-for-byte
unchanged.

Validation: the migration, preflight, and test-module-ownership suites pass
(15 tests); the module contract confirms both suites are assigned to Gateway
CI; `git diff --check` passes. No runtime code, schema, migration, provider,
credential, setting, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A525: refresh current architecture hotspot measurements

The architecture map's module-size baseline still cited PR #74 source
`68858836`. Recounted every named Sites Worker, Gateway, reusable-core, and
Modal module against PR #74 source `a4f75f108c57ac0df53973612055355624ed7a4c`;
all recorded line counts remain correct. Refreshed the hotspot baseline and
runtime-graph checkpoint to that same candidate source. The Worker graph guard
reports 111 reachable modules with no cycles; the core, Gateway, and Modal
graph-count contract passes.

The live PR snapshot was refreshed at 09:47 JST: PR #74 is open/unmerged at
that candidate source, all four exact-head workflows succeeded, the image build
job succeeded while publication was skipped, and no review submission exists.
The separate MCP/App/Sites observations and Sites environment inventory retain
their own timestamps in Project Status. No production setting, provider,
credential, budget, admission, deployment, or experiment changed.

Validation: `tests/test_architecture_map_graph_counts.py` passes, the Worker
architecture check passes, all named `wc -l` values match the refreshed map,
and `git diff --check` passes.

## 2026-12-05 — A526: separate backup quiescence and data-integrity tests

`test_backup_generation.py` combined atomic database/artifact backup behavior
with the independent precondition that every Gateway systemd unit is stopped
and that this state is attested in the backup manifest. Moved the seven
service-stop and legacy-attestation cases into
`test_backup_service_quiescence.py`; generation, artifact, and checksum cases
remain in `test_backup_generation.py`. Extracted the shared SQL/command fixture
into `backup_generation_test_support.py` and registered the new suite in the
Gateway API-contract CI manifest. All original test and fixture function bodies
are byte-for-byte unchanged.

Validation: the two backup suites and test-module-ownership suite pass (20
tests); the module contract confirms both test files are assigned to Gateway
CI; `git diff --check` passes. No backup data, database schema, runtime code,
provider, credential, setting, budget, admission, deployment, or experiment
changed.

## 2026-12-05 — A527: separate experiment plan admission from worker gates

`test_experiment_api_admission.py` combined owner-facing plan binding,
idempotent replay and submit authorization with worker-side paid authorization,
dispatch-time evidence revalidation, and cancellation/lease/approval race
fencing. Moved the five worker-start gate cases into
`test_experiment_api_worker_gates.py`; the original module now focuses on plan
preparation and submit eligibility. Added the worker suite to the Gateway
API-contract CI manifest. All nine original test functions remain
byte-for-byte unchanged.

Validation: the plan, worker-gate, and test-module-ownership suites pass (12
tests); the module contract confirms both files are assigned to Gateway CI;
`git diff --check` passes. No runtime behavior, database schema, provider,
credential, setting, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A528: refresh repository status against the current release and MCP state

The status page still labeled PR #74 head `a4f75f10` as current even though
the pushed candidate had advanced to `99079eed`. Refreshed the release snapshot
from GitHub: PR #74 is open/unmerged, the exact-head Actions workflows pass,
the image publication step is skipped, and no submitted review exists. Fresh
owner-scoped production MCP reads show the GitHub connection is still
`connected=false`, repository listing is blocked by
`GITHUB_CONNECTION_REQUIRED`, and the deployed tool catalog still exposes
selected-only GitHub wording and Colab tools. These are live/source release
mismatches; the owner reports that the All-repositories installation scope
was selected and saved during this session, but the UI was not re-opened for
independent confirmation. `policies/repository-state.yaml`
remains deliberately `parked`; its pinned workload commit and image digest are
execution constraints, not a pointer to the latest repository head.

Validation: GitHub reports all four exact-head workflows successful on
`99079eed896e28977fceed63d10132f078add18a`; the RunPod image build passed and
publication was skipped. Read-only MCP capability, GitHub connection-status,
and repository-list calls confirmed the owner-link blocker without a provider
health probe or experiment. `git diff --check` passes. No runtime, policy,
credential, provider, admission, deployment, or experiment changed.

## 2026-12-05 — A529: separate candidate-receipt lifecycle from RunPod lease cleanup tests

`test_experiment_api_provider_cleanup.py` combined a full free-candidate run
that verifies a signed resource-bound receipt and confirmed cleanup with two
Worker contracts for RunPod account-lease release and recovery before provider
submission. Split the candidate integration into
`test_experiment_api_candidate_cleanup.py` and the Worker ownership cases into
`test_worker_runpod_lease_cleanup.py`; registered both in Gateway API-contract
CI and removed the mixed module. All three original decorated test bodies are
byte-for-byte unchanged.

Validation: both focused suites and the Gateway module-manifest contract pass;
`git diff --check` passes. No runtime behavior, database schema, provider,
credential, setting, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A530: isolate PostgreSQL restore ownership from runtime-role ACL tests

`test_database_runtime_roles.py` combined the API/Worker/migration role ACL
contract with a separate restore-time security-definer ownership regression.
Moved the latter, unchanged, to `test_database_restore_ownership.py` and
registered it immediately after the runtime-role module in the existing
dedicated PostgreSQL CI manifest, preserving execution order. Removed unused
`Path` and `_store_transactions_as_role` imports from the remaining runtime
role test module; the helper's definition remains owned by its support module.

Validation: the original restore test body is byte-for-byte unchanged; both
modules import and collect in the focused PostgreSQL contract run, the Gateway
test-module manifest contract passes, and `git diff --check` passes. With no
`GATEWAY_TEST_DATABASE_URL`, the two privileged DB cases are expected to skip;
the dedicated CI job remains their execution environment. No database,
runtime, provider, credential, setting, budget, admission, deployment, or
experiment changed.

## 2026-12-05 — A531: isolate process-atomic provider intent tests

`test_postgresql_coordination.py` mixed generic PostgreSQL transaction,
admission and worker-claim races with the separate RunPod account-lease plus
submission-intent atomicity contract. Moved the process worker helper and
race test unchanged into `test_postgresql_provider_account_intents.py`,
registered it immediately after the coordination module in the same dedicated
PostgreSQL job, and removed now-unused multiprocessing imports from the
coordination module.

Validation: both moved function bodies are byte-for-byte unchanged; the new
module and existing coordination module collect, the Gateway CI manifest
contract passes, and `git diff --check` passes. The PostgreSQL process race
skips locally without `GATEWAY_TEST_DATABASE_URL` and remains assigned to its
dedicated CI job. No database, runtime, provider, credential, setting, budget,
admission, deployment, or experiment changed.

## 2026-12-05 — A532: remove duplicate Gateway Settings test module

`test_service_configuration.py` contained only seven tests whose complete
function bodies were byte-for-byte identical to the cases in
`test_settings.py`. The latter is the established Settings behavior owner from
A227; the later A436 split had reintroduced a second copy while moving the
same cases out of the lifecycle service module. Removed the duplicate module
and its API-contract manifest entry. All seven test cases remain in the single
`test_settings.py` owner; no assertion, runtime behavior, or public contract
changed.

Validation: focused Settings tests and Gateway test-module/manifest contracts
pass; `git diff --check` passes. No runtime configuration, provider,
credential, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A533: keep PostgreSQL OAuth rotation contracts single-owned

`test_postgresql_oauth_rotation.py` repeated the exact concurrent refresh-token
consumption and replacement-insert rollback tests already owned by
`test_postgresql_oauth.py`. Removed those two duplicate definitions and their
now-unused `ThreadPoolExecutor` and `GatewayError` imports. Kept the distinct
grant-revocation and predecessor-revocation races in the rotation module; all
four unique OAuth lifecycle cases remain in the PostgreSQL CI manifest.

Validation: both PostgreSQL OAuth modules collect and their Gateway manifest
contract passes; without `GATEWAY_TEST_DATABASE_URL`, the database integration
cases are expected to skip. `git diff --check` passes. No database, runtime,
provider, credential, setting, budget, admission, deployment, or experiment
changed.

## 2026-12-05 — A534: reject repeated Gateway test implementations

The existing module contract rejected repeated test names only within one
file, so identical cases could silently be copied across CI-owned test
modules. Added an AST-based ownership guard for top-level tests that share both
the same name and implementation across modules. This is grounded in the nine
duplicate implementations found while reviewing configuration and OAuth
ownership; their canonical cases remain in `test_settings.py` and
`test_postgresql_oauth.py`.

Validation: the test-module contract suite and affected Settings/OAuth suites
pass; `git diff --check` passes. The guard changes test structure only; no
runtime behavior, provider, credential, setting, budget, admission,
deployment, or experiment changed.

## 2026-12-05 — A535: refresh the architecture graph and hotspot snapshot

The repository map still labeled its current candidate graph and module-size
measurements with `a4f75f10`, although the candidate had advanced. Re-ran the
repository-owned graph checks against `feccc78b`: reusable core, Gateway and
Modal counts match their source guards, and the Worker graph remains acyclic
with 111 reachable modules and 419 static import edges. Recounted the named
Sites, Gateway, core and Modal hotspots; every listed line count still matches.
Updated the map's snapshot identity without changing the historical progress
records. These are source-structure facts only, not deployment evidence.

Validation: `tests/test_architecture_map_graph_counts.py` passes and the Worker
graph analyzer reports 111/419; all 28 listed hotspot line counts match the
checkout. `git diff --check` passes. No runtime, provider, credential,
setting, budget, admission, deployment, or experiment changed.

## 2026-12-05 — A536: refresh live GitHub owner-link evidence

The status record's owner-link and MCP-tool observations were from 09:59 JST.
At 10:40 JST, read-only owner-scoped calls still returned
`configured=true`, `setup_configured=true`, `connected=false`, and blocked
repository listing with `GITHUB_CONNECTION_REQUIRED`. The current ChatGPT MCP
descriptions still say selected-only and still expose Colab connection and
capability tools, while source PR #74 supports all-or-selected installation
coverage and removes Colab from the product tool surface. Refreshed
`docs/STATUS.md` with this release mismatch and the separate 09:15 JST App UI
observation. No install flow was started because its live description is still
selected-only, contrary to the owner's requested all-repository scope.

Validation: GitHub reports PR #74 open, unmerged and mergeable; all four
exact-head workflows pass at the current candidate and the review list is
empty. `git diff --check` passes. No capability, provider-health, prepare,
experiment, credential, budget, setting, admission, deployment, or provider
resource was changed or called.

## 2026-12-05 — A537: reconcile current owner-link and admission evidence

Refreshed the owner-scoped MCP reads at 10:50 JST. GitHub linkage remains
`connected=false`; repository listing is blocked by
`GITHUB_CONNECTION_REQUIRED`. The tool catalog still advertises selected-only
GitHub linking and Colab operations, while the unmerged PR #74 source has the
all-or-selected contract and retired Colab surface. A connection-start call
returned a selected-only flow; it was not used because the owner requested All
repositories. The GitHub App installation grant and GPU Control's separate
owner OAuth link remain different states.

The same capabilities response contained conflicting Modal GPU admission
facts: the provider entry was disabled with
`MODAL_GPU_WORKLOAD_ADMISSION_DISABLED`, the owner-selected lane was not
admitted and had no runtime profile, but the Modal budget row reported
`modal_gpu_admission_enabled=true`. The positive budget field is not evidence
that the parked provider route is open. Updated Project Status to record the
deployed/source mismatch and the inconsistent live projection without changing
provider configuration.

Validation: the canonical namespace contract generator check passes; the
focused Project Status, architecture-map, backlog, Modal packaging, and
namespace contract suites pass (28 tests); `git diff --check` passes. No
installation scope, credential, budget, provider admission, deployment,
experiment, or provider resource was changed; no provider health, prepare,
submit, or status operation was called.

## 2026-12-05 — A538: single-own provider adapter conformance and terminal semantics

The adapter conformance cases had been copied into both
`test_provider_adapter_contracts.py` and `test_provider_adapter_core.py`. The
contract module was absent from `gateway-ci.yml`, so only the duplicate core
copy ran in CI; the unowned copy had stale expectations and failed three tests
when collected directly. Kept the richer cases in the dedicated contract
module, removed the duplicate behavior-module copies, reused one shared fake
backend, and added the contract module to the existing provider/Gateway CI
command. Updated the artifact-repository assertion to derive its regex from the
canonical namespace/name contract rather than a removed field in the artifact
contract.

The Kaggle and Hugging Face backends also encoded the same terminal-state rule
as `state != "running"`. Added `Observation.is_terminal`, backed by the
generated `PROVIDER_TERMINAL_STATES`, and migrated both cleanup projections to
that shared meaning. Tests exercise both providers over every allowed provider
observation state.

Validation: all root Python tests pass (one expected skip); all Modal tests pass
except the MAP-specific module that requires the Modal package, which is absent
from this local environment. The provider runtime, packaging, conformance, and
adapter-core suites pass together. Lifecycle/artifact generators, Worker DAG,
and `git diff --check` pass. No provider, credential, admission, budget,
deployment, or experiment was changed or invoked.

## 2026-12-05 — A539: guard provider adapter test-suite registration

The A538 contract suite was previously absent from the Gateway CI invocation,
which allowed its copied local version to drift unnoticed. Added a packaging
contract that reads the specific Gateway CI test step and requires both the
separated contract and behavior modules to remain registered. This converts
the ADR's test-boundary decision into an executable regression guard.

Validation: the Modal packaging suite passes (20 tests), the complete root
Python suite passes (one expected skip), and `git diff --check` passes. No
runtime behavior, provider, credential, setting, budget, admission, deployment,
or experiment changed.

## 2026-12-05 — A540: centralize canonical text compatibility semantics

`workloads.py` and `capabilities.py` each wrapped the shared control-text
validator to translate its errors into the same stable legacy message. Moved
that semantic adapter into `text_contract.py` as
`require_nonempty_canonical_text`; both callers now use the shared function,
while the lower-level validator remains available where callers need its
more specific errors. Added a regression test for the preserved error text.

Validation: the focused text/capability suites pass (35 tests), the complete
root Python suite passes (one expected skip), and `git diff --check` passes.
The worktree remains source-only; no provider, credential, setting, budget,
admission, deployment, or experiment was changed.

## 2026-12-05 — A541: refresh component-state timestamps from current evidence

Updated the Project Status component table to use the 11:16 JST owner-scoped
MCP and Sites reads already recorded in A540. The Colab-tool catalog,
owner-selected training blocker, and deployment/source mismatch now carry the
same observation window as the activation summary.

Validation: the Project Status contract tests pass (5 tests) and
`git diff --check` passes. No external state or deployment was changed.

## 2026-12-05 — A542: report GitHub installation scope only after callback

A fresh owner-scoped `github_connection_start` call returned
`repository_selection="selected"` even though the owner had already saved the
GitHub App's **All repositories** setting. The start endpoint creates an
installation link; GitHub's installation callback is the first authoritative
source for the actual selection. Reporting `all` or `selected` before that
callback can mislead an owner into changing a correctly saved installation.

Changed the source response to `pending_user_choice`, clarified in the MCP
description that the link does not choose scope and that callback verifies the
actual selection, and added owner-connection contract assertions. Refreshed the
Project Status snapshot with the live mismatch. The previously generated
one-time link was not opened or used; no owner setting was changed.

Validation: the owner-connection integration and MCP tool contract suites pass
(9 tests); `git diff --check` passes. The fix is source-only in PR #74 and is
not live until the candidate is released. No provider, credential, setting,
budget, admission, deployment, or experiment was changed or invoked.

## 2026-12-05 — A543: separate provider plan contract from orchestration

`provider_adapter_core.py` combined fixed-workload plan and authorization
validation with provider dispatch, lifecycle observation, cleanup, and artifact
retrieval. Extracted canonical plan construction and fingerprinting, exact
input and authorization validation, run-ID validation, and result-envelope
construction into `provider_adapter_contract.py`. Migrated backend, submission,
and tests to that owner without compatibility wrappers. The orchestration core
now composes the contract and owns provider lifecycle behavior.

Added ADR 0340, updated the module ownership map and the guarded Modal graph
count to 52 modules and 90 edges, and refreshed the two extracted module line
counts. Modal adapter contract/core/submission/backend/packaging tests pass
(71 tests); architecture-map, decision-link, Project Status, and cleanup
architecture tests pass (12 tests). `git diff --check` passes. No provider,
credential, setting, budget, admission, deployment, or experiment state changed.
## 2026-12-05 — A546: give RunPod v2 HTTP transport tests a focused owner

`test_runpod_v2.py` mixed fixed execution-plan and payload contracts with HTTP
request construction, bearer authentication, response parsing, authorization
permits, and provider error handling. Moved the HTTP client cases to
`test_runpod_v2_client.py` and placed the deterministic plan builder in the
RunPod v2-specific `runpod_v2_test_support.py`. The offline gate fixture now
recognizes the new suite. The root Python CI already runs the complete pytest
suite, so no parallel manifest was added.

Validation: the focused RunPod v2 suites pass (32 cases), and the full root
pytest suite passes with one expected skip. The original test functions retain
their ASTs except for the cloud-input case, whose HTTP-client assertion is now
a separate focused test. `py_compile` and `git diff --check` pass. No production
code, external contract, provider setting, credential, deployment, or experiment
was changed.

## 2026-12-05 — A547: refresh the consolidated PR verification snapshot

After A546 was pushed, GitHub confirmed PR #74 at exact head
`56272210ee59b897dfca58a4eed5e39cf8aa9d42`. Its Python 3.11/3.12/3.13,
Sites Worker/D1, Project bridge, provider/Gateway, and RunPod image-build
workflow jobs all completed successfully; image publication was skipped. The
review list is empty, and the PR remains open, unmerged, mergeable, and not a
draft. Updated the compact status snapshot with that evidence while preserving
separate timestamps for older live connection and hosting observations.

No deployment, owner connection, provider setting, credential, or experiment
was changed. This documentation refresh does not close the PR's review,
release, or live-acceptance gates. Project Status contract tests pass (5), and
`git diff --check` passes.

## 2026-12-05 — A548: give Modal import-graph checks a focused owner

`test_architecture_graph.py` owned the Modal adapter graph builder, but the
acyclicity verifier and its real-graph, cycle-diagnostic, and dynamic-import
tests were in `test_provider_adapter_packaging.py`. That packaging suite
imported its graph helper from a separate test module, and the graph module had
no test cases. Moved those checks and the verifier beside the graph builder,
removed the cross-suite helper import, and added the new suite to provider CI.
The packaging suite now guards its own CI registration and the graph suite's
registration.

Validation: the Modal graph and packaging suites pass (22 tests) using the same
module inputs used by provider CI. The new suite is registered explicitly, and
the packaging guard confirms that registration. `py_compile` and
`git diff --check` pass. No production code or external contract changed.
## 2026-12-05 — A549: split workflow security tests by contract

`test_workflow_security.py` combined environment/secrets/token-permission
inventory checks with action pinning, credential scoping, publication
restrictions, and CI trigger policies. Extracted the four inventory tests into
`test_workflow_environment_inventory.py`; shared workflow discovery and YAML
inventory functions now have one test-specific owner in
`_workflow_security_support.py`. The remaining security suite no longer owns
inventory parsing. All 14 original test function ASTs are unchanged.

Validation: the focused workflow suites pass (14 tests), all 14 original test
function ASTs remain unchanged, and the complete root pytest suite passes with
one expected skip. `git diff --check` passes. No workflow behavior, production
code, or external contract changed.

## 2026-12-05 — A550: refresh PR state after architecture batches

Refreshed the compact Project Status snapshot after A548 and A549. At 12:29
JST, GitHub reported PR #74 open, unmerged, mergeable, and not draft; exact-head
CI jobs had passed and the review list was empty. The local worktree and remote
PR branch matched. The report keeps mutable head SHA on GitHub and retains
separate timestamps for the older owner-connection, Sites, environment, and
GitHub App observations.

No source behavior, deployment, owner connection, provider setting, credential,
or experiment changed. The required independent review, release, and live
acceptance gates remain open. The Project Status contract suite passes (5), and
`git diff --check` passes.

## 2026-12-05 — A551: reconcile saved GitHub App scope with live owner linkage

Re-opened the GitHub App installation page and confirmed **All repositories**
is selected, code and metadata are read-only, and Save is disabled. Fresh
owner-scoped GPU Control MCP reads still return `connected=false` and block
`github_repositories` with `GITHUB_CONNECTION_REQUIRED`. Compared live tool
guidance and the default-branch connection validator with consolidated PR #74:
the live path describes/requires selected-only installations, while PR #74
accepts both `selected` and `all`, leaves scope as a GitHub user choice, and
verifies the returned scope after callback. This explains why repeating Save
cannot connect the owner; the candidate is still unmerged and undeployed.

Updated Project Status with the observed distinction and current release gap.
Exact-head PR #74 checks are all successful except the image-publication job,
which is skipped; the image build succeeded and no review submission is
present. The Project Status contract tests pass (5) with `PYTHONPATH=src`, and
`git diff --check` passes. No installation scope, credential, provider
configuration, deployment, or experiment changed.
## 2026-12-05 — A559: split Gateway plan and result contract test owners

`test_contracts_v2.py` combined persisted-plan identity, selection binding,
legacy fingerprint compatibility and cost rules with provider-result identity,
GPU evidence, metrics and strict-field validation. Split these cases into
plan-owned and result-owned suites. Moved the common plan/result builders into
one test-only fixture module and registered both test owners in Gateway
provider-runtime CI. Plan and result cost fields retain separate validation of
finite/nonnegative and unknown values. ADR 0349 records the test ownership
boundary.

Validation: the two focused contract suites plus Gateway test-manifest/unique
ownership contracts pass (31 tests). No production schema, persistence,
migration, provider behavior, or external contract changed. The complete
Gateway provider-runtime CI suite passes, and root pytest passes (893 passed,
1 skipped, 5 subtests). The architecture decision/backlog and Project Status
contracts pass (9 tests). All four PR workflow runs passed on exact source head
`15361d8f`; GitHub showed PR #74 open/unmerged and no submitted review at
13:51 JST. The RunPod canary PR job built without pushing an image.

## 2026-12-05 — A560: reject contradictory cleanup claims before persistence

`run_output_policy.js` already owned provider-response cleanup projection, but
`provider_adapter_run_store.js` separately validated individual cleanup fields
and could persist one response with conflicting outer/nested claims. Added one
validator beside the projection and made the store call it before any state
write. The shared parser now owns extraction and vocabulary validation. The
read path still treats conflicting historical records as `unknown`, and
cross-poll cleanup ranks remain unchanged. Added persistence regressions for
all conflicting envelope pairs and extended the Worker architecture guard to
require validation before storage. ADR 0350 and the repository map record the
boundary.

Validation: full Sites `npm test` passes (354 tests), including the Worker
architecture guard and 112-module acyclicity check. Architecture decision,
backlog, and Project Status contracts pass (9 tests); `git diff --check`
passes. No D1 migration, external contract, provider configuration, credential,
budget, admission, deployment, or experiment changed. All four exact-head PR
workflow runs passed on code head `70f953ae`; the RunPod canary PR build used
`push: false`. The follow-up status-only head `c3e86bb7` also passed all four
workflow runs.

## 2026-12-05 — A561: split PostgreSQL runtime-role test contracts

`test_database_runtime_roles.py` combined the complete ACL matrix, role and
schema ownership, token-bound slot release, rollback atomicity, protected
writes, and secret-table read denial in one test. Moved its shared disposable
PostgreSQL setup into a module fixture and split these checks into five focused
tests. Kept the existing PostgreSQL CI manifest entry unchanged. An AST
comparison against the prior commit confirms all 62 privilege queries and all
62 expected values are preserved exactly. ADR 0351 records the ownership
boundary.

Validation: Python compilation passes; the focused module collects all five
tests and skips them as expected because this environment has no
`GATEWAY_TEST_DATABASE_URL`; PostgreSQL execution remains covered by the
existing service-backed CI job. `git diff --check` passes. No production code,
schema, migration, provider configuration, credential, budget, admission,
deployment, or experiment changed. Exact-head CI and PR state are pending push
and refresh.

## 2026-12-05 — A561 validation follow-up

Pushed implementation commit `fdcae5337a3ad1be4e6dc0586bb1fb3a37fbf2a3` to
PR #74. GitHub confirms the PR head matches this commit, remains open and
unmerged, and all four exact-head workflows completed successfully: CI,
Gateway/provider contracts (including the PostgreSQL manifest), Project bridge,
and RunPod canary image build (`push: false`). `gh pr view` reports the
submitted-review list empty. The PostgreSQL tests are exercised by the
service-backed Gateway workflow; the local run skipped them because no
PostgreSQL test URL was configured. Refreshed `docs/STATUS.md` at 14:17 JST.
No merge, deploy, provider call, GPU allocation, credential, or configuration
change occurred.

## 2026-12-05 — A562: split effective-role PostgreSQL Store paths

`test_database_runtime_store_paths.py` combined CPU terminal completion,
provider cleanup, pre-submission abort, observation-lock serialization, and
paid-authorization read behavior in one PostgreSQL integration test. Moved the
disposable database setup into a module-scoped fixture, promoted its run seeder
to a test-local helper, and split the five behaviors into focused tests. The
existing PostgreSQL CI manifest registration is unchanged. ADR 0352 records
these owners.

Validation: Python compilation and Gateway test-module/manifest contracts
pass. The five focused integration cases collect and skip locally because no
`GATEWAY_TEST_DATABASE_URL` is configured. An AST multiset comparison confirms
all 22 original assertions are still present. `git diff --check` passes. No
production schema, migrations, credentials, provider configuration, budgets,
admission, deployment, or experiments changed. Exact-head CI is pending.

## 2026-12-05 — A562 validation follow-up

Pushed implementation commit `af38cc22647a19c7da8c0d03b9bf855bb9c25f38` to
PR #74. GitHub confirms the PR head matches this commit, remains open and
unmerged, and all four exact-head workflows completed successfully: CI,
Gateway/provider contracts (including the PostgreSQL manifest), Project bridge,
and RunPod canary image build (`push: false`). The submitted-review list is
empty. The PostgreSQL-backed cases are covered by the Gateway workflow; local
runs skipped them because no PostgreSQL test URL was configured. Refreshed
`docs/STATUS.md` at 14:25 JST. No merge, deployment, provider call, GPU
allocation, credential, or configuration change occurred.

## 2026-12-05 — A563: centralize PostgreSQL runtime-role test setup

The ACL matrix and effective-Store PostgreSQL suites separately created a
Store, checked superuser access, initialized the schema, and applied the same
role SQL. Moved baseline initialization into the shared test-support module
and made both modules import it. The ACL suite now uses a second shared fixture
to create the unprivileged comparison role, seed three deliberate
preexisting over-grants, and reapply the policy SQL; this preserves the
existing revocation regression. Added an AST guard against local setup copies.
ADR 0353 records the shared fixture owner.

Validation: Python compilation passes. Gateway test-module, manifest, and
shared-setup architecture contracts pass; the ten PostgreSQL integration tests
collect and skip locally because no `GATEWAY_TEST_DATABASE_URL` is configured.
AST comparison confirms all 62 ACL queries and expected values and all 22
Store-path assertions remain. `git diff --check` passes. Production role SQL,
schema, migrations, credentials, provider state, and external contracts are
unchanged. Exact-head CI is pending.

## 2026-12-05 — A563 validation follow-up

Pushed `262524ec3d7842467b0cc41a9fabd1dd9ad3cc12` to PR #74. GitHub reports
the PR remains open and unmerged at this exact head, with all four workflows
successful: CI, Gateway/provider contracts, Project bridge, and RunPod canary
image build (`push: false`). The submitted-review list is empty. Gateway CI
covers the PostgreSQL manifest; local PostgreSQL cases were skipped because no
disposable database URL was configured. Refreshed `docs/STATUS.md` at 14:35 JST.
No production or provider state changed.

## 2026-12-05 — A564: generate Gateway provider observation states

Gateway's stable provider `Observation` duplicated the four state names
already owned by `provider-lifecycle-states.json` and generated for Worker and
Modal. Extended the existing generator to emit the same Python lifecycle
module into Gateway, and made `backend_contracts.Observation` use its generated
state tuple. Kept Gateway's extra artifact and candidate-receipt fields local;
the Gateway shape and the provider-runtime shape are not interchangeable. Added
a conformance test to Gateway's API-contract suite. ADR 0354 records the
boundary.

Validation: the 12 focused Gateway observation/state and manifest tests pass.
The full Gateway API-contract suite passes with one expected opt-in skip. Sites
`npm test` passes (354 tests), including generated-file freshness and the
112-module Worker acyclicity check. No database schema, migration, provider
configuration, credentials, budgets, admission, deployment, or experiment
changed. The first exact-head run exposed the expected architecture-guard
update: the root import-graph contract still required zero Gateway contract
dependencies. Narrowed that assertion to permit only the generated lifecycle
module, then the full root suite passed. At 14:46 JST, all four workflows passed
on PR head `08fc74e70c56bfeff9f442f864d5f1a787e0dba8`: CI, provider/Gateway
contracts, Project bridge, and RunPod canary build (`push: false`). PR #74 is
open and unmerged; no submitted review is present. The branch remains source-
only and is not deployed. Updated Project Status from these live GitHub facts.

## 2026-12-05 — A565: validate Gateway observation shape at its boundary

Gateway `Observation` previously validated the state but trusted its type hints
for the result mapping and candidate receipt, while `normalize_observation`
held a separate artifacts-container check. Moved these declared shape checks
onto the canonical dataclass boundary so direct backend values and converted
provider-runtime values are validated identically. Added malformed scalar and
array regressions for each field plus normalization-boundary cases. Cleanup
vocabularies remain provider/Gateway-specific and unchanged. ADR 0355 records
this decision.

Validation: full Gateway API-contract, repository Python, and Sites suites
pass; the Gateway API-contract suite has one expected opt-in skip and Sites
passes 354 tests. Exact-head PR CI passes all four workflows on
`3de5c390f325f313abd6d0a15bc91f169102408f`: CI, provider/Gateway contracts,
Project bridge, and RunPod canary build (`push: false`). The follow-up status
head `9bb5fceb331d59e90b67ba7943ed1c7e5c4a3463` also passes all four workflows.
GitHub reports PR #74 open and unmerged with no submitted review. No provider
execution, database migration, account configuration, credential, budget,
admission, or deployment changed. Refreshed Project Status; the candidate
remains source-only.

## 2026-12-05 — A566: validate Gateway inline artifact payloads

`Observation.artifacts` promised a tuple of `ArtifactPayload` but accepted any
tuple member, and `ArtifactPayload` did not enforce its annotated field types.
Added construction checks for tuple members and `artifact_id`, `data`, and
`media_type` primitive types. Kept artifact identity grammar, MIME syntax,
payload sizes, uniqueness, and filesystem rules with their existing owners.
Added malformed-member and malformed-field regressions. ADR 0356 records the
boundary.

Validation: focused Gateway recovery/artifact tests, the complete Gateway
API-contract suite, the repository Python suite, and Sites `npm test` pass.
All four exact-head workflows pass on `0db29aa30ddd13e64178c6ff4e855dcaf8c3143f`:
CI, provider/Gateway contracts, Project bridge, and RunPod canary build
(`push: false`). GitHub reports PR #74 open and unmerged with no submitted
review. No database, provider, credential, budget, admission, deployment, or
experiment state changed. Refreshed Project Status; the candidate remains
source-only.

## 2026-12-05 — A567: give Gateway run cleanup state one owner

Gateway-owned cleanup values were repeated across result validation, API
projection, worker execution/recovery, and provider-account lease persistence.
Centralized the four-value Gateway vocabulary and typed alias in
`gpu_gateway.run_state`, migrated runtime consumers, and added an architecture
contract test. Provider lifecycle cleanup claims remain separate because their
states describe external evidence, not Gateway-owned run bookkeeping. Applied
SQL migrations remain unchanged. ADR 0357 records the boundary. The backlog
heading now explicitly says its open-decision list is documentation, not a
ChatGPT UI or approval queue; no user action is pending there.

Validation: focused Gateway lifecycle/artifact tests and the full Gateway
API-contract suite pass. The first full repository run found a stale Gateway
graph edge count in `repository-map.md`; updated it from the executable graph
guard. Full-suite rerun is in progress. No provider, credential, budget,
admission, deployment, or experiment state changed.

### A567 verification follow-up — 2026-12-05 15:10 JST

The repository-wide `uv run --locked pytest -q` rerun passes (one opt-in test
skipped); `git diff --check` is clean. At exact head
`dd8ecc99c010854cd9cae28c10a6f3af5724975e`, GitHub reports all four PR
workflows successful: CI, provider/Gateway contracts (including PostgreSQL
contracts), Project bridge, and RunPod canary image build with `push: false`.
PR #74 remains open, unmerged, and source-only. `docs/STATUS.md` was refreshed
from these current PR and check facts.

## 2026-12-05 — A568: centralize optional persisted JSON decoding

The generic nullable `safeJson` helper lived in the experiment tool argument
contract and called native `JSON.parse`, bypassing the Worker's existing
duplicate-key-rejecting JSON codec. Moved the behavior to
`json_codec.parseJsonTextOrNull` and migrated registered prepare/artifact
discovery and `experiment_list` persisted-plan/result reads. Invalid records
retain the same null/skip behavior; duplicate-key records now fail closed.
Caller-owned validation and domain errors remain local. ADR 0358 records the
boundary and the repository map now names the additional consumers.

Validation: Sites `npm test` passes (355 tests), including malformed, duplicate
key, and non-text nullable-decoding cases. No schema, migration, provider,
credential, budget, admission, deployment, or experiment state changed. The
previous docs-only exact head `6eea570dae1e450070d4aed01aa7698a958fffbc` passed
all four GitHub workflows; exact-head CI for this source batch is still to be
run after commit.

### A568 verification follow-up — 2026-12-05 15:19 JST

At exact head `a0ce55212a5d3fdf4f48e2a2ee125ede48e7b87c`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build (`push: false`). The four focused repository architecture
contracts and the complete Sites suite pass locally. PR #74 is open and
unmerged; the submitted-review list is empty. Refreshed Project Status with
these live facts. No deployment or provider operation occurred.

## 2026-12-05 — A569: standardize optional Worker JSON reads

Migrated nullable/catch-fallback JSON reads for provider plans and responses,
run provenance receipts, persisted training observations/plans, Modal account
evidence, MCP OAuth redirect records, GitHub authorization snapshots, and
retired Colab result history to `parseJsonTextOrNull`. Existing length limits,
shape validation, and caller-specific error/fallback behavior remain at their
owners. A malformed provider handle deliberately remains throwing. Added an
architecture-check consumer list so modules cannot silently restore local
nullable JSON parsers. ADR 0359 and the repository ownership map record the
scope.

Validation: complete Sites `npm test` passes (355 tests; no skips), including
the graph/architecture guard. All changed optional paths now import the shared
strict codec; only the explicitly throwing provider-handle JSON read remains a
direct native `JSON.parse`. GitHub exact-head CI for A568 is green; A569 is
awaiting local repository docs-contract checks and new exact-head CI. No
provider/account/runtime state changed.

### A569 verification follow-up — 2026-12-05 15:24 JST

The four repository architecture/documentation contract tests pass. At exact
head `4077357384a53e6ff41d9ae54e0c12b56985e09e`, all four GitHub workflows
pass: CI, provider/Gateway contracts, Project bridge, and RunPod canary image
build (`push: false`). PR #74 remains open and unmerged with no submitted
review. Refreshed Project Status from these live PR facts. The branch remains
source-only and undeployed.

## 2026-12-05 — A570: give Worker JSON text one parser

Replaced the remaining Worker runtime calls to native `JSON.parse` with
`parseJsonText` or `parseJsonTextOrNull` from `json_codec.js`, including
training plans/results, RunPod receipts, execution specs, and persisted
parameters. Kept each existing error-catching boundary and size/shape check.
Extended the architecture guard so the codec is the only Worker runtime file
permitted to invoke native `JSON.parse`. ADR 0360 and the repository map record
the now-complete parser boundary.

Validation: Sites `npm test` passes (355 tests; no skips); the repository
architecture/ADR/backlog/status contract tests pass; `git diff --check` is
clean. A source scan confirms the only remaining Worker runtime calls to
native `JSON.parse` are inside `json_codec.js`. Exact-head GitHub CI will run
after commit. No database schema, migration, provider, credential, budget,
admission, deployment, or experiment state changed.

### A570 verification follow-up — 2026-12-05 15:29 JST

At exact head `6009b561bafb26a67ae479bc8bf97cecb53e6c60`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build (`push: false`). PR #74 is open and unmerged with no
submitted review. Refreshed Project Status from these current facts. This
candidate remains source-only; no production deploy or provider operation
occurred.

## 2026-12-05 — A571: use the strict JSON owner for GitHub source responses

`gpu_control.source` previously bounded GitHub API response reads but decoded
them with native `json.loads`, allowing duplicate object keys and non-finite
numeric values. Routed response bytes through `gpu_control.json_object` with
the existing 2 MiB ceiling; source-specific response validation and public
error mapping remain unchanged. Added duplicate-key/NaN/overflow rejection
coverage and included `source.py` in the AST architecture guard. ADR 0361
records the ownership boundary.

Validation: focused source/ownership tests pass (27 tests); the full repository
suite passes with one opt-in skip, and `git diff --check` is clean. No GitHub
access, provider, credential, budget, admission, deployment, database, or
experiment state changed.

### A571 verification follow-up — 2026-12-05 15:34 JST

At exact source head `2d9b1e66665ac36810d359dea1acb84fcf2a8ed1`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build with `push: false`. The docs-only follow-up head
`4e1c87017bf5e465a9eb709c96a956643569bfb4` also passes all four workflows.
PR #74 remains open and unmerged with no submitted review. Its candidate is
source-only and undeployed.

## 2026-12-05 — A572: use the strict JSON owner for Gateway OIDC

Moved bounded OIDC token/JWKS response decoding and encrypted-session JSON
decoding from Gateway-local `json.loads` hooks to `gpu_control.json_object`.
Kept HTTP streaming, content-encoding/content-length rules, response byte
limits, JWK lifecycle, and Gateway error translation at their existing owners.
Expanded the architecture consumer contract and added duplicate-key,
non-finite-number, and overflow rejection coverage. ADR 0362 records the
boundary.

Validation: the complete Gateway suite and full root Python suite pass (one
opt-in skip); focused Gateway auth, JSON-owner and import-graph contracts pass;
`git diff --check` is clean. No operational or external state changed.

### A572 verification follow-up — 2026-12-05 15:40 JST

At exact source head `9aef001a0664c0410b50856432c36a246bcf9b9a`, all four
GitHub workflows pass: CI, provider/Gateway contracts, Project bridge, and
RunPod canary image build (`push: false`). PR #74 is open, unmerged, and has no
submitted review. The source candidate remains undeployed.

## 2026-12-05 — A573: route Gateway HTTP JSON through the shared decoder

Replaced the local duplicate-key/constant hooks in `RequestBodyReader` with
`gpu_control.json_object.load_json_value`. The Gateway retains stream-size,
content-type, form parsing, and its existing `invalid_json` response contract.
The shared decoder also rejects finite JSON syntax that overflows to infinity.
Added exponent-overflow coverage and made the HTTP body reader an enforced
architecture consumer. ADR 0363 records the boundary.

Validation: the complete Gateway suite and full root Python suite pass (one
opt-in skip); `git diff --check` is clean. No operational or external state
changed.

### A575 verification follow-up — 2026-12-05 15:58 JST

At exact head `9a50c3816aa0173692f920efe13b9884b8f73d19`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build (`push: false`). PR #74 remains open and unmerged with no
submitted review. The candidate remains source-only and undeployed.

### A573 verification correction — 2026-12-05

The first exact-head Gateway contract run found one intentional wire-category
regression: `1e999` was rejected as a parse error, while the existing MCP
contract classifies it as `-32600 Invalid Request`. The second run found that
JSON non-standard constants (`NaN`) must remain parse errors. The root CI,
Project bridge, and RunPod canary build passed both times; only the Gateway API
contract workflow failed. The shared decoder now reports non-standard
constants separately from numeric overflow, retaining both established MCP
classifications. Full root tests also caught the RunPod result adapter's
field-specific error mapping for non-standard constants. The adapter now
handles the shared reason while preserving its field-level error message.
The corrected full Gateway and root suites pass (one opt-in skip), including
both JSON-RPC category checks and the RunPod field-path contract. Exact-head CI
passes for A574.

### A574 verification follow-up — 2026-12-05 15:55 JST

At exact corrected head `4105a976d189ddc53804f80f7de9c1f9f6975268`, all four
GitHub workflows pass: CI, provider/Gateway contracts, Project bridge, and
RunPod canary image build (`push: false`). PR #74 remains open and unmerged.

## 2026-12-05 — A575: use the strict JSON owner for experiment cursors

Moved owner-bound cursor decoding from native `json.loads` to
`gpu_control.json_object.load_json_object`, retaining the encoded 512-character
ceiling, exact schema, owner binding, and public `invalid_cursor` error. Added
duplicate-key rejection coverage and an architecture ownership guard. ADR 0365
records the boundary.

Validation: the complete Gateway suite and full root Python suite pass (one
opt-in skip); `git diff --check` is clean. No operational or external state
changed.

## 2026-12-05 — A576: strictly decode operator JSON configuration

Moved operator workload-registry and local CPU policy parsing to
`gpu_control.json_object.load_json_object`; both are now enforced architecture
consumers. Preserved workload inline-over-file precedence, demo fallback,
Pydantic/schema validation, and local CPU fail-closed admission. Added duplicate
field tests for each configuration source. ADR 0366 records the boundary.

Validation: Gateway API contract suite passes (one opt-in skip), the full root
Python suite passes (one opt-in skip), and `git diff --check` is clean. Exact-head
GitHub CI is pending after push. No provider, credential, budget, deployment,
database, or experiment state changed.

### A576 verification follow-up — 2026-12-05

At exact head `4d0dca73bb1d0b8aa4d2e18bf0f58e0307e8bde5`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The image build validated with publish disabled. PR #74
remains open and unmerged; this source candidate is undeployed.

## 2026-12-05 — A577: remove unused provider challenge implementation

Deleted unreferenced `provider_account_challenge.py`. The live lease store,
lease binding, and submission-intent contracts use
`provider_challenge.bind_provider_challenge` as their single validation,
canonicalization, and digest owner. Removed the stale canonical-JSON test
contract, marked ADR 0269 superseded, and added ADR 0367. No runtime caller or
external contract required the removed helper.

Validation: focused provider lease, intent, configuration-ownership, test-structure,
and canonical-JSON tests pass. The full root suite and architecture graph tests
pass after updating the repository map from 78 to 77 Gateway modules (233 edges
unchanged); `git diff --check` is clean. Exact-head CI is pending after push.

### A577 verification follow-up — 2026-12-05

At exact head `e969692bffac64e535f337c831feca410b0a5cc4`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The build validated with publishing disabled. PR #74
remains open and unmerged; the source candidate remains undeployed.

## 2026-12-05 — A578: use shared JSON codecs at provider boundaries

Moved Modal Sandbox metric parsing to `gpu_control.json_object.load_json_object`
and added duplicate-key, NaN, and exponent-overflow cases. Invalid optional
metrics are omitted while terminal state remains exit-code based. Provider
challenge identity bytes now use `gpu_control.canonical_json.canonical_json`,
with normalization through the strict object decoder. Added both modules to the
automatic JSON-owner contract. ADR 0368 records the interface and behavior.

Validation: focused backend, lease, intent, canonical-JSON, and architecture
ownership tests pass; the full root and Gateway API contract suites pass (one
opt-in skip each), and `git diff --check` is clean. Exact-head CI is pending.

### A578 verification follow-up — 2026-12-05

At exact head `535391a1e1399e176fa8469b54398e1118cef2b8`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The image build validated with publishing disabled. PR #74
remains open and unmerged; the candidate is source-only and undeployed.

## 2026-12-05 — A579: share JSON decoding with Project Control

Replaced `project_control.runner.load_json`'s duplicate-key and non-standard
constant parser with `gpu_control.json_object.load_json_value`. Preserved the
runner's `duplicate_json_key`, `nonfinite_json`, and `invalid_json` rejection
messages and caller-owned size/schema checks. Added the runner to the enforced
JSON decoder consumer set. The isolated container's generated config parser
remains local to its minimal image boundary. ADR 0369 records the decision.

Validation: Project Control runner tests and the JSON ownership architecture
test pass; the full root Python suite passes (one opt-in skip); `git diff --check`
is clean. Exact-head CI is pending.

### A579 verification follow-up — 2026-12-05

At exact head `c1a05573d0747bb32a77f27f4a6222532ea40a2e`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The image build validated with publishing disabled. PR #74
remains open and unmerged; this source candidate is undeployed.

### A579 verification follow-up — 2026-12-05

At exact head `c1a05573d0747bb32a77f27f4a6222532ea40a2e`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The image build validated with publishing disabled. PR #74
remains open and unmerged; the source candidate remains undeployed.

## 2026-12-05 — A580: share lowercase-hex syntax with Project Control

Replaced Project Control's local commit SHA and image digest regexes with
`gpu_control.hex` patterns. Extended the existing architecture check to scan
Project Control runtime modules as well as core and Gateway code. The first
focused check caught the remaining inline `sha256:` regex; that check was
migrated too. ADR 0370 records the syntax owner.

Validation: Project Control runner and hex-owner tests pass; the full root
Python suite passes (one opt-in skip), and `git diff --check` is clean.
Exact-head CI is pending.

### A580 verification follow-up — 2026-12-05

At exact head `25b835b8a83f428ea814360958431f8c91ec3b2b`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The image build validated with publishing disabled. PR #74
remains open and unmerged; the source candidate is undeployed.

### A580 verification follow-up — 2026-12-05

At exact head `25b835b8a83f428ea814360958431f8c91ec3b2b`, all four GitHub
workflows pass: CI, provider/Gateway contracts, Project bridge, and RunPod
canary image build. The image build validated with publishing disabled. PR #74
remains open and unmerged; this source candidate is undeployed.

### A580 correction — 2026-12-05

A source recheck found that `project_control.runner.container_args` still had
an inline `sha256:[a-f0-9]{64}` expression. The earlier owner guard only
searched the `[0-9a-f]` ordering, so it missed this equivalent spelling and
the prior completion note overstated the migration. Replaced it with the
existing `SHA256` compiled from `gpu_control.hex`, extended the guard to catch
both lowercase-hex character-class orderings, and added an uppercase digest
rejection case. This correction makes the stated A580 ownership invariant
true in the source candidate; CI verification follows on the new head.

### A580 verification follow-up — 2026-12-05

After the correction, exact PR head `5a793d03e540e36e4cfc5d90bc233f093324d62b`
passes all required GitHub checks: Python 3.11–3.13, Sites Worker and D1,
Trusted reference container, Gateway, Gateway API/PostgreSQL contracts,
Project bridge, and publish validation. The publish-image job is skipped by
the PR condition. PR #74 remains open and unmerged; the candidate is
undeployed.

## 2026-12-05 — A581: give Ed25519 signature text one wire-format owner

Moved the repeated 64-byte Ed25519 signature URL-safe Base64 alphabet, length,
canonical-pad-bit validation, and encode/decode implementation into
`gpu_control.signature_encoding`. Provider observations, signed
authorizations, and candidate receipts retain their domain claims, cryptographic
verification and public error classes, translating only the narrow codec
errors. This also makes the three domains consistently reject noncanonical
unused Base64 bits. Added round-trip, invalid alphabet/length, canonical-bit,
and architecture-ownership checks; recorded ADR 0371 and refreshed the module
map and backlog.

Validation: core signature codec and architecture-ownership suites pass (26
tests); Gateway signed-authorization, candidate-receipt, and provider-evidence
suites pass (34 tests). Python compilation and `git diff --check` pass. No
external provider, credential, setting, deployment, or experiment state
changed. Exact-head GitHub CI remains the cross-project integration gate.

### A581 verification follow-up — 2026-12-05

The corrected graph-count snapshot at PR head
`f456b9b5ecacd97634cd087af758f8984a3aade7` passes all required GitHub checks:
Python 3.11–3.13, Sites Worker and D1, Trusted reference container, Gateway,
Gateway API/PostgreSQL contracts, Project bridge, and publish validation. The
publish-image job is skipped by the PR condition. Full local root and Gateway
test suites also pass, each with one expected skip. PR #74 remains open and
unmerged; no deployment or external execution occurred.

## 2026-12-05 — A582: route Sites Worker lowercase-hex checks through its codec

Moved Worker-local lowercase-hex rules in provider-adapter run IDs and
fingerprints, GitHub installation OAuth states, MCP GitHub OAuth state,
training digests, and MAP checkpoint names to `hex.js`. Compound request IDs
and checkpoint filenames compose its shared fragments. Updated the architecture
guard to catch both `[0-9a-f]` and `[a-f0-9]`, which exposed why the old guard
had missed these copies. Added rejection cases for newline-suffixed result
digests and checkpoint filenames. ADR 0372 records the boundary; the repository
map names the Worker lexical owner.

Validation: full Sites verification passes (355 tests), including the worker
architecture guard and newline regressions; the full root Python suite passes
with one expected skip. `git diff --check` is clean. Exact-head GitHub CI is
pending after the independent commit is pushed. No provider, credential,
deployment, setting or experiment state changed.

### A582 verification follow-up — 2026-12-05

At exact PR head `6e7bbeeb26733a4939f5bf1940c6ba88f6298b62`, all required
GitHub checks pass: Python 3.11–3.13, Sites Worker and D1, Trusted reference
container, Gateway, Gateway API/PostgreSQL contracts, Project bridge, and
publish validation. The publish-image job is skipped by the PR condition. PR
#74 remains open and unmerged; the candidate is undeployed.

## 2026-12-05 — A583: centralize fixed-length OAuth Base64URL validation

Added `isCanonicalBase64Url(value, byteLength)` to the existing Worker
Base64URL codec. OAuth state, S256 challenges, public client IDs, authorization
codes, and access/refresh token suffixes now validate decoded byte length and
canonical re-encoding through that one function. MCP and OAuth token prefixes
remain with their domain owners. The general-purpose decoder retains its prior
behavior. Added pad-bit and byte-count vectors plus a guard against duplicate
32/43-character Base64URL checks. ADR 0373 records the contract.

Validation: full Sites suite passes (356 tests), including the expanded
architecture guard. The full root Python suite passes with one expected skip;
`git diff --check` is clean. The initial full Sites run surfaced existing test
fixtures whose repeated-character bearer tokens were not canonical Base64URL
encodings; updated those fixtures to canonical 32-byte token text and reran the
full suite successfully. No provider, credential, deployment, setting, or
experiment state changed.

### A583 verification follow-up — 2026-12-05

At exact PR head `071c828d0abd74ee2eb8d1e46c66c93ae5da221d`, all required
GitHub checks pass: Python 3.11–3.13, Sites Worker and D1, Trusted reference
container, Gateway, Gateway API/PostgreSQL contracts, Project bridge, and
publish validation. The publish-image job is skipped by the PR condition. PR
#74 remains open and unmerged; the source candidate is undeployed.

## 2026-12-05 — A584: make architecture graph counts single-source

Replaced the duplicated graph measurements in `repository-map.md` with one
four-row table and refreshed its code checkpoint to A583 source `071c828d`.
Re-measurement reported Python core 58/241, Gateway 77/233, Sites Worker
112/452, and Modal provider runtime 53/93. The Worker edge count had risen from
423 while imports were added in A582/A583. Root graph tests enforce the Python
and Modal rows; `check-worker-architecture.mjs` now checks the Worker row
against its reachable static graph. Removed the duplicate lower count list and
recorded ADR 0374.

Validation: the full root Python suite passes (one expected skip), and the full
Sites suite passes (356 tests). Worker architecture analysis reports an acyclic
112-module graph; `git diff --check` is clean. No runtime behavior or external
state changed.

## 2026-12-05 — A585: give OAuth PKCE challenge derivation one owner

Moved the duplicated GitHub App and MCP OAuth S256 derivation into
`worker/oauth_pkce.js`, composing the existing SHA-256 and Base64URL codecs.
The shared boundary validates RFC 7636 verifier length and alphabet; the two
OAuth modules retain their flow policy and error mapping. Added the RFC 7636
known-answer vector and a source guard against reintroducing local derivation.
Validation: Sites suite passes (358 tests); the root Python suite passes with
one expected skip; the Worker graph remains acyclic at 113 modules / 455
static import edges; `git diff --check` is clean. Full OAuth flow tests pass
without changes to their external request or storage contracts.

### A585 verification follow-up — 2026-12-05

At exact code head `5e757a82d139b2964e9d9f313f4fe6ad0eed3cff`, required PR #74
checks pass: Python 3.11–3.13, Sites Worker and D1, Trusted reference
container, Gateway, Gateway API/PostgreSQL contracts, Project bridge, and
publish validation. The publish-image job is skipped by the PR condition. PR
#74 remains open and unmerged; the candidate is undeployed.

## 2026-12-05 — A586: give OAuth PKCE verifier validation one owner

Follow-up call-site inspection found the RFC 7636 verifier syntax duplicated
in the GitHub callback, GitHub token exchange, and MCP token exchange even
after challenge derivation had one owner. Added `isValidPkceVerifier` beside
the challenge operation and migrated all three callers. Existing HTTP and
domain error mappings remain at their boundaries. Extended the ownership
guard and tests for the RFC min/max lengths and invalid characters.
Validation: Sites suite passes (358 tests); the root Python suite passes with
one expected skip; the Worker graph is acyclic at 113 modules / 457 static
import edges; `git diff --check` is clean. Existing callback and token-exchange
tests confirm the established public error behavior remains intact.

### A586 verification follow-up — 2026-12-05

At exact code head `b49201c67c71102ea7c2c1e7a793d7200dd4129d`, required PR #74
checks pass: Python 3.11–3.13, Sites Worker and D1, Trusted reference
container, Gateway, Gateway API/PostgreSQL contracts, Project bridge, and
publish validation. The publish-image job is skipped by the PR condition. PR
#74 remains open and unmerged; the candidate is undeployed.

## 2026-12-05 — A587: give RunPod provider job IDs one syntax owner

Consolidated the exact RunPod Serverless provider job ID syntax used in the
API client, run lifecycle recovery, terminal lease recovery, and cleanup
receipt creation into `worker/runpod_identity.js`. Preserved caller-specific
errors and the broader account-lease persistence validator because it accepts
a different range. Added bounds/character tests and an architecture guard
against local copies. Validation: Sites suite passes (359 tests); the root
Python suite passes with one expected skip; the Worker graph is acyclic at 114
modules / 461 static import edges; `git diff --check` is clean.

### A587 verification follow-up — 2026-12-05

At exact code head `9f39b4988dcd1183a04e7b5df93392659101777f`, required PR #74
checks pass: Python 3.11–3.13, Sites Worker and D1, Trusted reference
container, Gateway, Gateway API/PostgreSQL contracts, Project bridge, and
publish validation. The publish-image job is skipped by the PR condition. PR
#74 remains open and unmerged; the candidate is undeployed.

## 2026-12-05 — A588: share ordinary experiment idempotency-key syntax

Source commit: `9680e778`.

Moved the ordinary 8–128 character idempotency grammar into
`worker/idempotency_key_contract.js`. Standard, registered, ZeroGPU, Gateway,
and RunPod prepare validators now use the shared predicate; the public MCP
schema imports its pattern from the same owner. Owner-training's 16–128
restricted alphabet remains a distinct contract. Added bounds/character tests
and guards against local copies or schema drift. Validation: Sites suite passes
(361 tests); the root Python suite passes with one expected skip; the Worker
graph is acyclic at 115 modules / 464 static import edges; `git diff --check`
is clean. Tests reject trailing-newline keys and confirm the public schema and
runtime predicate agree on accepted and rejected values.

### A588 verification follow-up — 2026-12-05

At exact code head `9680e778`, required PR #74 checks pass: Python 3.11–3.13,
Sites Worker and D1, Trusted reference container, Gateway, Gateway
API/PostgreSQL contracts, Project bridge, and publish validation. The
publish-image job is skipped by the PR condition. PR #74 remains open and
unmerged; the candidate is undeployed.

## 2026-12-05 — A589: generate MAP training label validation cross-runtime

Source commit: `0b0b2521`.

Consolidated the MAP `dataset` and `run_name` lexical rule into
`contracts/map-training-label.json`. A generator now emits the Worker
validator/schema pattern and the Modal Python `fullmatch` helper. Migrated MCP
schema validation, training input validation, MAP plan validation, and the
Modal job. Dataset containment and the distinct semantic roles remain at their
existing owners. Added exact-value boundary vectors, generated-file freshness,
architecture ownership checks, and Modal image packaging coverage.

Validation: Sites suite passes (361 Worker tests plus 21 script tests); root
Python suite passes with one expected skip; Modal focused backend and image
packaging suite passes (36 tests). Worker graph is acyclic at 116 modules / 467
static import edges; Modal runtime graph is 54 modules / 94 edges; `git diff
--check` passes. Initial checks caught stale graph counts in this map; updated
the canonical measurements before the passing runs. No provider jobs or live
resources were used.

## 2026-12-05 — A590: give padded standard Base64 decoding one Worker owner

Source commit: `c558be9d`.

Added `worker/base64.js` as the single exact-value padded standard Base64
validator/decoder. Migrated PEM parsing, account-scope keys, provider-adapter
HMAC configuration, RunPod completion markers and secret keys, and GitHub
training source contents. Each caller keeps its own encoded/decoded bounds,
key-length requirements, source whitespace normalization, and public error
code. The provider-adapter text contract now matches Python's strict standard
Base64 decoder. Base64URL remains a separate codec. Added malformed/padding/
line-terminator vectors, adapter configuration regressions, and an architecture
guard against duplicate grammar implementations.

Validation: Sites suite passes (363 Worker tests plus 21 script tests); root
Python suite passes with one expected skip; Worker graph is acyclic at 117
modules / 473 static import edges; `git diff --check` passes. No provider jobs
or live resources were used.

### A590 verification follow-up — 2026-12-05

Required PR #74 checks pass at A590 source commit `c558be9d` and at the
documentation checkpoint `8651e881`: Python 3.11–3.13, Sites Worker and D1,
Trusted reference container, Gateway, Gateway API/PostgreSQL contracts,
Project bridge, and publish validation. The publish-image job is skipped by
the PR condition. PR #74 remains open and unmerged; the candidate is
undeployed.

## 2026-12-05 — A591: give GitHub user-token syntax one owner

Source commit: `2d264949`.

Moved the duplicate `ghu_` access-token and `ghr_` refresh-token checks from
GitHub App installation binding and OAuth exchange/refresh into
`worker/github_user_token.js`. OAuth flow policy, expiry limits, identity
binding, storage, and stable errors remain at their existing owners. The shared
predicates reject trailing line terminators exactly, and the Worker architecture
guard prevents the duplicated grammar from returning.

Validation: Sites suite passes (365 Worker tests plus 21 script tests); root
Python suite passes with one expected skip; Worker graph is acyclic at 118
modules / 475 static import edges; `git diff --check` passes. No provider jobs
or live resources were used.

## 2026-12-05 — A592: enforce GitHub token kind at the vault boundary

Source commit: `195015a3`.

The owner-selected source flow persists the same GitHub OAuth tokens that
`github_user_token.js` validates, but the encryption boundary accepted a much
broader generic token shape. Updated vault sealing to use the shared access or
refresh predicate according to the token type. Invalid token-kind pairs and
trailing line terminators are rejected before encryption; identity-bound AES-GCM
storage, stable errors, and decryption of existing rows remain unchanged.

Validation: Sites suite passes (365 Worker tests plus 21 script tests); root
Python suite passes with one expected skip; Worker graph is acyclic at 118
modules / 476 static import edges; `git diff --check` passes. No provider jobs
or live resources were used.

## 2026-12-05 — A593: validate GitHub token kind after decryption

Source commit: `9553843a`.

The vault now applies the shared access/refresh token predicate to decrypted
plaintext before returning it to repository authorization or refresh callers.
Invalid persisted token kind, malformed text, or non-UTF-8 plaintext fails with
the existing `GITHUB_CREDENTIAL_UNAVAILABLE` error. Added an encrypted
wrong-kind regression fixture and an architecture guard for the read boundary.

Validation: Sites suite passes (366 Worker tests plus 21 script tests); root
Python suite passes with one expected skip; Worker graph remains acyclic at
118 modules / 476 static import edges; `git diff --check` passes. No provider
jobs or live resources were used.

## 2026-12-05 — A594: give custom-training artifact manifests one owner

Source commit: `ea9fd335`.

Added `custom_training_output_contract.py` as the authority for artifact
path syntax, path-derived IDs, manifest shape, size/count bounds and duplicate
rejection. Both the trusted job that emits manifests and the Modal backend
that validates result data now use it. Filesystem containment, regular-file
checks, byte verification and range reads remain at their existing boundaries.
Added contract tests and included the affected producer/backend tests in Modal
CI. The architecture map now reports 55 Modal modules and 96 static import
edges, all acyclic.

Validation: the focused artifact contract, custom-training backend, job and
architecture tests pass (21 tests); `git diff --check` passes. The repository
map graph guard passes after updating its measured source counts. No provider
jobs or live resources were used.

### A594 verification follow-up — 2026-12-05

The root Python suite passes (906 passed, 1 skipped, 5 subtests passed), and
the exact PR #74 head `0aeddfba42ede1b97602a93ea974a2b2b9eb12fd` passes Python
3.11–3.13, Sites Worker/D1, trusted reference container, Gateway,
Gateway API/PostgreSQL contracts, Project bridge, and publish validation.
`publish-image` is skipped by the PR condition. PR #74 remains open and
unmerged; this source candidate is undeployed.

The producer was then aligned with the shared artifact count and per-file
size constants in source commit `e849345f`; the affected 18 custom-training
artifact/backend/job tests pass. All required PR checks also pass at exact head
`e849345f4a945d60423a5faf1f63e755c9d8c059`, with `publish-image` skipped by
the PR condition.

## 2026-12-05 — A595: give custom-training metrics one contract owner

Source commit: `4b49e20a`.

Extended the shared custom-training output contract to metrics. The trusted
producer and provider-side backend now use the same validators for metric key
and value types, finite numbers, item count, payload size and manifest shape.
The producer retains duplicate-key JSON rejection and bounded file reading;
the backend retains independent validation of untrusted result data. Renamed
the contract module to `custom_training_output_contract.py` so its name matches
its full ownership. Added the metrics contract cases to the existing Modal CI
suite without adding a parallel test harness.

Validation: output-contract, backend, job and Modal architecture tests pass
(22 tests); `git diff --check` passes. No provider jobs or live resources were
used.

### A595 verification follow-up — 2026-12-05

The repository-map graph guard passes with 55 Modal modules and 96 import
edges. Exact PR #74 head `3031752c692f560673b0e188a759c78d93a100ff` passes
Python 3.11–3.13, Sites Worker/D1, trusted reference container, Gateway,
Gateway API/PostgreSQL contracts, Project bridge, and publish validation.
`publish-image` is skipped by the PR condition. PR #74 remains open and
unmerged; source is undeployed.

## 2026-12-05 — A596: give provider-runtime lowercase hexadecimal syntax one owner

Source commit: `0ce4b4ac`.

Added `provider_runtime/lowercase_hex.py` as the exact lowercase ASCII hex
validator and SHA-256 predicate. Replaced repeated fixed-length run ID,
fingerprint, nonce, capability, and digest expressions across the adapter,
provider runtime, MAP and custom-training modules. Prefix-bearing sandbox
handles and dependency lock hashes now delegate only their hex portion;
Git commit semantics remain owned by `provider_runtime.git_commit.py`.
Generated artifact-contract patterns and the independently packaged ZeroGPU
workload remain self-contained. Added the helper to explicit CPU API, MAP
training, and MAP checkpoint-reader image source lists, with regression guards
in both CI workflows. The initial placement outside `provider_runtime` failed
the Gateway compatibility image test because that image copies the package as
a unit; the helper was moved into the package in fix commit `0ce4b4ac`.

Validation: the full Modal module suite, exact Gateway provider-runtime CI
command, and full root Python suite pass locally; `git diff --check` passes.
The first PR CI run exposed the Gateway packaging boundary and the initial
failure was corrected in `0ce4b4ac`.

### A596 verification follow-up — 2026-12-05

The full Modal module suite passes, the Gateway compatibility/provider-runtime
suite passes using its CI command, and the root Python suite passes (906
passed, 1 skipped, 5 subtests). The architecture map records 56 Modal modules
and 121 static import edges; the graph remains acyclic. No provider jobs or
live resources were used. The configured immutable custom GPU runtime image
remains a separate release boundary; this source-only batch does not establish
that the image contains the changed runner modules. Exact PR #74 head
`0ce4b4ac736d1d42f0ce317c638d927edd9a980c` passes CI, GPU Control provider and
Gateway contracts, Project bridge tests, and the canary image build. The image
build did not publish an image (`publish-image` skipped). PR #74 remains open
and unmerged; source is undeployed.

## 2026-12-05 — A628: refresh the architecture-map source checkpoint

The map still cited `842a877c` after the provider-runtime source change at
`b9353e5c`. Re-ran `tests/test_architecture_map_graph_counts.py` against the
current source tree; all recorded graph counts match their architecture graph
builders. Updated the map checkpoint to `b9353e5c`, the latest source-changing
commit, and recorded the distinction between graph-count enforcement and
source-checkpoint freshness in the backlog. This is documentation maintenance;
no runtime code, database, provider, or hosted resource changed.

## 2026-12-05 — A629: make Worker observation conformance cases discriminating

Found a false-positive in the Worker half of the shared provider-observation
fixture: invalid cases used a default database run ID that differed from the
fixture's expected ID, so every case failed at the outer identity check. The
Worker test also ignored the fixture's scalar/array `result` values. Added one
test-only case-to-observation builder, used the matching database ID for both
valid and invalid cases, and forwarded explicit `result` values unchanged.
The Worker cases now exercise the intended result, cleanup, state, and nested
identity validations independently. Runtime validation and public contracts
are unchanged; the architecture graph counts are unaffected.

Validation: the focused run-store suite passes (10 tests), and the full Sites
suite passes (21 script tests, 367 Worker tests, and the Worker graph check at
120 runtime modules). No provider or hosted resources were used.

## 2026-12-05 — A630: unify persisted training evidence decoding

`training_run_projection.js` had two copies of the same bounded strict-JSON
decode, cleanup-alias validation, and canonicalization logic for terminal
provider results and provider observations. Replaced them with one private
reader parameterized by the allowed state set. The call sites still distinguish
terminal-only result recovery from the broader observation state set, and
result disclosure still requires independent persisted cleanup confirmation.
No state transitions, public fields, persistence writes, or runtime interfaces
changed.

Validation: the focused projection/state/lifecycle suites pass (12 tests), and
the full Sites suite passes (21 script tests, 367 Worker tests, and the Worker
graph check at 120 runtime modules). No provider or hosted resources were used.

The first PR CI run caught an architecture guard tied to the removed helper
name. Updated the guard to require one shared reader and the two distinct
allowed-state arguments. The failing check was an outdated implementation-name
assertion; no runtime behavior failed. Exact-head PR checks will be rerun after
this guard update is committed and pushed.

### A628 verification follow-up — 2026-12-05

After A630 changed the Worker runtime source, re-ran the architecture map graph
count test and Worker graph guard. Recorded graph counts still match and the
Worker graph remains acyclic across 120 runtime modules. Updated the map's
measurement checkpoint to runtime-source commit `120f2fee`; the hosted release
checkpoint remains separately owned by project status.

## 2026-12-05 — A631: validate persisted RunPod cleanup receipts

`runpod_cleanup_receipt.js` already validated receipts when creating them, but
`runpod_terminal_lease.js` trusted any parsed object whose `provider` field
was `runpod_gpu`. Added one validator for the three supported exact variants
and required terminal-lease recovery to use it before resuming a release. The
receipt job ID is also bound to both the persisted run and lease before any
transition; the internal ambiguous-TTL placeholder is accepted only with its
matching no-job receipt.
Compatibility review of the prior receipt constructors showed historical
no-job records may omit `provider_managed`; only that legacy variant accepts
the omission. Known-job and managed-status receipts require `true`. The
validator also rejects false values, unknown fields, mixed variants, invalid
job/null bindings, nonterminal status, and invalid timestamps. No migration,
persisted-record rewrite, or cross-provider receipt unification was introduced.
ADR 0410 records the boundary.

The first full Sites run correctly caught the new Worker import edge as stale
in the architecture map (120 modules, actual 490 edges versus recorded 489).
Updated the measured count; no runtime graph cycle was introduced.

Independent review found that the exact `unknown-${runId}` cleanup-pending
sentinel is syntactically valid under the provider job-ID grammar, so ordinary
job-ID validation could reject a legitimate retry after the sentinel had been
persisted. Moved the narrow TTL recovery exception ahead of the generic ID
check and added an integration regression that fails only the release update,
then retries from the persisted cleanup-pending state. The retry releases the
lease without creating another provider job.

Follow-up review also caught repeat status reads after release: the internal
TTL sentinel remains on the released lease, so exact same-run TTL evidence must
remain bindable in both `cleanup_pending` and `released` states. Limited the
exception to those states plus the exact run-derived sentinel, null run job ID,
and validated no-job TTL receipt. The integration cases now replay status after
release and verify the lease remains released without another provider create.
Independent follow-up review found no remaining correctness or compatibility
issue.

Validation: focused receipt and RunPod lifecycle suites pass (24 tests); full
Sites tests pass (21 script tests, 372 Worker tests, graph acyclic at 120
modules / 490 edges); root Python suite passes with its existing single skip;
`git diff --check` passes. No provider or hosted resources were used.
