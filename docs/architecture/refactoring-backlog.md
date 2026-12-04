# Architecture and product-fitness backlog

**Owner:** repository maintainers  
**Last refreshed:** 2026-12-04
**Scope:** make an ordinary ChatGPT request reliably run an authorized
owner-selected experiment on a compatible external compute provider, then
return verified results, while reducing architectural ambiguity.

**Selected provider scope (2026-12-01):** Modal, Kaggle, Hugging Face Hub/
ZeroGPU, and RunPod. Colab is retired from the product execution route by the
PR #81 source candidate; it must not be reintroduced as a selectable provider.
PR #81 is not merged or deployed, so current hosted availability remains
separate from this target decision.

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

- **A307 — Give control-plane JSON decoding one strict owner (implemented in this candidate):** migrate Gateway request, OIDC, session, local-worker, and Docker metadata decoding to `gpu_control.json_object`; reject duplicate keys and non-finite/overflow floats centrally while preserving boundary limits and error mappings. Extend the architecture guard through Gateway. See ADR 0183 and the progress log.

- **A306 — Give optional persisted USD values one finite/nonnegative invariant owner (implemented in this candidate):** `CostEvidence` and `ResultV2` repeated the same Decimal check. Share that predicate, retain `PlanV2`'s existing bounded field constraint as its authority, and remove its unreachable redundant validator. Preserve optionality, error text, and persisted bytes. See ADR 0182 and the progress log.

- **A305 — Give signed authorizations one canonical money parser (implemented in this candidate):** the paid- and provider-credit authorization bridges independently enforced the same canonical decimal string grammar, conversion, and finite-value check. Share only that lexical parse, retaining each domain's zero/positive policy and exact error mapping; add a behavior/ownership contract to Gateway CI. See ADR 0181 and the progress log.

- **A304 — Split provider-adapter cross-runtime contracts from lifecycle tests (implemented in this candidate):** move the shared byte/schema/artifact/lifecycle conformance cases out of the 599-line Modal provider-adapter core suite, give them a focused file and shared fake owner, and add the file to Gateway CI. See ADR 0180 and the progress log.

- **A303 — Separate RunPod pricing ownership guards from provider-shape guards (implemented in this candidate):** move the five AST checks for catalog offers, pricing evidence, canonical fingerprints, and inventory TTL into a focused pricing architecture test module. Preserve assertions and allow standalone pricing contract runs. See ADR 0179 and the progress log.

- **A302 — Share the Python environment-read inventory scanner (implemented in this candidate):** configuration ownership and CI workflow security tests separately parsed `os.environ`, `os.getenv`, imported aliases, and `validate_event`'s environment mapping. Use the existing architecture scanner module as the single test-only implementation and retain behavior fixtures for aliases and dynamic keys, including unpacked keyword calls. See ADR 0178 and the progress log.

- **A301 — Inventory Project Checks host context separately from declared workflow settings (implemented in this candidate):** `project_control/runner.py` reads GitHub-injected event/run identity and host-path variables that are not YAML `env` declarations. Record their validation/consumer owner and compare the documented names with the runner's AST reads, while retaining the separate scoped-token inventory. See ADR 0177 and the progress log.

- **A300 — Remove uncalled Gateway provider import aliases (implemented in this candidate):** after A299 migrated all repository callers, delete the five top-level Gateway alias modules and their self-referential compatibility test. Preserve the canonical provider-runtime loader and contract tests; no external published import contract or in-repository caller was found. See ADR 0176 and the progress log.

- **A299 — Migrate Gateway provider domain tests to the canonical namespace (implemented in this candidate):** move tests to `gpu_gateway._provider_runtime` before evaluating whether the five historical aliases have real callers. See ADR 0175 and the progress log.

- **A298 — Keep the repository-map graph snapshot synchronized (implemented in this candidate):** refresh stale module/edge counts across the reusable core, Gateway, Modal adapter/runtime, and Sites Worker, then assert the documented counts match the existing static graph builders in CI. Move the Modal graph builder to shared architecture support so its cycle guard and snapshot use one parser. See ADR 0174 and the progress log.

- **A297 — Share the durable owner-training cleanup projection (implemented in this candidate):** status and list independently mapped `dispatch_claimed_at` and `cleanup_confirmed_at` into public cleanup states. Centralize that timestamp projection while keeping provider-reported cleanup separate. See ADR 0173 and the progress log.

- **A296 — Share persisted owner-training result decoding (implemented in this candidate):** status and list separately parsed `provider_result_json` and decided whether it represented a confirmed terminal result. Put bounded decoding, terminal-state checks, and cleanup alias normalization behind one Worker owner while preserving each caller's D1 timestamp check. Add shared-decoder behavior and architecture tests. See ADR 0172 and the progress log.

- **A295 — Prevent owner-training cleanup field drift (implemented in this candidate):** after A294 established `cleanup_state` as the canonical field, enforce that the old `cleanup` name appears only in the two historical-read normalizers and that new Modal/D1 writes use the generated field. Explicitly exempt the distinct Modal resource `cleanup()` API. See ADR 0171 and the progress log.

- **A294 — Normalize owner-training cleanup state at the cross-runtime boundary (implemented in this candidate):** Modal emitted `cleanup`, while Worker and public state used `cleanup_state`; D1 result writes also retained the alias and accepted unbounded values. Emit and persist the generated canonical field, fail closed on unknown/conflicting states, preserve old durable reads, and test shared conformance vectors across Worker and Modal. See ADR 0170 and the progress log.

- **A293 — Keep architecture decision references resolvable (implemented in this candidate):** numbered ADR files establish a durable record identity, but references in the backlog, map, and progress ledger were not checked. Enforce unique numbered filenames, matching decision headings (including the observed historical heading form), and resolution of every ADR reference in architecture documentation. See ADR 0169 and the progress log.

- **A292 — Keep GitHub Actions token permissions synchronized with the workflow inventory (implemented in this candidate):** GitHub workflow and job permission maps are the source of token authority, but the configuration inventory only described them in prose and the contract checked names/credential references. Record every explicit workflow/job permission mapping and compare the table to parsed YAML, failing on undocumented changes or new unsupported scopes. See ADR 0168 and the progress log.

- **A291 — Guard documented Sites setting readers against the executable ownership map (implemented in this candidate):** require every setting row to cite all direct static or computed environment readers while allowing additional readiness/composition modules. See ADR 0167 and the progress log.

- **A290 — Guard CI environment inventory against workflow drift (implemented in this candidate):** compare workflow/job/step/service `env` names, built-in token references, and explicit container `-e` values to the CI configuration table. See ADR 0166 and the progress log.

- **A289 — Align GitHub App setting documentation with domain owners (implemented in this candidate):** distinguish App JWT, user OAuth, and token-vault validation owners from the `github_app_connection.js` readiness composition boundary. See the progress log.

- **A288 — Complete source-level deployment-resource and CI configuration inventory (implemented in this candidate):** record CI-only variable/token scopes beside the Sites and Modal source inventory, distinguish local fixtures from hosted configuration, and keep live account-state verification explicitly separate. See ADR 0165 and the progress log.

- **A287 — Keep the Sites settings inventory synchronized with its executable owner map (implemented in this candidate):** make the Worker architecture check compare the operator-facing settings table with all statically owned settings and the bounded dynamic account-evidence keys. See ADR 0164 and the progress log.

- **A286 — Include the Modal provider-runtime graph in the architecture snapshot (implemented in this candidate):** record the existing guarded adapter/runtime module and import-edge count beside core, Gateway, and Worker, with a reproducible command and clear static-graph limits. See ADR 0163 and the progress log.

- **A285 — Complete shared artifact-parameter validation in the Hub store (implemented in this candidate):** route artifact publication's repository allowlist and artifact reads' immutable four-field checks through the validator established at A284; preserve path-safety, run binding, privacy, checksum, and error contracts. See ADR 0162 and the progress log.

- **A284 — Give immutable Hugging Face artifact parameters one runtime validator (implemented in this candidate):** centralize the exact four-field shape and repository/revision/path/SHA lexical checks used by adapter plan validation and the ZeroGPU backend, while preserving each boundary's allowlist and artifact lifecycle rules. See ADR 0161 and the progress log.

- **A283 — Give Kaggle quota JSON parsing a provider-contract owner (implemented in this candidate):** move pure CLI quota-shape parsing out of the execution backend so both job admission and Gateway's free-quota inventory use one named parser without importing execution machinery. Preserve fail-closed parsing and existing tests. See ADR 0160 and the progress log.

- **A282 — Refresh the measured module inventory (implemented in this candidate):** replace stale November file-size snapshots with measured PR #82 A281 values, re-run the core/Gateway/Worker graph checks, and record their code head and reproduction commands. Treat size as investigation evidence, not a split mandate. See ADR 0159 and the progress log.

- **A281 — Guard Gateway test-module CI ownership (implemented in this candidate):** make the test-module structure contract require every Gateway test module to be selected by a CI job or covered by a reasoned environment exemption, and reject stale exemptions or workflow paths to missing modules. See ADR 0158 and the progress log.

- **A280 — Run remaining offline Gateway contracts in CI (implemented in this candidate):** after A279, compare all Gateway test modules against workflow selections and add the locally verified offline modules to the Gateway API contract job. Keep Docker, PostgreSQL-only, and provider-credential integration cases in their owning environments. See ADR 0157 and the progress log.

- **A279 — Give Gateway backup contracts explicit test owners and CI coverage (implemented in this candidate):** isolate pure artifact archive validation tests, add backup generation tests to the Gateway contract job, and add the existing PostgreSQL artifact/backup-integrity test to the PostgreSQL job. Preserve test bodies and run the full relevant contracts in CI. See ADR 0156 and the progress log.

- **A278 — Separate RunPod architecture guards from general provider contracts (implemented in this candidate):** split the mixed architecture test module by owner, preserving all 17 test names and bodies while making the 13 RunPod guards independently runnable. See ADR 0155 and the progress log.

- **A277 — Refresh measured architecture graph after ownership batches (completed in this candidate):** the repository map still reported A268 counts after later RunPod contract-owner changes. Recompute the Python core, Gateway, and Sites Worker module/edge counts and record acyclicity and Worker reachability against one exact source head. See the progress log.

- **A276 — Give RunPod GPU-count validation one owner (implemented in this candidate):** REST v1 Pod normalization and the REST v2 GPU catalog client independently enforced the same bool-excluding positive-integer rule. Route both through `runpod_contracts.require_positive_gpu_count`, preserve each boundary's error message, and guard the ownership contract. See ADR 0154 and the progress log.

- **A275 — Give RunPod cloud choices one owner (implemented in this candidate):** REST v1/v2, catalog selection, and catalog-pricing evidence separately listed `SECURE` and `COMMUNITY`. Use `runpod_contracts.require_runpod_cloud` everywhere while retaining caller error wording and separate secure-volume/datacenter policies. See ADR 0153 and the progress log.

- **A274 — Give RunPod disk-size validation one owner (implemented in this candidate):** REST v1, REST v2, and the common lifecycle adapter repeated the bool-excluding positive-integer check for `disk_gb`. Route them through `runpod_contracts.require_positive_disk_gb`, retaining each boundary's existing error type and message. See ADR 0152 and the progress log.

- **A273 — Give RunPod catalog memory validation one owner (implemented in this candidate):** the catalog selector and both catalog-pricing evidence schemas duplicated bool-excluding integer and minimum checks for the same GPU memory field. Route them through `runpod_catalog_offer.require_memory_gb` while preserving per-boundary minima and error messages. Keep availability and datacenter checks separate. See ADR 0151 and the progress log.

- **A272 — Give account-wide RunPod inventory TTL one owner (implemented in this candidate):** occupancy and reconciliation inventory evidence duplicated the bool-excluding 1–60 second rule and 60-second maximum-age check. Centralize that inventory-only policy while preserving each public error message; keep pricing evidence's separate 300-second TTL. See ADR 0150 and the progress log.

- **A271 — Give result-policy positive-integer checks one owner (implemented in this candidate):** YAML parsing and `ResultPolicy.validate_shape` repeated the same bool-excluding positive-integer rule and error contract. Make `_positive_int` authoritative for both and guard against inline copies. Keep cross-field consistency checks with `ResultPolicy`. See ADR 0149 and the progress log.

- **A270 — Give bounded result-payload validation one owner (implemented in this candidate):** `ResultManifest` and `ProviderResultCapture` separately enforced the same log limits, artifact count, item contract, unique names, and total collected size. Move that cohesive policy into `results.py`, retain context-specific error wording and the capture parser's early raw-array bound, then guard both consumers and the single owner. See ADR 0148 and the progress log.

- **A269 — Give core provider-job terminal states one owner (implemented in this candidate):** `lifecycle.py`, provider result finalization, and result-manifest validation each maintained the same terminal `JobState` membership. Keep the immutable private set beside the `JobState` lifecycle contract, expose one predicate to downstream contracts, and guard ownership in provider architecture tests. Gateway run states remain a separate domain. See ADR 0147 and the progress log.

- **A268 — Give Gateway terminal run states one owner (implemented in this candidate):** the four terminal statuses were independently listed in service/API, worker/recovery, migration, artifact, delegation, lease, Store, and backup logic. Centralize runtime membership in `run_state.py`, derive backup SQL from it, and guard the fixed MCP enum and database-role SQL mirror. Keep core provider-job states separate. See ADR 0146 and the progress log.

- **A267 — Give Gateway prepared-run persistence one owner (implemented in this candidate):** generic, candidate-bound GPU, and local-policy prepare paths repeated the owner-scoped idempotency conflict check, control-row lock, unfinished-run limit, and row insertion. Centralize that transaction while keeping provider validation, plan construction, and authorization decisions in their distinct paths. Add an ownership guard and preserve existing lifecycle contracts. See ADR 0145 and the progress log.

- **A266 — Give Gateway readiness and capability projection one owner (implemented in this candidate):** `experiment_api.py` combined ChatGPT-facing tool contracts and response orchestration with a large read-only workload/provider readiness projection. Move the cohesive projection into `experiment_capabilities.py` with a typed result, while keeping tool schemas, authorization, dispatch, and public response envelope in the API module. Preserve all response behavior and guard the boundary. See ADR 0144 and the progress log.

- **A265 — Keep canonical experiment listing off the legacy list read path (implemented in this candidate):** the paginated, filtered `experiment_list` query called `ExperimentService.list()` only to retrieve the worker heartbeat, forcing a second read and revalidation of up to 50 unrelated run rows. Read the heartbeat with the owner-scoped page query and preserve the response contract. A runtime contract rejects accidental calls back into the legacy list path. See ADR 0143 and the progress log.

- **A264 — Give Gateway Ed25519 private-key parsing one owner (implemented in this candidate):** configuration and worker observation signing repeated private PEM parsing and Ed25519 type checks. Share the parser across both configuration signers and provider-evidence signing, preserve every caller's error type and message, and guard the single production parser owner in Gateway CI. See ADR 0142 and the progress log.

- **A263 — Give Gateway trusted Ed25519 key-ring parsing one owner (implemented in this candidate):** four `Settings` properties repeated the same bounded JSON object, PEM byte/size, and Ed25519 type validation. Move that shared mechanism to `trusted_ed25519_keyring.py`, preserve each trust domain's key-ID grammar and exact errors, add boundary tests and an AST owner guard, and include the contract in Gateway CI. Keep signing-key parsing and signature-verification boundaries separate. See ADR 0141 and the progress log.

- **A262 — Give workload contracts and registry loading one owner (implemented in this candidate):** move the immutable `Workload` schema, `WorkloadRegistrySource`, environment resolution, and loader out of deployment `Settings` parsing into `workload_registry.py`. Migrate all runtime/test imports, remove the former config exports, update environment ownership evidence, and guard both definition and import ownership. Preserve parsing precedence, default demo registry, validation, and error behavior. See ADR 0140 and the progress log.

- **A261 — Remove the old Store table-name exports (implemented in this candidate):** alias its internal imports from `run_schema.py` privately, after migrating all callers to the schema owner. Guard against reintroducing public `store.runs`, `store.control`, or `store.metadata` names. This completes A260 without adding a compatibility facade. See ADR 0139 and the progress log.

- **A260 — Give Gateway run/control tables one schema owner (implemented in this candidate):** move SQLAlchemy `runs` and `control` table declarations plus their metadata from `Store` into `run_schema.py`. Migrate runtime and test imports, remove the former Store-owned definitions, preserve migration history and `Store.initialize()` behavior, and add an AST guard that rejects duplicate table declarations. See ADR 0138 and the progress log.

- **A259 — Keep RunPod lease finalization behind its coordinator (implemented in this candidate):** route both confirmed-provider-cleanup finalization and proven-pre-submission-abort finalization through `RunPodAccountLeaseCoordinator`; keep transactional writes in `ProviderAccountLeaseStore`, and keep worker/recovery code from reconstructing provider lease identity arguments. Add a source ownership guard and preserve existing atomic state transitions. See ADR 0137 and the progress log.

- **A258 — Give Gateway provider-account lease persistence one owner (implemented in this candidate):** move RunPod lease identity validation, reservation, challenge binding, run-bound transitions, recovery reads, and atomic cleanup/pre-submission finalization out of the general `Store` into `ProviderAccountLeaseStore`. Keep the shared transaction, row locks, run table, and finished-slot callback; migrate all callers and tests, then remove the old methods. Keep generic SQL/JSON-null expression handling shared across worker recovery and lease persistence. Preserve A252's removal of lease-only release. See ADR 0136 and the progress log.

- **A257 — Give signed authorization text one lexical owner (implemented in this candidate):** share the existing control-character, outer-whitespace, and 256-character rules between paid and credit envelope verification; retain domain-specific error types and messages. Add boundary vectors and run the guard in Gateway CI. See ADR 0135 and the progress log.

- **A256 — Give authorization ID and issuer syntax one owner (implemented in this candidate):** centralize the established ID and issuer grammars; migrate RunPod lease persistence/coordinator, paid authorization storage, paid/credit envelope verification, and trusted-key configuration without changing accepted values. Keep fixed boundary vectors and a CI ownership guard. See ADR 0134 and the progress log.

- **A255 — Give paid-authorization persistence one owner (implemented in this candidate):** move the exact-approval envelope persistence and integrity reads out of the general `Store` into `PaidAuthorizationStore`; keep its transaction factory and run-row lock; inject that narrow port into the verifier coordinator; remove the old Store methods after migrating every caller. Preserve database roles, approval/expiry checks, canonical bytes, and external behavior. See ADR 0133 and the progress log.

- **A254 — Follow the provider challenge canonical-JSON owner in the root guard (completed in this candidate):** A253's remote CI exposed a stale architecture test that required challenge canonicalization to remain in `Store`. Update that guard to inspect `provider_account_challenge.py` as the owner and keep Store checks scoped to paid authorization. See the progress log.

- **A253 — Give provider account challenge validation one owner (completed in this candidate):** move bounded canonicalization, secret-like key rejection, and challenge hashing out of `Store`; migrate its persistence callers and tests; retain exact normalized bytes, size/depth limits, and fail-closed behavior. Add a source ownership guard and ADR 0132. See the progress log.

- **A252 — Remove the unused lease-only RunPod release path (completed in this candidate):** production cleanup uses atomic run finalization, while `release_provider_account_lease` had no production caller and could release the account hold independently. Remove that parallel internal API and test reusability only through the integrated cleanup transaction. See ADR 0131 and the progress log.

- **A251 — Give provider observations a dedicated Gateway repository (completed in this candidate):** move signed observation persistence, monotonic updates, digest/index integrity checks, and verified reads out of the general `Store`; migrate all runtime and test callers; preserve the shared SQLite/PostgreSQL transaction and exact-plan lock. Add an ownership guard and ADR 0130. See the progress log.

- **A250 — Refresh the architecture map from current graph measurements (completed in this candidate):** the map's static graph counts still described A236 despite source-level module and dependency changes. Recomputed core, Gateway, and Worker graphs at A249; recorded the exact source SHA, module/edge counts, cycle checks, and Worker reachability. Removed stale count claims for ownership-test contracts. See the progress log.

- **A249 — Give Gateway owner IDs one digest owner (completed in this candidate):** OIDC authentication and issuer migration repeated the persisted SHA-256 derivation from issuer and subject. They now call one helper while retaining the exact issuer bytes at authentication and migration's existing trailing-slash normalization and validation. Fixed identity evidence and an architecture contract protect compatibility. See ADR 0129 and the progress log.

- **A248 — Give Gateway list cursors the core JSON encoder (completed in this candidate):** `_cursor_encode` repeated canonical sorted-key JSON before Base64 URL-safe encoding. It now delegates only serialization to the core encoder; owner binding, fields, and cursor decoding stay local. A fixed cursor vector and ownership guard preserve compatibility. See ADR 0128 and the progress log.

- **A247 — Give Modal billing evidence the core digest owner (completed in this candidate):** the read-only billing observer independently encoded its normalized result and hashed it. It now uses the core canonical digest while preserving billing bounds, normalization, informational-only semantics, and fingerprint output. A literal digest vector and Gateway ownership contract protect the result. See ADR 0127 and the progress log.

- **A246 — Give RunPod evidence fingerprints the core digest owner (completed in this candidate):** account occupancy, Pod inventory, current pricing, and catalog pricing each repeated sorted compact JSON and UTF-8 SHA-256 encoding. They now use `gpu_control.canonical_json.sha256_digest`; provider-specific normalization, ordering, fields, and evidence prefixes remain local. Literal digest vectors and an architecture ownership test protect the contract. See ADR 0126 and the progress log.

- **A245 — Give provider challenge fingerprints the core JSON encoder (completed in this candidate):** `Store._canonical_provider_challenge` independently serialized untrusted provider challenge data before JSON normalization and integrity hashing. It now uses the core encoder while retaining the 16 KiB bound, secret-key scan, depth guard, normalized stored shape, and byte-level SHA-256. A fixed digest vector and Store AST contract protect compatibility and ownership. See ADR 0125 and the progress log.

- **A244 — Give paid-authorization persistence one canonical JSON encoder (completed in this candidate):** Store independently serialized the signed authorization envelope when persisting and reloading its integrity checksum. Both paths now use the core JSON encoder already used by the signature codec, while the Store retains its persistence-specific 16 KiB check, error behavior, raw-byte SHA-256, and constant-time read comparison. A fixed checksum vector and AST contract protect byte compatibility and ownership. See ADR 0124 and the progress log.

- **A243 — Give dynamic OAuth client IDs the shared digest owner (completed in this candidate):** `LocalOAuth.register_client` independently serialized its validated public-client metadata as canonical JSON and truncated a SHA-256 digest to form the stable client ID. It now uses the shared core digest, with a literal regression vector preserving the existing ID. OAuth validation, client identity inputs, and persistence remain unchanged. See ADR 0123 and the progress log.

- **A242 — Give Gateway admission and selection digests one owner (completed in this candidate):** local CPU admission and exact GPU candidate revalidation independently generated SHA-256 digests from sorted compact JSON. Both now use `gpu_control.canonical_json.sha256_digest`, which already owns this byte contract for plan fingerprints and service digests. The local parameter JSON serialization remains as a validation step, not a second digest implementation. An AST contract guards each digest-producing function. See ADR 0122 and the progress log.

- **A241 — Give Gateway signed evidence one canonical JSON encoder (completed in this candidate):** `candidate_receipts.py` and `provider_evidence.py` duplicated the same canonical JSON serialization already owned by `gpu_control.canonical_json` and used by signed authorization. Both domain modules now delegate serialization while retaining their byte-size limits and error types; an architecture contract guards the owner. The 91-test canonicalization and signed-evidence suite passes locally. See ADR 0121 and the progress log.

- **A240 — Give Gateway artifact test fixtures one owner and run their contracts in CI (completed in this candidate):** artifact storage and API tests had duplicate dedicated-filesystem fixtures, while `test_artifact_storage.py` was absent from the Gateway CI contract job. Moved probe-directory creation and filesystem-device simulation into the focused `artifact_test_support.py`, migrated the in-process API suites, and added the artifact storage contract suite to CI. Production code and fixture-specific integration environments are unchanged. See the progress log.

- **A239 — Make parallel work ownership explicit (completed in this candidate):**
  many parallel worktrees and stacked PRs make overlapping edits and stale-base
  validation easy to miss. `CONTRIBUTING.md` now requires each slice to name
  its exact base, owner, scope, dependencies, and acceptance checks; it
  serializes edits to shared contracts and generated/policy surfaces, protects
  existing worktrees, and requires validation after integration. See the
  progress log. This process rule does not replace GitHub's PR/check state.

- **A238 — Restore a compact, current release snapshot (completed):** `docs/STATUS.md`
  still contains a long historical log and topology from before PR #84. Refresh
  the current GitHub candidate stack and the live GitHub App readiness, archive
  the existing file without editing its contents, and keep batch evidence in
  the progress ledger. Follow ADR 0034 and 0116.

- **A237 — Reconcile the architecture map with the selected provider scope (completed):**
  the map's product-flow diagram still presented Colab as an active route and
  its graph measurements stopped at A225. Update it to the selected four
  services and the measured A236 source, while explicitly labeling Colab code
  as legacy source retained until PR #81 is integrated. Record that PR #84's
  All repositories installation support is a separate candidate, not part of
  the measured PR #82 source. See ADR 0120 and the progress ledger.

- **A236 — Give RunPod relay endpoint identity one authority (completed):** the Sites plan
  and Modal relay could target different RunPod endpoints because the adapter
  held a hardcoded ID. `workloads/registry.json` now owns the canary endpoint;
  generated registries feed both runtimes, relay-mode mismatch fails closed,
  and governance copies are tested against the owner. Source validation and
  all nine exact-head checks pass at `c49882a4`. See ADR 0119 and progress.

- **A235 — Align project status with A234 (completed):** PR #82's current status row still
  stopped at A232 and therefore omitted the product-scope correction. Refresh
  `docs/STATUS.md` to the A234 source head and record its exact-head checks.
  See ADR 0118 and the progress ledger.

- **A234 — Reconcile the product backlog with Colab retirement:** the backlog
  still called Colab integration future work and described its route as part
  of the agent-first invariant. Record the selected four-provider scope,
  supersede that old decision, and preserve the retired route's historical
  rationale and run records. PR #81 is still a source candidate, not a release.
  See ADR 0117 and the progress ledger.

- **A233 — Keep the project status checkpoint current:** the source-level
  stack table lagged PR #82 by four architecture batches and an obsolete head
  SHA. Refresh the authoritative topology and exact-head validation snapshot
  from GitHub, while preserving the fact that PR #81 and PR #82 are parallel
  and neither is deployed. See ADR 0116 and the progress ledger.

- **A232 — Give MAP storage resource names one configuration owner:** the MAP
  corpus Volume name was still literal in `map_training_app.py`, while the
  checkpoint Volume name already belonged to `map_training_configuration.py`.
  Both names now come from that profile owner, and the deployment test ties
  the exact Volume set, `create_if_missing=False`, and inventory documentation
  to the source. This covers source declarations only, not hosted resource
  existence or contents. See ADR 0115 and the progress ledger.

- **A231 — Guard Modal deployment resource declarations:** `provider_adapter.py`
  Secret/Volume/Dict identities, `create_if_missing` policy, and function
  attachments now have an exact packaging contract tied to the source-level
  inventory. This detects accidental new resources, changed provisioning
  semantics, misattached credentials/storage, and undocumented names. Hosted
  resource existence and retention remain externally unverifiable here. See
  ADR 0114 and the progress ledger.

- **A230 — Guard computed Modal environment reads:** a narrow AST check now
  confines nonliteral reads through an `environ` parameter to the MAP and
  owner-selected profile owners. Profile projection outputs remain checked
  against the static owner registry. Modal configuration contracts and all
  exact-head checks pass (`ff86d246`; CI `46540995819`, Gateway `46540996036`,
  Project bridge `46540996097`). This closes the dynamic-read gap for these
  sources; deployment resource declarations remain open. See ADR 0113 and the
  progress ledger.

- **A229 — Record the live review-stack topology:** `docs/STATUS.md` now
  distinguishes the sequential PR #74–#80 stack from parallel PR #72/#81 and
  PR #82, and states which candidates do not include one another. GitHub state
  was refreshed directly; no source, merge, deployment, or provider setting
  changed. See ADR 0112 and the progress ledger.

- **A226 — Split Python architecture guards by bounded context:** the former
  835-line `tests/test_package_boundaries.py` mixed import-graph, Gateway
  lifecycle, provider-boundary, and core contract-ownership rules. Moved its
  29 tests unchanged into four contract-focused modules and put shared AST
  scanners in `tests/_architecture_support.py`. On Draft PR #82; source
  commit `885544a3` passed exact-head CI `46537064217` and Project bridge
  `46537064212`. Not merged or deployed. See ADR 0109 and the progress ledger.
  Production behavior is unchanged.

- **A227 — Separate Gateway service and settings tests:** move the seven
  `Settings` behavior tests from `gateway/tests/test_service.py` into
  `gateway/tests/test_settings.py` so runtime lifecycle and configuration
  ownership have distinct test modules. Function bodies and names remain
  unchanged. Focused suite (26 tests), full Gateway suite, and exact AST
  comparison pass. Changes are on Draft PR #82 and are not merged/deployed.
  See ADR 0110 and the progress ledger.

- **A228 — Split candidate-selection policy tests:** divide compatibility and
  approved-plan revalidation from cost, credit, quota, and free-first routing
  cases. Shared requirement/evidence builders have one test-support owner. All
  23 test ASTs and both builder ASTs match the originals; focused suite passes
  (54 cases), and the full Python suite passes. Exact-head CI
  `46539054841`, Gateway `46539054775`, and Project bridge `46539054737` pass
  on Draft PR #82 at `4efd81dc`. See ADR 0111 and the progress ledger.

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
  open.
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
  internal modules now import `gpu_gateway._provider_runtime` directly. The
  five historical module paths remain identity-preserving compatibility shims;
  tests enforce both shim identity and the absence of production imports through
  those paths.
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
- **A141 — Derive the owner-training adapter App from its resource ID:**
  implemented. `custom_training_plan.py` owns the fixed provider resource ID;
  `provider_adapter.py` derives its Modal App name from that ID, aligning plan
  validation, app registration, and Sandbox lookup.
- **A140 — Derive the Modal canary route from workload registration:**
  implemented. The adapter backend now derives its App and function lookup from
  the registry's `provider_resource_id`. A regression contract verifies that
  this route still matches the function declaration in the isolated Modal
  deployment source.
- **A139 — Give MAP Modal provider identity one source:** implemented.
  `map_training_configuration.py` owns the app name, training and checkpoint
  reader function names, and the derived training provider resource ID. The
  Modal backend and fixed training validator consume those identifiers; a
  source contract ties them to the public function definitions.
- **A138 — Give the MAP checkpoint Volume identity one source:** implemented.
  `map_training_configuration.py` now owns the Volume name used by both the
  Modal app attachment and checkpoint-download backend. A focused source
  contract prevents either consumer from reintroducing the literal. Other
  Modal named resources and hosted resource state remain separate inventory.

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

- **Evidence:** owner-selected Modal source and the prior Colab route are
  present in the current stack base; PR #81 proposes retiring Colab and
  preserving historical reads. Source, merge, review, CI, migration, deployment,
  configuration and end-to-end acceptance are separate facts. Their changing
  current values belong only in [Project status](../STATUS.md); the activation
  gate belongs to `policies/repository-state.yaml`.
- **Work:** keep one compact release record in Project status and refresh its
  external facts from GitHub, Sites and provider accounts before release
  decisions. Do not copy transient PR heads, check results or live settings
  into architecture task descriptions.
- **Current agent-first invariant:** a user describes the experiment in a
  compatible MCP client; the agent resolves authorized source and compatible
  external compute, carries IDs/provider details internally, and returns
  verified result and cleanup. ChatGPT chat/Work is an important client, not a
  product boundary. The selected services are Modal, Kaggle, Hugging Face
  Hub/ZeroGPU, and RunPod. Modal owns the user-selected repository execution
  lane; Kaggle is free-quota fixed-workload only; Hugging Face Hub stores
  artifacts and ZeroGPU performs short fixed evaluations; RunPod is limited to
  explicitly approved paid fixed workloads. The PR #81 candidate removes
  Colab from selection and execution while preserving owner-scoped historical
  reads. Neither source status nor local tests prove deployed readiness or a
  live run.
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
- **Work:** from a request such as “try training this repository,” discover
  repositories selected in the owner's GitHub App, pin the current default
  commit, inspect the contract, and select only a currently compatible and
  admitted external GPU route. The agent generates and carries internal
  registration/run IDs; it never asks the user to find or provide them. It
  previews bounded defaults, presents the exact destructive MCP confirmation
  once, submits idempotently, polls the same run, retrieves bounded
  metrics/artifacts, and verifies cleanup. Ask only for a missing product
  choice such as repository when the request is ambiguous. Keep missing
  capability explicit; never silently fall back to a different or paid
  provider.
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
- **Historical provider sequence (superseded 2026-12-01):** earlier planning
  treated hosted Colab as the next owner-selected route after Modal. The
  selected product scope is now Modal, Kaggle, Hugging Face Hub/ZeroGPU, and
  RunPod. Modal owns owner-selected repository execution. Kaggle remains a
  free-quota fixed-workload route; Hugging Face Hub stores private artifacts
  and ZeroGPU performs short fixed evaluations; RunPod remains explicit paid
  fixed-workload only. The official `google-colab-cli` and prior Sites Colab
  integration are not GPU Control providers. PR #81 is the unmerged candidate
  retiring the Sites route; current hosted readiness remains in
  [Project status](../STATUS.md).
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
  provider inspection as execution evidence. RunPod, Colab and Modal use
  different recovery identities and transitions. Missing or conflicting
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
- **Current source inventory (2026-11-28):** `provider_account_leases` and its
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
  integration, deployment, local-provider, or packaging modules. At this
  snapshot 57 of 82 `test_*.py` modules are explicitly selected by that
  workflow; selection is intentional and should be reviewed by contract.
  `.github/workflows/project-checks-ci.yml` uses only `project_control/`.
  The retired comment-to-Gateway bridge had no active workflow and its disabled
  CLI, FastAPI routes, policy and tests have now been removed. These source
  facts do not prove that nobody outside this repository uses the legacy
  package or deployment files.
- **Decision:** do not treat Gateway as a production deployment. Keep its two
  remaining concerns separate: shared provider-runtime packaging and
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
- **Superseded decision:** GPU Control's owner-bound API/MCP is the one product control
  plane; ChatGPT chat/Work is the primary client, not the only client. ChatGPT,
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
- **Remaining:** independent security review, production configuration and
  migrations `0034`–`0039`, and one
  owner-authorized bounded GPU run that independently verifies GPU, output
  digests, terminal state, and cleanup.
  No live provider runtime was used by this local validation. The plan
  discloses `network_egress: unrestricted`, unknown account CU/USD cost, no
  automatic top-up or paid fallback, and deletion of only the run-owned
  runtime after artifact collection. No live provider runtime was used in
  source validation. Keep live admission closed until release gates pass.
- **CLI boundary:** `google-colab-cli` can be used directly by an authenticated
  local/CI agent, and its documented `colab run` command is designed for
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
  Gateway service and settings tests were separated at A227; candidate
  compatibility and cost/quota selection tests were separated at A228. Further
  Gateway store/worker test decomposition remains open; preserve runtime
  contracts and split only along a useful test owner. A240 gave repeated
  artifact-filesystem fixtures one narrow owner and added the artifact storage
  contracts to Gateway CI.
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

- **Evidence:** Kaggle and Hugging Face provider implementation has one
  canonical owner under `sites/gpu-control-sites/modal/provider_runtime/`.
  Five Gateway import paths (`kaggle_backend`, `huggingface_space_backend`,
  `huggingface_artifacts`, `kaggle_bridge`, and `orbitune_workload`) alias those
  exact module objects through `_sites_provider_runtime.py`. The Gateway
  registry, worker, free-provider inventory, and domain tests import the
  canonical namespace. A299 migrated domain tests; A300 removed the five
  top-level aliases after the complete repository search found no remaining
  callers or published import contract. Docker images
  package the shared runtime. Root `src/gpu_control` remains a
  separate reusable control library rather than a second implementation of
  these provider adapters. It has no reverse imports from Gateway or the Sites
  provider runtime; Gateway consumes its capability, selection, pricing, and
  execution contracts.
- **A299:** migrated all in-repository domain test imports to the canonical
  provider-runtime namespace, making the remaining aliases independently
  auditable before removal.
- **A300:** deleted the uncalled aliases and their self-referential identity
  test. `test_provider_runtime_namespace` prevents the aliases or imports
  through them from returning without an explicit contract.
- **Work:** build an import/call graph. Keep one provider implementation for
  Kaggle/HF semantics; retain only compatibility facades with real callers.
  Retire a facade only alongside its Gateway caller or after those callers use
  the canonical namespace and packaging still excludes unrelated Gateway
  services.
- **Done when:** one implementation owns each provider protocol, with
  intentional compatibility facades only where a real external caller needs
  them. The service-level Gateway retirement decision remains open under A4.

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
  observation validation to the generated state authority. A241 makes the core
  canonical JSON encoder authoritative for Gateway signed evidence while
  preserving domain-specific limits and errors. A294 aligns the separate
  owner-training cleanup-status spelling and validation across Modal, Worker,
  and D1 while retaining read-only support for historical rows; A295 makes
  that legacy-read-only boundary an executable architecture rule. Full
  observation schemas, cross-provider cleanup-receipt, and richer capability
  conformance remain open.

### A11. Inventory and normalize configuration

- **Work:** enumerate env vars by owner, secret/config type, provider, stage,
  default, validation, and current consumers. Centralize parse/validation by
  domain; reject contradictory or orphaned settings. Never print secret values.
- **Done when:** every runtime setting has one owner and test; no undocumented
  magic fallback or stale configuration can advertise an unavailable route;
  architecture checks reject raw callback-setting reads in route modules.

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

**Resolved:** Modal CPU, fixed GPU, and training reservations share the Sites
compute budget in ADR 0005; the implementation merged via PR #70. Colab's
product status is resolved as retired; PR #81 is the source candidate and
external Google runtime/session state remains unknown. Deployment availability
is recorded in [Project status](../STATUS.md). While the remaining decisions
are open, continue documentation truth repair, module inventory, source-only
tests and non-production refactoring. Do not enable provider admission or
remove unrelated potentially live contracts; Colab retirement remains scoped
to the behavior and compatibility surface described in A6.

## Batch record template

For each implementation round record: goal and observed baseline; files and
public contracts touched; old callers migrated; deleted/retained compatibility
and why; local validation and exact-head CI; review result; source SHA; merge,
deployment and live acceptance as separate fields; remaining backlog IDs.

Detailed completed-batch evidence belongs in
[`refactoring-progress.md`](refactoring-progress.md), not in this task pool.
