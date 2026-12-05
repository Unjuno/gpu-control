import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { assertWorkerRuntimeReachable, discoverWorkerModules } from "./worker-module-graph.mjs";
import { hasDuplicateProviderTerminalStateSet, hasDuplicatePublicTerminalStateSet }
  from "./lifecycle-terminal-literal-guard.mjs";
import { MODAL_ACCOUNT_EVIDENCE_KEYS } from "../worker/modal_account_evidence.js";
import { parseJsonText } from "../worker/json_codec.js";

const projectRoot = fileURLToPath(new URL("../", import.meta.url));
const workerRoot = join(projectRoot, "worker");
const { graph, runtimeFiles: workerFiles, reachableFiles, entrypoint } = discoverWorkerModules(workerRoot);
assertWorkerRuntimeReachable({ entrypoint, runtimeFiles: workerFiles, reachableFiles });
const integrationTests = readdirSync(workerRoot).filter((name) => name.endsWith(".integration.test.js"));
const inlineProviderAdapterSettings = integrationTests.filter((name) =>
  /PROVIDER_ADAPTER_(?:URL|KEY_ID|HMAC_KEY_B64|PROXY_TOKEN_ID|PROXY_TOKEN_SECRET)\b/.test(
    readFileSync(join(workerRoot, name), "utf8")));
assert.deepEqual(inlineProviderAdapterSettings, [],
  "Sites integration tests must select a named adapter fixture profile instead of declaring settings inline");
const workerGraphEdges = [...graph.values()].reduce((total, dependencies) => total + dependencies.length, 0);
const architectureMap = readFileSync(join(projectRoot, "../../docs/architecture/repository-map.md"), "utf8");
const workerGraphRow = architectureMap.match(/^\| Sites Worker \| (\d+) \| (\d+) \|$/m);
assert.ok(workerGraphRow, "Repository architecture map must record the Sites Worker graph measurement");
assert.deepEqual([Number(workerGraphRow[1]), Number(workerGraphRow[2])],
  [reachableFiles.length, workerGraphEdges],
  "Repository architecture map Sites Worker graph measurement is stale");

const mcpDispatcher = readFileSync(join(workerRoot, "mcp_tool_dispatch.js"), "utf8");
assert.match(mcpDispatcher, /import\s*\{\s*dispatchExperimentTool\s*,\s*isExperimentTool\s*\}\s*from\s*["']\.\/experiment_tool_dispatch\.js["']/,
  "MCP transport dispatcher must delegate experiment tool routing to its feature boundary");
assert.doesNotMatch(mcpDispatcher, /if\s*\(name\s*===\s*["']experiment_/,
  "MCP transport dispatcher must not own individual experiment routing branches");
const experimentDispatcher = readFileSync(join(workerRoot, "experiment_tool_dispatch.js"), "utf8");
const experimentPrepareDispatcher = readFileSync(join(workerRoot, "experiment_prepare_dispatch.js"), "utf8");
assert.match(experimentPrepareDispatcher,
  /import\s*\{\s*prepareDelegatedExperiment\s*\}\s*from\s*["']\.\/delegated_experiment_prepare\.js["']/,
  "delegated plan preparation must be composed from its dedicated owner");
assert.match(experimentDispatcher,
  /import\s*\{\s*submitRunpodExperiment\s*\}\s*from\s*["']\.\/runpod_submission\.js["']/,
  "RunPod submission must be composed from its dedicated submission owner");
assert.match(experimentDispatcher,
  /import\s*\{\s*synchronizeRunpodExperiment\s*\}\s*from\s*["']\.\/runpod_lifecycle\.js["']/,
  "RunPod status, cancellation, and reconciliation must use the lifecycle owner");
const runpodSubmission = readFileSync(join(workerRoot, "runpod_submission.js"), "utf8");
const runpodLifecycle = readFileSync(join(workerRoot, "runpod_lifecycle.js"), "utf8");
const runpodCleanupReceipt = join(workerRoot, "runpod_cleanup_receipt.js");
assert.match(runpodSubmission, /export async function submitRunpodExperiment\(/,
  "RunPod submission owner must expose the submission operation");
assert.doesNotMatch(runpodSubmission, /synchronizeRunpodExperiment/,
  "RunPod submission owner must not absorb lifecycle reconciliation");
assert.match(runpodLifecycle, /export async function synchronizeRunpodExperiment\(/,
  "RunPod lifecycle owner must expose provider synchronization");
assert.doesNotMatch(runpodLifecycle, /submitRunpodExperiment|releaseCancelledRunpodReservation/,
  "RunPod lifecycle owner must not perform submission or budget admission");
const runpodCleanupReceiptConsumers = [...graph.entries()]
  .filter(([, dependencies]) => dependencies.includes(runpodCleanupReceipt))
  .map(([file]) => file).sort();
assert.deepEqual(runpodCleanupReceiptConsumers, [
  join(workerRoot, "local_run_cancellation.js"),
  join(workerRoot, "runpod_lifecycle.js"),
  join(workerRoot, "runpod_submission.js"),
  join(workerRoot, "runpod_terminal_lease.js"),
].sort(),
"RunPod cleanup receipts must stay inside RunPod operation owners and pre-submit cancellation");
assert.match(experimentDispatcher,
  /import\s*\{\s*submitDelegatedExperiment\s*\}\s*from\s*["']\.\/delegated_experiment_submission\.js["']/,
  "delegated provider submission must be composed from its dedicated owner");
const delegatedPrepare = readFileSync(join(workerRoot, "delegated_experiment_prepare.js"), "utf8");
const delegatedSubmission = readFileSync(join(workerRoot, "delegated_experiment_submission.js"), "utf8");
assert.match(delegatedPrepare, /export async function prepareDelegatedExperiment\(/,
  "delegated prepare owner must expose the prepare operation");
assert.doesNotMatch(delegatedPrepare, /submitDelegatedExperiment|authorizeFreeProviderPolicy/,
  "delegated prepare owner must not consume submit authorization or provider admission");
assert.match(delegatedSubmission, /export async function submitDelegatedExperiment\(/,
  "delegated submit owner must expose the submit operation");
assert.doesNotMatch(delegatedSubmission, /prepareDelegatedExperiment|providerAdapterConfigured/,
  "delegated submit owner must not prepare a new adapter plan");
assert.doesNotMatch(experimentDispatcher, /export\s*\{[^}]*readModalGpuProviderEvidence/,
  "Experiment dispatch must not re-export provider evidence from its domain owner");
const workerEntrypoint = readFileSync(join(workerRoot, "index.js"), "utf8");
const requestBodyOwner = readFileSync(join(workerRoot, "http_request_body.js"), "utf8");
const mcpOAuthRoutes = readFileSync(join(workerRoot, "mcp_oauth_routes.js"), "utf8");
assert.match(requestBodyOwner, /export function requestHasMediaType\(/,
  "HTTP request boundary must own canonical media-type matching");
for (const [moduleName, source] of [["index.js", workerEntrypoint], ["mcp_oauth_routes.js", mcpOAuthRoutes]]) {
  assert.match(source, /requestHasMediaType\s*\}/,
    `${moduleName} must import canonical media-type matching`);
  assert.doesNotMatch(source, /function\s+hasMediaType\s*\(/,
    `${moduleName} must not reimplement media-type matching`);
}
const htmlResponse = join(workerRoot, "html_response.js");
const htmlResponseConsumers = [...graph.entries()]
  .filter(([, dependencies]) => dependencies.includes(htmlResponse))
  .map(([file]) => file.split("/").at(-1)).sort();
assert.deepEqual(htmlResponseConsumers, [
  "github_oauth_routes.js",
  "index.js",
  "mcp_oauth_routes.js",
  "training_authorization_routes.js",
].sort(), "HTML response policy must have one leaf owner and explicit route consumers");
assert.match(workerEntrypoint, /import\s*\{\s*htmlPage\s*\}\s*from\s*[\"']\.\/html_response\.js[\"']/,
  "Worker composition must use the canonical HTML response renderer");
assert.doesNotMatch(workerEntrypoint, /function\s+(?:escapeHtml|htmlPage)\s*\(/,
  "Worker composition root must not own HTML rendering or escaping");
for (const [moduleName, factoryPattern] of [
  ["mcp_oauth_routes.js", /createMcpOAuthRoutes\s*\(\s*\)/],
  ["github_oauth_routes.js", /createGithubOAuthRoutes\s*\(\s*\{\s*fetchImpl\s*=\s*fetch\s*\}\s*=\s*\{\}\s*\)/],
  ["training_authorization_routes.js", /createTrainingAuthorizationRoutes\s*\(\s*\{\s*sitePublicOrigin\s*,\s*authorizationUrl\s*\}\s*\)/],
]) {
  const source = readFileSync(join(workerRoot, moduleName), "utf8");
  assert.match(source, /import\s*\{\s*escapeHtml\s*,\s*htmlPage\s*\}\s*from\s*[\"']\.\/html_response\.js[\"']/,
    `${moduleName} must depend directly on the canonical HTML response module`);
  assert.match(source, factoryPattern, `${moduleName} must not accept injected HTML helpers`);
}
assert.match(workerEntrypoint,
  /import\s*\{\s*readModalGpuProviderEvidence\s*\}\s*from\s*["']\.\/modal_gpu_policy\.js["']/,
  "Worker composition root must bind Modal GPU evidence directly from its policy owner");
assert.match(workerEntrypoint, /readModalGpuProviderEvidence\s*,\s*randomHex:/,
  "Worker composition root must inject the canonical Modal GPU evidence service");
assert.doesNotMatch(workerEntrypoint, /export\s*\{[^}]*readModalGpuProviderEvidence/,
  "Worker entrypoint must not expose an internal policy helper as a module API");
assert.match(experimentDispatcher, /const EXPERIMENT_TOOLS\s*=\s*new Set\(/,
  "Experiment tool membership must have one feature-level owner");
assert.match(experimentDispatcher, /submitRunpodExperiment[\s\S]*submitDelegatedExperiment[\s\S]*submitModalCpuRun/,
  "Active experiment provider selection must stay inside the experiment feature boundary");
assert.doesNotMatch(experimentDispatcher, /submitGoogleColabExperiment|googleColabRunTool/,
  "Retired Colab must not remain in active experiment provider selection");
const retiredColabSettingReaders = workerFiles.filter((file) =>
  /\bGOOGLE_COLAB_(?:OAUTH_[A-Z0-9_]+|TOKEN_ENCRYPTION_KEY|WORKLOAD_ADMISSION_ENABLED)\b/
    .test(readFileSync(file, "utf8")));
assert.deepEqual(retiredColabSettingReaders, [],
  "Retired Colab deployment settings must not return to active Worker modules");
const retiredProviderPolicy = join(workerRoot, "retired_provider_policy.js");
const retiredProviderLiterals = /["'](?:google_colab|owner-selected-colab-training-v1|colab_connection_(?:start|status|disconnect)|colab_capabilities)["']/;
const duplicateRetiredProviderPolicy = workerFiles.filter((file) => file !== retiredProviderPolicy &&
  retiredProviderLiterals.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateRetiredProviderPolicy, [],
  "Retired Colab provider/workload/tool identifiers must be owned by retired_provider_policy.js");
const runOutputPolicy = join(workerRoot, "run_output_policy.js");
assert.match(readFileSync(join(workerRoot, "experiment_status.js"), "utf8"),
  /runCleanupConfirmedAfterTerminal\(row\)[\s\S]*successfulRunOutputAvailable\(row\)/,
  "Run status must gate saved provider results and successful artifacts on one lifecycle policy");
assert.match(readFileSync(join(workerRoot, "experiment_list.js"), "utf8"), /successfulRunOutputAvailable\(row\)/,
  "Run list result availability must use the run-output policy");
const providerCleanupProjectionConsumers = ["delegated_experiment_operations.js", "experiment_list.js",
  "provider_adapter_run_store.js"].map((name) => join(workerRoot, name));
for (const file of providerCleanupProjectionConsumers) {
  const source = readFileSync(file, "utf8");
  assert.match(source, /providerResponseCleanupState\(/,
    `${file}: provider cleanup envelope projection must use run_output_policy.js`);
  assert.doesNotMatch(source, /machine_state(?:\?\.|\.)(?:cleanup_state|result(?:\?\.|\.)cleanup_state)|\bcleanup_confirmed\s*===\s*true/,
    `${file}: provider cleanup envelope fields must not be parsed outside run_output_policy.js`);
}
assert.match(readFileSync(join(workerRoot, "provider_adapter_run_store.js"), "utf8"),
  /assertProviderResponseCleanupClaims\(normalizedResponse\)/,
  "Provider observations must reject contradictory cleanup claims before persistence");
assert.ok(workerFiles.includes(runOutputPolicy), "Run-output policy must be a reachable Worker runtime module");
const nullableJsonConsumers = ["experiment_list.js", "registered_prepare.js", "runpod_submission.js",
  "provider_adapter_run_store.js", "execution_origin.js", "training_provider_observations.js",
  "modal_account_evidence.js", "retired_colab_artifacts.js", "mcp_oauth.js",
  "github_app_repository_access.js", "training_plan_state.js", "delegated_experiment_operations.js"];
for (const name of nullableJsonConsumers) {
  const source = readFileSync(join(workerRoot, name), "utf8");
  assert.match(source, /parseJsonTextOrNull/,
    `${name}: optional JSON text must use the strict shared codec`);
}
const jsonCodec = join(workerRoot, "json_codec.js");
for (const file of workerFiles.filter((candidate) => candidate !== jsonCodec)) {
  assert.doesNotMatch(readFileSync(file, "utf8"), /\bJSON\.parse\s*\(/,
    `${file}: JSON text decoding must use the strict shared codec`);
}
assert.doesNotMatch(readFileSync(join(workerRoot, "experiment_input_contract.js"), "utf8"),
  /\bsafeJson\b/, "Tool argument validation must not own a generic JSON decoder");
const trainingPlanState = join(workerRoot, "training_plan_state.js");
const trainingProviderObservations = join(workerRoot, "training_provider_observations.js");
const trainingToolReconciliation = join(workerRoot, "training_tool_reconciliation.js");
const trainingPlanStateSource = readFileSync(trainingPlanState, "utf8");
const trainingObservationSource = readFileSync(trainingProviderObservations, "utf8");
const trainingToolSource = readFileSync(join(workerRoot, "training_tools.js"), "utf8");
const trainingReconciliationSource = readFileSync(trainingToolReconciliation, "utf8");
const trainingCleanupState = join(workerRoot, "training_cleanup_state.js");
for (const file of [trainingProviderObservations, trainingToolReconciliation,
  join(workerRoot, "training_run_projection.js")]) {
  const source = readFileSync(file, "utf8");
  assert.ok(graph.get(file).includes(trainingCleanupState),
    `${file}: training cleanup aliases must use the canonical cleanup-state owner`);
  assert.match(source, /trainingCleanupState\(/,
    `${file}: training cleanup fields must be parsed by their canonical owner`);
  assert.doesNotMatch(source, /cleanup_state\s*\|\|\s*[^;\n]*\.cleanup(?!_state)\b/,
    `${file}: training cleanup aliases must not be interpreted with local truthy fallbacks`);
}
assert.doesNotMatch(trainingPlanStateSource, /persistTraining(?:TerminalResult|Observation)/,
  "Training state projection must not own provider observation persistence");
assert.match(trainingObservationSource,
  /export async function persistTrainingTerminalResult[\s\S]*export async function persistTrainingObservation/,
  "Provider observation validation and persistence must have one module owner");
assert.match(trainingReconciliationSource,
  /import\s*\{[^}]*persistTrainingObservation[^}]*persistTrainingTerminalResult[^}]*\}\s*from\s*["']\.\/training_provider_observations\.js["']/,
  "Training status reconciliation must consume the provider observation owner directly");
assert.match(trainingToolSource,
  /import\s*\{\s*handleTrainingReconciliation\s*\}\s*from\s*["']\.\/training_tool_reconciliation\.js["']/,
  "Training tool routing must delegate status and cancellation to their lifecycle owner");
assert.doesNotMatch(trainingToolSource,
  /TRAINING_(?:CLEANUP_ORDER|OBSERVATION_STATES|RECONCILIATION_ORDER)|projectTerminalTrainingObservation|persistTraining(?:TerminalResult|Observation)/,
  "Training tool routing must not contain provider status-reconciliation policy");
assert.ok(!graph.get(trainingToolReconciliation).includes(join(workerRoot, "training_tools.js")),
  "Training status reconciliation must not depend on the tool router");
assert.ok(!graph.get(trainingPlanState).includes(trainingProviderObservations),
  "Training read projection must not depend on the provider observation writer");
assert.ok(!graph.get(trainingProviderObservations).includes(trainingPlanState),
  "Provider observation persistence must not depend on the training read projection");
assert.ok(!graph.get(trainingProviderObservations).includes(join(workerRoot, "training_run_projection.js")),
  "Provider observation persistence must consume generated lifecycle policy, not the read projection");
const lifecycleContract = join(workerRoot, "provider_lifecycle_contract.js");
const duplicatedLifecycleTerminalStates = workerFiles.filter((file) =>
  file !== runOutputPolicy && file !== lifecycleContract &&
  (hasDuplicateProviderTerminalStateSet(readFileSync(file, "utf8")) ||
    hasDuplicatePublicTerminalStateSet(readFileSync(file, "utf8"))));
assert.deepEqual(duplicatedLifecycleTerminalStates, [],
  "Provider and public terminal states must use the generated lifecycle contract through their policy owners");
const oauthTokenProtocol = readFileSync(join(workerRoot, "mcp_oauth.js"), "utf8");
assert.doesNotMatch(oauthTokenProtocol, /(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+mcp_oauth_(?:clients|registration_limits)\b/i,
  "MCP OAuth public client registration persistence must stay in mcp_oauth_client_registry.js");
const userInstallationAccessBoundary = join(workerRoot, "github_user_installation_access.js");
const duplicateUserInstallationListings = workerFiles.filter((file) => file !== userInstallationAccessBoundary &&
  readFileSync(file, "utf8").includes("/user/installations/"));
assert.deepEqual(duplicateUserInstallationListings, [],
  "GitHub user installation repository pagination and validation must stay in github_user_installation_access.js");
const githubConnection = readFileSync(join(workerRoot, "github_app_connection.js"), "utf8");
const githubRepositoryAccess = readFileSync(join(workerRoot, "github_app_repository_access.js"), "utf8");
const githubAppConfiguration = readFileSync(join(workerRoot, "github_app_configuration.js"), "utf8");
const githubInstallationStore = readFileSync(join(workerRoot, "github_app_installation_store.js"), "utf8");
assert.doesNotMatch(githubConnection, /\bexport\s*\{[^}]+\}\s*from\s*["']\.\//,
  "GitHub App connection orchestration must not re-export lower-level GitHub capabilities");
assert.doesNotMatch(githubConnection, /\bexport\s*\{\s*(?:githubAppTokenStorageConfigured|readGithubOAuthIdentity|createGithubAppJwt|createGithubInstallationToken|listGithubInstallationRepositories|verifyGithubInstallation)\s*\}/,
  "GitHub App connection orchestration must not expose lower-level capability aliases");
assert.doesNotMatch(githubConnection,
  /(?:export\s+)?(?:async\s+)?function\s+(?:createOwnedRepositoryReadToken|listOwnedGithubRepositories|listOwnedGithubRepositoryAccess|getVerifiedOwnedGithubUserToken|currentGithubUserToken|readAuthorizedRepositorySnapshot)\b/,
  "GitHub repository authorization and scoped source-token minting must stay in github_app_repository_access.js");
assert.doesNotMatch(githubConnection,
  /(?:export\s+)?function\s+(?:githubAppConfigured|githubAppOAuthConfigured|githubAppOAuthClientSettings|githubAppSlug|githubAppOwnerConnectionConfigured|exchangeGithubOAuthCode|getOwnedGithubInstallations)\b/,
  "GitHub App configuration and installation-record reads must stay in their domain owners");
assert.doesNotMatch(githubConnection, /SELECT\s+COUNT\(\*\)\s+AS\s+count\s+FROM\s+github_app_installations/i,
  "GitHub App installation capacity reads must stay in github_app_installation_store.js");
assert.match(githubRepositoryAccess,
  /export\s+async\s+function\s+createOwnedRepositoryReadToken[\s\S]*?createGithubInstallationToken/,
  "GitHub repository source access must own exact-repository token minting");
assert.match(githubConnection, /from ["']\.\/github_app_configuration\.js["']/,
  "GitHub App connection lifecycle must consume the configuration owner");
assert.match(githubConnection, /from ["']\.\/github_app_installation_store\.js["']/,
  "GitHub App connection lifecycle must consume the installation-record owner");
assert.match(githubRepositoryAccess, /from ["']\.\/github_app_configuration\.js["']/,
  "GitHub repository authorization must consume the shared configuration owner");
assert.match(githubRepositoryAccess, /from ["']\.\/github_app_installation_store\.js["']/,
  "GitHub repository authorization must consume the installation-record owner");
assert.doesNotMatch(githubConnection, /from ["']\.\/github_app_repository_access\.js["']/,
  "GitHub App connection lifecycle must not depend upward on repository source access");
assert.match(githubAppConfiguration, /githubAppJwtConfigured[\s\S]*githubUserOAuthConfigured[\s\S]*githubTokenStorageConfigured/,
  "GitHub App readiness must compose the App, OAuth, and credential-storage owners in one configuration module");
assert.match(githubInstallationStore,
  /MAX_GITHUB_INSTALLATIONS_PER_OWNER\s*=\s*20[\s\S]*assertGithubInstallationCapacity[\s\S]*getOwnedGithubInstallations/,
  "GitHub installation capacity policy and persistence reads must share one module");
for (const [name, symbol] of [
  ["mcp_tool_dispatch.js", "createOwnedRepositoryReadToken"],
  ["github_tools.js", "listOwnedGithubRepositories"],
]) {
  const source = readFileSync(join(workerRoot, name), "utf8");
  assert.match(source, new RegExp(`import\\s*\\{[^}]*\\b${symbol}\\b[^}]*\\}\\s*from [\"']\\./github_app_repository_access\\.js[\"']`),
    `${name} must import ${symbol} from the GitHub repository access owner`);
}
for (const [name, symbol, owner] of [
  ["github_tools.js", "githubAppConfigured", "github_app_configuration.js"],
  ["owner_training_capabilities.js", "githubAppOwnerConnectionConfigured", "github_app_configuration.js"],
  ["mcp_oauth.js", "githubAppOAuthClientSettings", "github_app_configuration.js"],
  ["github_oauth_routes.js", "exchangeGithubOAuthCode", "github_app_configuration.js"],
  ["github_app_connection.js", "githubAppOAuthClientSettings", "github_app_configuration.js"],
  ["github_tools.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
  ["owner_training_capabilities.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
  ["github_app_connection.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
  ["github_app_connection.js", "assertGithubInstallationCapacity", "github_app_installation_store.js"],
  ["github_app_repository_access.js", "getOwnedGithubInstallations", "github_app_installation_store.js"],
]) {
  const source = readFileSync(join(workerRoot, name), "utf8");
  assert.match(source, new RegExp(`import\\s*\\{[^}]*\\b${symbol}\\b[^}]*\\}\\s*from ["']\\./${owner.replaceAll(".", "\\.")}['"]`),
    `${name} must import ${symbol} from its owning module ${owner}`);
}
const githubOAuthRoutes = readFileSync(join(workerRoot, "github_oauth_routes.js"), "utf8");
assert.match(githubOAuthRoutes, /verifyGithubInstallation[\s\S]*from ["']\.\/github_app_installation_api\.js["']/,
  "GitHub OAuth routes must use the installation API owner directly");
assert.match(githubOAuthRoutes, /githubTokenStorageConfigured[\s\S]*from ["']\.\/github_user_token_vault\.js["']/,
  "GitHub OAuth routes must use the token-vault configuration owner directly");
const mcpOAuth = readFileSync(join(workerRoot, "mcp_oauth.js"), "utf8");
assert.match(mcpOAuth, /readGithubOAuthIdentity[\s\S]*from ["']\.\/github_user_oauth\.js["']/,
  "MCP OAuth must use the GitHub user OAuth identity owner directly");
for (const name of ["experiment_input_contract.js", "mcp_result_envelope.js", "mcp_tool_result.js"]) {
  assert.doesNotMatch(readFileSync(join(workerRoot, name), "utf8"),
    /^\s*export\s+(?:\*|\{)[^;]*\bfrom\s*["']\.\//m,
    `${name} must not re-export a helper whose owner is another Worker module`);
}
for (const [name, symbol, owner] of [
  ["index.js", "normalizeTrainingArguments", "training_input_contract.js"],
  ["modal_cpu_submission.js", "normalizeTrainingArguments", "training_input_contract.js"],
  ["mcp_tool_contract.test.js", "MCP_RESULT_STATUSES", "mcp_result_contract.js"],
  ["mcp_tool_result.test.js", "normalizeMcpToolResult", "mcp_result_envelope.js"],
]) {
  const source = readFileSync(join(workerRoot, name), "utf8");
  assert.match(source, new RegExp(`import\\s*\\{[^}]*\\b${symbol}\\b[^}]*\\}\\s*from ["']\\./${owner}["']`),
    `${name} must import ${symbol} from its owning module ${owner}`);
}
const githubRepositoryIdentity = join(workerRoot, "github_repository_identity.js");
const githubRepositoryIdentityConsumers = new Map([
  ["training_source.js", /parseGithubRepositoryIdentity/],
  ["github_user_installation_access.js", /isValidGithubOwnerLogin[\s\S]*isValidGithubRepositoryName[\s\S]*isValidGithubRepositoryFullName/],
  ["github_user_oauth.js", /parseGithubRepositoryApiPath/],
  ["github_app_installation_api.js", /isValidGithubOwnerLogin[\s\S]*isValidGithubRepositoryFullName[\s\S]*parseGithubRepositoryIdentity/],
  ["github_app_repository_access.js", /isValidGithubRepositoryFullName/],
]);
assert.ok(workerFiles.includes(githubRepositoryIdentity),
  "GitHub repository identity syntax must remain reachable through its dedicated owner");
for (const [name, helper] of githubRepositoryIdentityConsumers) {
  const source = readFileSync(join(workerRoot, name), "utf8");
  assert.match(source, /from ["']\.\/github_repository_identity\.js["']/,
    `${name} must depend on github_repository_identity.js`);
  assert.match(source, helper, `${name} must use its shared GitHub repository identity helper`);
}
const duplicateGithubRepositoryIdentityRules = workerFiles.filter((file) => file !== githubRepositoryIdentity &&
  ["A-Za-z0-9-]{0,38}[A-Za-z0-9]", "A-Za-z0-9-]{0,37}[A-Za-z0-9]",
    "A-Za-z0-9_.-]{1,100}", "A-Za-z0-9-]+\\/[A-Za-z0-9_.-]+"].some((fragment) =>
    readFileSync(file, "utf8").includes(fragment)));
assert.deepEqual(duplicateGithubRepositoryIdentityRules, [],
  "GitHub owner, repository-name, and full-name syntax must not be reimplemented outside github_repository_identity.js");

// Hash/signature fixtures must exercise the production serializer so their
// evidence cannot drift from the runtime's canonical JSON contract.
const workerTestFiles = readdirSync(workerRoot)
  .filter((name) => name.endsWith(".test.js"))
  .map((name) => join(workerRoot, name));
const testSupportRoot = join(projectRoot, "test-support");
const testSupportFiles = readdirSync(testSupportRoot)
  .filter((name) => name.endsWith(".js"))
  .map((name) => join(testSupportRoot, name));
const migratedDatabaseFixture = join(testSupportRoot, "migrated_sites_database.js");
const duplicateSqliteSetups = [...workerTestFiles, ...testSupportFiles]
  .filter((file) => file !== migratedDatabaseFixture && /from\s+["']node:sqlite["']/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateSqliteSetups, [],
  "Sites tests must use migrated_sites_database.js instead of creating local SQLite/D1 fixtures");
const duplicateCanonicalJsonFixtures = workerTestFiles.filter((file) =>
  /function\s+(?:canonicalJson|canonical)\s*\(/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateCanonicalJsonFixtures, [],
  "Worker tests must import canonical_json.js instead of defining local canonical serializers");

// OAuth token, PKCE, and encrypted-state values use the same URL-safe byte
// encoding. Keep its alphabet/padding rules in one leaf implementation.
const base64UrlCodec = join(workerRoot, "base64url.js");
const duplicateBase64UrlCodecs = workerFiles.filter((file) => file !== base64UrlCodec &&
  /replaceAll\("\+", "-"\)\.replaceAll\("\/", "_"\)|replaceAll\("-", "\+"\)\.replaceAll\("_", "\/"\)/
    .test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateBase64UrlCodecs, [],
  "Worker modules must use base64url.js instead of duplicating base64url alphabet conversion");
const standardBase64Codec = join(workerRoot, "base64.js");
const duplicateStandardBase64Codecs = workerFiles.filter((file) => file !== standardBase64Codec &&
  /\[A-Za-z0-9\+\/\]\{(?:4|2|3)\}/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateStandardBase64Codecs, [],
  "Worker modules must use base64.js instead of duplicating padded standard-Base64 validation");
assert.ok(workerFiles.includes(standardBase64Codec), "Standard Base64 codec must be a reachable Worker runtime module");
const githubUserTokenOwner = join(workerRoot, "github_user_token.js");
const duplicateGithubUserTokenPatterns = workerFiles.filter((file) => file !== githubUserTokenOwner &&
  /\^gh[ur]_\[A-Za-z0-9_\]\{16,508\}\$/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateGithubUserTokenPatterns, [],
  "GitHub OAuth flows must use github_user_token.js for access and refresh token syntax");
assert.ok(workerFiles.includes(githubUserTokenOwner), "GitHub user-token contract must be a reachable Worker runtime module");
assert.match(readFileSync(join(workerRoot, "github_user_token_vault.js"), "utf8"),
  /tokenType === "access" \? isGithubUserAccessToken\(token\) :\s*tokenType === "refresh" \? isGithubUserRefreshToken\(token\)/,
  "Encrypted GitHub token storage must validate the token kind through github_user_token.js");
assert.match(readFileSync(join(workerRoot, "github_user_token_vault.js"), "utf8"),
  /tokenType === "access" && !isGithubUserAccessToken\(token\)[\s\S]*tokenType === "refresh" && !isGithubUserRefreshToken\(token\)/,
  "Encrypted GitHub token reads must revalidate the decrypted token kind");
const pkceChallengeOwners = workerFiles.filter((file) => file !== join(workerRoot, "oauth_pkce.js") &&
  (/function\s+pkceChallenge\s*\(/.test(readFileSync(file, "utf8")) ||
   /\^\[A-Za-z0-9\._~-\]\{43,128\}\$/.test(readFileSync(file, "utf8"))));
assert.deepEqual(pkceChallengeOwners, [],
  "Worker OAuth flows must use oauth_pkce.js for PKCE S256 derivation and verifier validation");
const runpodJobIdPattern = /\b(?:const|let)\s+(?:JOB_ID|JOB_ID_RE)\s*=\s*\/\^\[A-Za-z0-9_-\]\{4,128\}\$\//;
const duplicateRunpodJobIds = workerFiles.filter((file) => file !== join(workerRoot, "runpod_identity.js") &&
  runpodJobIdPattern.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateRunpodJobIds, [],
  "RunPod consumers must use runpod_identity.js for provider job ID validation");
const idempotencyKeyContract = join(workerRoot, "idempotency_key_contract.js");
const duplicateExperimentIdempotencyKeys = workerFiles.filter((file) => file !== idempotencyKeyContract &&
  /A-Za-z0-9_\.:-\]\{8,128\}/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateExperimentIdempotencyKeys, [],
  "Experiment prepare consumers must use idempotency_key_contract.js for idempotency key syntax");
assert.match(readFileSync(join(workerRoot, "mcp_tool_contract.js"), "utf8"),
  /idempotency_key:\s*\{[^}]*pattern:\s*EXPERIMENT_IDEMPOTENCY_KEY_PATTERN/,
  "Experiment MCP schema must use the runtime idempotency key contract");
const mapTrainingLabelContract = join(workerRoot, "map_training_label_contract.js");
const duplicateMapTrainingLabels = workerFiles.filter((file) => file !== mapTrainingLabelContract &&
  /\^\[A-Za-z0-9\]\[A-Za-z0-9_-\]\{0,63\}\$/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateMapTrainingLabels, [],
  "MAP training labels must use the generated cross-runtime lexical contract");
assert.match(readFileSync(join(workerRoot, "mcp_tool_contract.js"), "utf8"),
  /dataset:\s*\{[^}]*pattern:\s*MAP_TRAINING_LABEL_SCHEMA_PATTERN/,
  "MCP dataset schema must use the generated MAP training label contract");
const fixedBase64UrlTextCopies = workerFiles.filter((file) => file !== base64UrlCodec &&
  /\[A-Za-z0-9_-\]\{(?:32|43)\}/.test(readFileSync(file, "utf8")));
assert.deepEqual(fixedBase64UrlTextCopies, [],
  "Worker modules must use base64url.js for fixed-byte-count URL-safe token validation");

// Random bytes, token encodings, and AES-GCM IVs share one bounded Web Crypto
// boundary so a future call site cannot quietly add a weaker local generator.
const secureRandomBoundary = join(workerRoot, "secure_random.js");
const directRandomSources = workerFiles.filter((file) => file !== secureRandomBoundary &&
  /\bcrypto\.getRandomValues\s*\(/.test(readFileSync(file, "utf8")));
assert.deepEqual(directRandomSources, [],
  "Worker cryptographic random generation must use secure_random.js");

// Digests, HMACs, artifact IDs, and random tokens use one canonical byte-to-hex
// implementation so encoding details cannot drift between domains.
const hexCodec = join(workerRoot, "hex.js");
const byteToHexPattern = /\.toString\(\s*16\s*\)\.padStart\(\s*2\s*,\s*(?:0|["']0["'])\s*\)/;
assert.match('byte.toString(16).padStart(2, 0)', byteToHexPattern,
  "Hex ownership guard must recognize a numeric zero padding literal");
assert.match('byte.toString(16).padStart(2, "0")', byteToHexPattern,
  "Hex ownership guard must recognize a string zero padding literal");
const duplicateHexCodecs = workerFiles.filter((file) => file !== hexCodec &&
  byteToHexPattern.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateHexCodecs, [],
  "Worker modules must use hex.js instead of duplicating byte-to-hex conversion");

// ChatGPT's identity header and allowlist are interpreted only in the request
// authentication boundary. Other modules may ask its exported helpers, but
// must not read the raw identity header or allowlist.
const requestAuthBoundary = join(workerRoot, "mcp_request_auth.js");
const platformIdentitySources = workerFiles.filter((file) =>
  file !== requestAuthBoundary &&
    /oai-authenticated-user-id|GPU_CONTROL_ALLOWED_USER_IDS/.test(readFileSync(file, "utf8")));
assert.deepEqual(platformIdentitySources, [],
  "ChatGPT platform identity and owner allowlist may only be interpreted by mcp_request_auth.js");

// Monetary ceilings/reservations and the Modal GPU workload kill switch have
// different owners. Budget projection must not read or project admission state.
const providerBudgetPolicy = readFileSync(join(workerRoot, "provider_budget_policy.js"), "utf8");
const modalGpuPolicy = readFileSync(join(workerRoot, "modal_gpu_policy.js"), "utf8");
const providerBudgetProjection = providerBudgetPolicy.slice(
  providerBudgetPolicy.indexOf("export async function readProviderBudgetPolicy"),
  providerBudgetPolicy.indexOf("export function assessModalTrainingBudget"));
assert.doesNotMatch(providerBudgetProjection, /modal_gpu_admission_policy|modal_gpu_admission_enabled/,
  "Provider budget projection must not read or expose Modal GPU workload admission");
assert.doesNotMatch(providerBudgetPolicy, /modal_gpu_admission_enabled|requireGpuAdmission/,
  "Modal GPU admission fields must use the distinct workload-admission contract");
assert.match(modalGpuPolicy, /FROM modal_gpu_admission_policy/,
  "Modal GPU workload admission state must be read by its policy owner");

// The browser's exact-plan confirmation is one HTTP/security boundary. Keep
// challenge issuance and consumption out of the transport composition root.
const trainingAuthorizationBoundary = join(workerRoot, "training_authorization_routes.js");
const confirmationChallengeSources = workerFiles.filter((file) =>
  file !== trainingAuthorizationBoundary && /authorization_challenges/.test(readFileSync(file, "utf8")));
assert.deepEqual(confirmationChallengeSources, [],
  "Browser authorization challenge issuance and consumption must stay inside training_authorization_routes.js");

// Shared MCP argument routing delegates provider-specific training policy.
const sharedInputBoundary = join(workerRoot, "experiment_input_contract.js");
assert.doesNotMatch(readFileSync(sharedInputBoundary, "utf8"),
  /mapTrainingConfiguration|MAP_TRAINING_|OWNER_TRAINING_/,
  "Shared experiment input routing must delegate training policy and defaults to training_input_contract.js");

// The scalar-setting owner map is declarative contract data, separate from
// discovery. D1/R2 are injected resource capabilities, not scalar settings.
const workerConfigurationContract = parseJsonText(readFileSync(
  join(projectRoot, "contracts/worker-environment-ownership.json"), "utf8"));
assert.deepEqual(Object.keys(workerConfigurationContract).sort(), ["schema_version", "settings"]);
assert.equal(workerConfigurationContract.schema_version, 1);
assert.ok(workerConfigurationContract.settings &&
  typeof workerConfigurationContract.settings === "object" &&
  !Array.isArray(workerConfigurationContract.settings));
const workerConfigurationOwners = new Map(Object.entries(workerConfigurationContract.settings));
assert.ok([...workerConfigurationOwners].every(([name, owner]) =>
  /^[A-Z][A-Z0-9_]*$/.test(name) && typeof owner === "string" && owner.endsWith(".js")),
"Worker setting contract must map uppercase setting names to one module owner");
const workerSettingReadPatterns = [
  /\benv(?:\?\.|\.)\s*([A-Z][A-Z0-9_]*)/g,
  /\benv(?:\?\.)?\s*\[\s*["']([A-Z][A-Z0-9_]*)["']\s*\]/g,
];
function staticallyNamedEnvironmentReads(source) {
  const reads = new Set(workerSettingReadPatterns.flatMap((pattern) =>
    [...source.matchAll(new RegExp(pattern.source, pattern.flags))]
      .filter((match) => source[match.index - 1] !== ".")
      .map((match) => match[1])));
  const destructuring = /\b(?:const|let|var)\s*\{([^}]*)\}\s*=\s*env\b/gs;
  for (const match of source.matchAll(destructuring)) {
    for (const name of match[1].matchAll(/\b([A-Z][A-Z0-9_]*)\b/g)) reads.add(name[1]);
  }
  return reads;
}
assert.deepEqual([...staticallyNamedEnvironmentReads(
  'env.VALUE; env?.OPTIONAL; env["BRACKET"]; env?.["OPTIONAL_BRACKET"]; ' +
  'const { DESTRUCTURED: alias } = env; endpoint.env?.EXTERNAL;')].sort(),
["BRACKET", "DESTRUCTURED", "OPTIONAL", "OPTIONAL_BRACKET", "VALUE"]);
const unownedWorkerSettings = new Set();
const workerConfigurationViolations = [];
const observedWorkerSettings = new Set();
for (const file of workerFiles) {
  const source = readFileSync(file, "utf8");
  const reads = staticallyNamedEnvironmentReads(source);
  for (const name of reads) {
    if (name === "DB" || name === "BUCKET") continue;
    observedWorkerSettings.add(name);
    const owner = workerConfigurationOwners.get(name);
    if (!owner) { unownedWorkerSettings.add(name); continue; }
    if (file !== join(workerRoot, owner)) workerConfigurationViolations.push(`${name}: ${file} (owner ${owner})`);
  }
}
assert.deepEqual([...unownedWorkerSettings].sort(), [],
  "Every statically named Worker setting must have exactly one owner");
assert.deepEqual(workerConfigurationViolations, [],
  `Worker settings may only be read by their declared owner:\n${workerConfigurationViolations.join("\n")}`);
const orphanedWorkerSettings = [...workerConfigurationOwners.keys()]
  .filter((name) => !observedWorkerSettings.has(name));
assert.deepEqual(orphanedWorkerSettings, [],
  "Remove Worker settings from the owner map when their runtime reads are removed");
const dynamicWorkerConfigurationOwners = new Map(
  MODAL_ACCOUNT_EVIDENCE_KEYS.map((name) => [name, "modal_account_evidence.js"]));
const configurationOwnershipDocument = readFileSync(
  join(projectRoot, "../../docs/architecture/configuration-ownership.md"), "utf8");
const workerSettingsSection = configurationOwnershipDocument
  .split("## Sites Worker settings\n")[1]?.split("\n## ", 1)[0];
assert.ok(workerSettingsSection, "Sites Worker settings inventory must have a named section");
const workerSettingsTable = workerSettingsSection.split("\nAll rows above", 1)[0];
const documentedWorkerSettings = new Set(
  [...workerSettingsTable.matchAll(/`([A-Z][A-Z0-9_]+)`/g)].map((match) => match[1]));
const ownedWorkerSettings = new Set([
  ...workerConfigurationOwners.keys(), ...dynamicWorkerConfigurationOwners.keys(),
]);
assert.deepEqual([...documentedWorkerSettings].sort(), [...ownedWorkerSettings].sort(),
  "Sites Worker configuration docs must list exactly the statically and dynamically owned settings");
const computedEnvironmentRead = /\benv(?:\?\.)?\s*\[\s*[A-Za-z_$][A-Za-z0-9_$]*\s*\]/;
const computedEnvironmentReadSources = workerFiles.filter((file) =>
  computedEnvironmentRead.test(readFileSync(file, "utf8")));
assert.deepEqual(computedEnvironmentReadSources,
  [...dynamicWorkerConfigurationOwners.values()].map((name) => join(workerRoot, name)).filter((name, index, all) => all.indexOf(name) === index),
  "Computed Worker environment reads must remain in the bounded account-evidence parser");
const accountEvidenceOwner = readFileSync(join(workerRoot, "modal_account_evidence.js"), "utf8");
assert.match(accountEvidenceOwner, /ACCOUNT_EVIDENCE_KEYS\.has\(key\)/,
  "Computed account-evidence binding names must be an explicit allowlist");

const ownerIdentityBoundary = join(workerRoot, "owner_identity.js");
const ownerIdentityRuleCopies = workerFiles.filter((file) => file !== ownerIdentityBoundary &&
  readFileSync(file, "utf8").includes("[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}"));
assert.deepEqual(ownerIdentityRuleCopies, [],
  "Sites owner ID syntax may only be defined by owner_identity.js");

const lowercaseHexBoundary = join(workerRoot, "hex.js");
const lowercaseHexPatternCopies = workerFiles.filter((file) => file !== lowercaseHexBoundary &&
  /\[(?:0-9a-f|a-f0-9)\]/.test(readFileSync(file, "utf8")));
assert.deepEqual(lowercaseHexPatternCopies, [],
  "Lowercase-hex character syntax and byte-length patterns must come from hex.js");

const runArtifactStorageOwner = join(workerRoot, "run_artifacts.js");
const rawArtifactBucketAccess = workerFiles.filter((file) => file !== runArtifactStorageOwner &&
  readFileSync(file, "utf8").includes(".BUCKET"));
assert.deepEqual(rawArtifactBucketAccess, [],
  "R2 binding capability checks and access must stay behind run_artifacts.js");

const providerJournalOwners = new Map([
  ["provider_account_leases", "provider_account_lease.js"],
  ["modal_gpu_active_lease", "modal_gpu_active_lease.js"],
]);
for (const [table, owner] of providerJournalOwners) {
  const ownerFile = join(workerRoot, owner);
  const mutation = new RegExp(String.raw`\b(?:INSERT(?:\s+OR\s+(?:IGNORE|REPLACE))?\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\s+${table}\b`, "i");
  const otherWriters = workerFiles.filter((file) => file !== ownerFile && mutation.test(readFileSync(file, "utf8")));
  assert.deepEqual(otherWriters, [],
    `${table} mutations must use its lifecycle owner ${owner}`);
}

const artifactTransferPolicy = join(workerRoot, "artifact_transfer_policy.js");
const artifactChunkLiterals = /(?:24\s*\*\s*1024|24576)/;
const artifactChunkConsumers = ["run_artifacts.js", "experiment_input_contract.js",
  "training_input_contract.js", "mcp_tool_contract.js"].map((name) => join(workerRoot, name));
const duplicateArtifactChunkLimits = artifactChunkConsumers.filter((file) =>
  file !== artifactTransferPolicy && artifactChunkLiterals.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateArtifactChunkLimits, [],
  "MCP artifact chunk limits must be imported from artifact_transfer_policy.js");

const artifactStorageSources = workerFiles.filter((file) =>
  file !== join(workerRoot, "run_artifacts.js") && /\bBUCKET\.(?:get|put|delete)\s*\(/.test(readFileSync(file, "utf8")));
assert.deepEqual(artifactStorageSources, [],
  "R2 run artifact reads, writes, and cleanup must stay inside run_artifacts.js");

const boundedResponseReader = join(workerRoot, "http_response_body.js");
const rawResponseReaders = workerFiles.filter((file) =>
  file !== boundedResponseReader && /response\.body\??\.getReader\s*\(/.test(readFileSync(file, "utf8")));
assert.deepEqual(rawResponseReaders, [],
  "External HTTP response streams must use http_response_body.js for bounded byte collection");

const boundedJsonObjectReaders = new Set([
  join(workerRoot, "provider_adapter_client.js"),
  join(workerRoot, "runpod_provider.js"),
  join(workerRoot, "modal_http_client.js"),
]);
const duplicateBoundedJsonObjectDecoders = workerFiles.filter((file) =>
  boundedJsonObjectReaders.has(file) && /new TextDecoder\(["']utf-8["'],\s*\{\s*fatal:\s*true\s*\}\)\.decode\(bytes\)/
    .test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateBoundedJsonObjectDecoders, [],
  "Provider adapter, RunPod, and Modal JSON object responses must use readBoundedJsonObject");

const sharedJsonCodec = join(workerRoot, "json_codec.js");
const duplicateHttpJsonDecoders = [
  join(workerRoot, "http_request_body.js"),
  join(workerRoot, "http_response_body.js"),
].filter((file) => file !== sharedJsonCodec &&
  /JSON\.parse\s*\(|new TextDecoder\(["']utf-8["']/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateHttpJsonDecoders, [],
  "HTTP request and response JSON decoding must use json_codec.js");

const strictJsonByteConsumers = new Map([
  [join(workerRoot, "training_contract.js"), ["decodeUtf8Bytes", "parseJsonBytes"]],
  [join(workerRoot, "runpod_completion.js"), ["decodeUtf8Bytes", "parseJsonText"]],
]);
for (const [file, helpers] of strictJsonByteConsumers) {
  const source = readFileSync(file, "utf8");
  const name = file.slice(file.lastIndexOf("/") + 1);
  assert.doesNotMatch(source, /JSON\.parse\s*\(|new TextDecoder\(["']utf-8["']/,
    `${name} must use the shared JSON codec for strict byte decoding`);
  for (const helper of helpers) {
    assert.match(source, new RegExp(`\\b${helper}\\b`),
      `${name} must use ${helper} from json_codec.js`);
  }
}

const trainingUseCases = new Set(["training_preview.js", "training_prepare.js", "training_submit.js"]);
const forbiddenTrainingDependencies = new Map([
  ["training_preview.js", new Set(["training_prepare.js", "training_submit.js"])],
  ["training_prepare.js", new Set(["training_submit.js"])],
]);

for (const [file, dependencies] of graph) {
  assert.ok(workerFiles.includes(file));
  assert.ok(!dependencies.includes(entrypoint), `${file}: domain modules must not import the Worker entrypoint`);
  if (file.endsWith("_contract.js")) {
    const useCases = dependencies.filter((dependency) => trainingUseCases.has(dependency.split("/").at(-1)));
    assert.deepEqual(useCases, [], `${file}: contracts must consume training policy/contracts, not training use cases`);
  }
  const forbidden = forbiddenTrainingDependencies.get(file.split("/").at(-1));
  if (forbidden) {
    const dependenciesByUseCase = dependencies.map((dependency) => dependency.split("/").at(-1));
    assert.deepEqual(dependenciesByUseCase.filter((dependency) => forbidden.has(dependency)), [],
      `${file}: training use-case dependencies must flow from preview to prepare to submit`);
  }
}
console.log(`Worker architecture is acyclic across ${workerFiles.length} runtime modules.`);
