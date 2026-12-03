import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { assertWorkerRuntimeReachable, discoverWorkerModules } from "./worker-module-graph.mjs";
import { MODAL_ACCOUNT_EVIDENCE_KEYS } from "../worker/modal_account_evidence.js";

const projectRoot = fileURLToPath(new URL("../", import.meta.url));
const workerRoot = join(projectRoot, "worker");
const { graph, runtimeFiles: workerFiles, reachableFiles, entrypoint } = discoverWorkerModules(workerRoot);
assertWorkerRuntimeReachable({ entrypoint, runtimeFiles: workerFiles, reachableFiles });

const architectureMap = readFileSync(join(projectRoot, "..", "..", "docs", "architecture", "repository-map.md"), "utf8");
const workerGraphSnapshot = architectureMap.match(
  /Worker graph contains (\d+) modules and (\d+) edges\.[\s\S]{0,160}?all (\d+) Worker modules are reachable/,
);
assert.ok(workerGraphSnapshot, "Repository map must publish the guarded Worker graph counts");
assert.deepEqual(workerGraphSnapshot.slice(1).map(Number), [
  workerFiles.length,
  [...graph.values()].reduce((total, dependencies) => total + dependencies.length, 0),
  reachableFiles.length,
], "Repository map Worker graph counts must match the static source graph");

const mcpDispatcher = readFileSync(join(workerRoot, "mcp_tool_dispatch.js"), "utf8");
assert.match(mcpDispatcher, /dispatchExperimentTool\s*,\s*isExperimentTool\s*,\s*modalGpuProviderEvidence/,
  "MCP transport dispatcher must delegate experiment tool routing to its feature boundary");
assert.doesNotMatch(mcpDispatcher, /if\s*\(name\s*===\s*["']experiment_/,
  "MCP transport dispatcher must not own individual experiment routing branches");
const experimentDispatcher = readFileSync(join(workerRoot, "experiment_tool_dispatch.js"), "utf8");
assert.match(experimentDispatcher, /const EXPERIMENT_TOOLS\s*=\s*new Set\(/,
  "Experiment tool membership must have one feature-level owner");
assert.match(experimentDispatcher, /submitRunpodExperiment[\s\S]*submitGoogleColabExperiment[\s\S]*submitDelegatedExperiment[\s\S]*submitModalCpuRun/,
  "Experiment provider selection must stay inside the experiment feature boundary");
const oauthTokenProtocol = readFileSync(join(workerRoot, "mcp_oauth.js"), "utf8");
assert.doesNotMatch(oauthTokenProtocol, /(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+mcp_oauth_(?:clients|registration_limits)\b/i,
  "MCP OAuth public client registration persistence must stay in mcp_oauth_client_registry.js");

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

// This is the complete owner map for statically named Worker settings.
// D1/R2 are injected resource capabilities rather than scalar settings. R2
// object operations stay behind their storage owner checks below.
const workerConfigurationOwners = new Map([
  ["GPU_CONTROL_ALLOWED_USER_IDS", "mcp_request_auth.js"],
  ...["GITHUB_APP_ID", "GITHUB_APP_SLUG", "GITHUB_APP_PRIVATE_KEY"]
    .map((name) => [name, "github_app_jwt.js"]),
  ["GITHUB_APP_TOKEN_ENCRYPTION_KEY", "github_user_token_vault.js"],
  ...["GITHUB_APP_CLIENT_ID", "GITHUB_APP_CLIENT_SECRET", "GITHUB_APP_OAUTH_CALLBACK_URL"]
    .map((name) => [name, "github_user_oauth.js"]),
  ...["GOOGLE_COLAB_OAUTH_CLIENT_ID", "GOOGLE_COLAB_OAUTH_CLIENT_SECRET",
    "GOOGLE_COLAB_OAUTH_CALLBACK_URL", "GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY"]
    .map((name) => [name, "google_colab_connection.js"]),
  ["GOOGLE_COLAB_WORKLOAD_ADMISSION_ENABLED", "google_colab_policy.js"],
  ["CPU_WORKLOAD_ADMISSION_ENABLED", "modal_cpu_policy.js"],
  ...["CPU_WORKLOAD_REPOSITORY", "CPU_WORKLOAD_SOURCE_SHA", "CPU_WORKLOAD_IMAGE_DIGEST",
    "MODAL_WORKLOAD_IMAGE_FINGERPRINT"].map((name) => [name, "modal_cpu_configuration.js"]),
  ...["MODAL_API_URL", "MODAL_PROXY_TOKEN_ID", "MODAL_PROXY_TOKEN_SECRET"]
    .map((name) => [name, "modal_http_client.js"]),
  ["MODAL_GPU_WORKLOAD_ADMISSION_ENABLED", "modal_gpu_policy.js"],
  ...["MAP_TRAINING_ADMISSION_ENABLED", "MAP_TRAINING_SOURCE_SHA", "MAP_TRAINING_MODAL_IMAGE_ID",
    "MAP_TRAINING_IMAGE_DIGEST", "MAP_TRAINING_HOURLY_MICROUSD", "MAP_TRAINING_QUOTE_EXPIRES_AT",
    "MAP_TRAINING_RUNTIME_SECONDS", "MAP_TRAINING_MONTHLY_MICROUSD"]
    .map((name) => [name, "map_training_configuration.js"]),
  ["MAP_TRAINING_CONTROL_PLANE_SHA", "training_security_configuration.js"],
  ...["OWNER_TRAINING_RUNTIME_IMAGE_ID", "OWNER_TRAINING_HOURLY_MICROUSD",
    "OWNER_TRAINING_STAGING_HOURLY_MICROUSD", "OWNER_TRAINING_QUOTE_EXPIRES_AT",
    "OWNER_TRAINING_MAX_RUNTIME_SECONDS", "OWNER_TRAINING_MAX_COST_MICROUSD",
    "OWNER_TRAINING_MONTHLY_MICROUSD", "OWNER_TRAINING_ADMISSION_ENABLED"]
    .map((name) => [name, "training_runtime_profile.js"]),
  ...["PROVIDER_ADAPTER_URL", "PROVIDER_ADAPTER_HMAC_KEY_B64", "PROVIDER_ADAPTER_KEY_ID",
    "PROVIDER_ADAPTER_PROXY_TOKEN_ID", "PROVIDER_ADAPTER_PROXY_TOKEN_SECRET"]
    .map((name) => [name, "provider_adapter_client.js"]),
  ...["RUNPOD_API_KEY", "RUNPOD_WORKLOAD_IMAGE", "RUNPOD_SERVERLESS_ENDPOINT_ID", "RUNPOD_GPU_ID",
    "RUNPOD_SERVERLESS_HOURLY_PRICE_USD", "RUNPOD_SERVERLESS_GPU_POOL_ID", "RUNPOD_WORKLOAD_SOURCE_SHA",
    "RUNPOD_USE_PROVIDER_ADAPTER"].map((name) => [name, "runpod_configuration.js"]),
  ...["RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED", "RUNPOD_WORKLOAD_ADMISSION_ENABLED"]
    .map((name) => [name, "runpod_admission.js"]),
  ...["RUNPOD_ACCOUNT_SCOPE_ID", "RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64", "RUNPOD_STATE_KEY_B64"]
    .map((name) => [name, "runpod_lifecycle.js"]),
]);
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
// Keep the architecture inventory synchronized with the executable owners.
// This table is an operator-facing inventory, so a hand-maintained name that
// drifts from the guard would otherwise silently mislead future changes.
const configurationOwnershipDocument = readFileSync(
  join(projectRoot, "../../docs/architecture/configuration-ownership.md"), "utf8");
const sitesSettingsSection = configurationOwnershipDocument
  .split("## Sites Worker settings")[1]?.split("## Remaining inventory work")[0];
assert.ok(sitesSettingsSection, "Configuration ownership document must contain the Sites Worker settings inventory");
const documentedWorkerSettings = new Set(
  [...sitesSettingsSection.matchAll(/^\|.*$/gm)]
    .flatMap(([row]) => [...row.matchAll(/`([A-Z][A-Z0-9_]+)`/g)].map((match) => match[1])));
const ownedWorkerSettings = new Set([
  ...workerConfigurationOwners.keys(),
  ...dynamicWorkerConfigurationOwners.keys(),
]);
assert.deepEqual([...documentedWorkerSettings].sort(), [...ownedWorkerSettings].sort(),
  "Sites Worker setting inventory must match the statically and dynamically guarded owners");
const settingsByDocumentationRow = new Map();
const ownerBySetting = new Map([
  ...workerConfigurationOwners,
  ...dynamicWorkerConfigurationOwners,
]);
for (const [row] of sitesSettingsSection.matchAll(/^\|.*$/gm)) {
  const names = [...row.matchAll(/`([A-Z][A-Z0-9_]*)`/g)].map((match) => match[1]);
  for (const name of names) {
    const rows = settingsByDocumentationRow.get(name) ?? [];
    rows.push(row);
    settingsByDocumentationRow.set(name, rows);
  }
}
for (const [rowIndex, [row]] of [...sitesSettingsSection.matchAll(/^\|.*$/gm)].entries()) {
  const names = [...row.matchAll(/`([A-Z][A-Z0-9_]*)`/g)].map((match) => match[1]);
  if (names.length === 0) continue;
  const rowSettings = new Set(names);
  const expectedOwners = new Set(names.map((name) => ownerBySetting.get(name)));
  const documentedOwners = new Set(
    [...row.matchAll(/`([a-z][a-z0-9_]*\.js)`/g)].map((match) => match[1]));
  for (const owner of expectedOwners) {
    assert.ok(documentedOwners.has(owner),
      `Sites settings inventory row ${rowIndex + 1} must cite reader ${owner}`);
  }
  for (const name of rowSettings) {
    assert.equal(settingsByDocumentationRow.get(name).length, 1,
      `Sites setting ${name} must appear in exactly one owner row`);
  }
}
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
  readFileSync(file, "utf8").includes("[0-9a-f]"));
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
  ["google_colab_run_operations", "google_colab_operation_store.js"],
]);
for (const [table, owner] of providerJournalOwners) {
  const ownerFile = join(workerRoot, owner);
  const mutation = new RegExp(String.raw`\b(?:INSERT(?:\s+OR\s+(?:IGNORE|REPLACE))?\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\s+${table}\b`, "i");
  const otherWriters = workerFiles.filter((file) => file !== ownerFile && mutation.test(readFileSync(file, "utf8")));
  assert.deepEqual(otherWriters, [],
    `${table} mutations must use its lifecycle owner ${owner}`);
}

// Colab runtime and artifact bounds cross the plan, generated-code, retrieval,
// and receipt-validation boundaries. Keep the numeric source in one module so
// the remote runner and the control plane cannot silently drift apart.
const googleColabExecutionLimitsBoundary = join(workerRoot, "google_colab_execution_limits.js");
const colabExecutionLimitLiterals = /(?:360|50\s*\*\s*1024\s*\*\s*1024|100\s*\*\s*1024\s*\*\s*1024)/;
const colabExecutionLimitConsumers = ["google_colab_plan.js", "google_colab_execution_code.js",
  "google_colab_result.js", "google_colab_runtime_files.js"].map((name) => join(workerRoot, name));
const duplicateGoogleColabExecutionLimits = colabExecutionLimitConsumers.filter((file) =>
  file !== googleColabExecutionLimitsBoundary && colabExecutionLimitLiterals.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateGoogleColabExecutionLimits, [],
  "Colab execution and artifact limits must be imported from google_colab_execution_limits.js");

const googleColabResourceIdentityBoundary = join(workerRoot, "google_colab_mcp_contract.js");
const googleColabResourceIdentitySources = ["google_colab_lifecycle.js"].map((name) => join(workerRoot, name));
const duplicateGoogleColabResourceIdentityRules = googleColabResourceIdentitySources.filter((file) =>
  /gpu-control-\$\{runId\.slice\(0, 24\)\}/.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateGoogleColabResourceIdentityRules, [],
  `Colab runtime and session identities must use ${googleColabResourceIdentityBoundary}`);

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
