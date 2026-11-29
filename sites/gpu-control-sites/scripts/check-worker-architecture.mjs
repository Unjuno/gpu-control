import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { assertWorkerRuntimeReachable, discoverWorkerModules } from "./worker-module-graph.mjs";

const projectRoot = fileURLToPath(new URL("../", import.meta.url));
const workerRoot = join(projectRoot, "worker");
const { graph, runtimeFiles: workerFiles, reachableFiles, entrypoint } = discoverWorkerModules(workerRoot);
assertWorkerRuntimeReachable({ entrypoint, runtimeFiles: workerFiles, reachableFiles });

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

// The GitHub App connection module owns its provider, OAuth, and token-storage
// settings. Other routes consume checked projections instead of re-reading
// raw bindings, so app credentials stay inside the connection boundary.
const githubAppConfigurationBoundary = join(workerRoot, "github_app_connection.js");
const githubAppConfigurationSources = modulesReadingBindingsOutside(githubAppConfigurationBoundary,
  ["GITHUB_APP_ID", "GITHUB_APP_SLUG", "GITHUB_APP_PRIVATE_KEY", "GITHUB_APP_CLIENT_ID",
    "GITHUB_APP_CLIENT_SECRET", "GITHUB_APP_OAUTH_CALLBACK_URL", "GITHUB_APP_TOKEN_ENCRYPTION_KEY"]);
assert.deepEqual(githubAppConfigurationSources, [],
  "GitHub App configuration bindings may only be read by github_app_connection.js");

// The browser's exact-plan confirmation is one HTTP/security boundary. Keep
// challenge issuance and consumption out of the transport composition root.
const trainingAuthorizationBoundary = join(workerRoot, "training_authorization_routes.js");
const confirmationChallengeSources = workerFiles.filter((file) =>
  file !== trainingAuthorizationBoundary && /authorization_challenges/.test(readFileSync(file, "utf8")));
assert.deepEqual(confirmationChallengeSources, [],
  "Browser authorization challenge issuance and consumption must stay inside training_authorization_routes.js");

// Owner-selected runtime profile values and provider configuration bindings
// are normalized in one module. Guard direct, bracket-notation, and object
// destructuring reads so a syntax change cannot bypass ownership checks.
function modulesReadingBindingsOutside(boundary, bindings) {
  const name = `(?:${bindings.join("|")})`;
  const directRead = new RegExp(`\\benv(?:\\?\\.|\\s*\\.\\s*)${name}\\b|\\benv(?:\\?\\.)?\\[\\s*["']${name}["']\\s*\\]`);
  const destructuredRead = new RegExp(`\\b(?:const|let|var)\\s*\\{[^}]*\\b${name}\\b[^}]*\\}\\s*=\\s*env\\b`, "s");
  const sample = bindings[0];
  assert.match(`env.${sample}`, directRead);
  assert.match(`env?.${sample}`, directRead);
  assert.match(`env["${sample}"]`, directRead);
  assert.match(`const { ${sample}: alias } = env`, destructuredRead);
  return workerFiles.filter((file) =>
    file !== boundary && [directRead, destructuredRead].some((pattern) => pattern.test(readFileSync(file, "utf8"))));
}

const trainingRuntimeProfileBoundary = join(workerRoot, "training_runtime_profile.js");
const ownerRuntimeProfileBindings = ["OWNER_TRAINING_RUNTIME_IMAGE_ID", "OWNER_TRAINING_HOURLY_MICROUSD",
  "OWNER_TRAINING_STAGING_HOURLY_MICROUSD", "OWNER_TRAINING_QUOTE_EXPIRES_AT",
  "OWNER_TRAINING_MAX_RUNTIME_SECONDS", "OWNER_TRAINING_MAX_COST_MICROUSD",
  "OWNER_TRAINING_MONTHLY_MICROUSD", "OWNER_TRAINING_ADMISSION_ENABLED"];
const ownerRuntimeProfileSources = modulesReadingBindingsOutside(trainingRuntimeProfileBoundary,
  ownerRuntimeProfileBindings);
assert.deepEqual(ownerRuntimeProfileSources, [],
  "Owner training runtime profile values may only be read by training_runtime_profile.js");

// RunPod admission and completion transport are one provider-owned decision.
// Capabilities, planning and submission may consume the decision, but must not
// parse its raw environment settings independently.
const runpodAdmissionBoundary = join(workerRoot, "runpod_admission.js");
const runpodAdmissionSources = modulesReadingBindingsOutside(runpodAdmissionBoundary,
  ["RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED", "RUNPOD_WORKLOAD_ADMISSION_ENABLED"]);
assert.deepEqual(runpodAdmissionSources, [],
  "RunPod admission and completion transport settings may only be read by runpod_admission.js");

const runpodConfigurationBoundary = join(workerRoot, "runpod_configuration.js");
const runpodConfigurationSources = modulesReadingBindingsOutside(runpodConfigurationBoundary,
  ["RUNPOD_API_KEY", "RUNPOD_WORKLOAD_IMAGE", "RUNPOD_SERVERLESS_ENDPOINT_ID", "RUNPOD_GPU_ID",
    "RUNPOD_SERVERLESS_HOURLY_PRICE_USD", "RUNPOD_SERVERLESS_GPU_POOL_ID", "RUNPOD_WORKLOAD_SOURCE_SHA",
    "RUNPOD_USE_PROVIDER_ADAPTER"]);
assert.deepEqual(runpodConfigurationSources, [],
  "RunPod provider profile and selected transport settings may only be parsed by runpod_configuration.js");

const sharedInputBoundary = join(workerRoot, "experiment_input_contract.js");
assert.doesNotMatch(readFileSync(sharedInputBoundary, "utf8"),
  /mapTrainingConfiguration|MAP_TRAINING_|OWNER_TRAINING_/,
  "Shared experiment input routing must delegate training policy and defaults to training_input_contract.js");

const modalCpuPolicyBoundary = join(workerRoot, "modal_cpu_policy.js");
const modalCpuAdmissionSources = modulesReadingBindingsOutside(modalCpuPolicyBoundary,
  ["CPU_WORKLOAD_ADMISSION_ENABLED"]);
assert.deepEqual(modalCpuAdmissionSources, [],
  "Modal CPU admission may only be interpreted by modal_cpu_policy.js");

const modalCpuConfigurationBoundary = join(workerRoot, "modal_cpu_configuration.js");
const modalCpuConfigurationSources = modulesReadingBindingsOutside(modalCpuConfigurationBoundary,
  ["CPU_WORKLOAD_REPOSITORY", "CPU_WORKLOAD_SOURCE_SHA", "CPU_WORKLOAD_IMAGE_DIGEST",
    "MODAL_WORKLOAD_IMAGE_FINGERPRINT"]);
assert.deepEqual(modalCpuConfigurationSources, [],
  "Modal CPU source and image identity may only be read by modal_cpu_configuration.js");

const modalGpuPolicyBoundary = join(workerRoot, "modal_gpu_policy.js");
const modalGpuAdmissionSources = modulesReadingBindingsOutside(modalGpuPolicyBoundary,
  ["MODAL_GPU_WORKLOAD_ADMISSION_ENABLED"]);
assert.deepEqual(modalGpuAdmissionSources, [],
  "Modal GPU admission may only be interpreted by modal_gpu_policy.js");

const googleColabOAuthBoundary = join(workerRoot, "google_colab_connection.js");
const googleColabOAuthSources = modulesReadingBindingsOutside(googleColabOAuthBoundary,
  ["GOOGLE_COLAB_OAUTH_CALLBACK_URL", "GOOGLE_COLAB_TOKEN_ENCRYPTION_KEY"]);
assert.deepEqual(googleColabOAuthSources, [],
  "Google Colab OAuth callback and token-encryption configuration may only be interpreted by google_colab_connection.js");

const providerAdapterConfigurationBoundary = join(workerRoot, "provider_adapter_client.js");
const providerAdapterConfigurationSources = modulesReadingBindingsOutside(providerAdapterConfigurationBoundary,
  ["PROVIDER_ADAPTER_URL", "PROVIDER_ADAPTER_HMAC_KEY_B64", "PROVIDER_ADAPTER_KEY_ID",
    "PROVIDER_ADAPTER_PROXY_TOKEN_ID", "PROVIDER_ADAPTER_PROXY_TOKEN_SECRET"]);
assert.deepEqual(providerAdapterConfigurationSources, [],
  "Provider adapter bindings may only be interpreted by provider_adapter_client.js");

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

const artifactTransferPolicy = join(workerRoot, "artifact_transfer_policy.js");
const artifactChunkLiterals = /(?:24\s*\*\s*1024|24576)/;
const artifactChunkConsumers = ["run_artifacts.js", "experiment_input_contract.js",
  "training_input_contract.js", "mcp_tool_contract.js"].map((name) => join(workerRoot, name));
const duplicateArtifactChunkLimits = artifactChunkConsumers.filter((file) =>
  file !== artifactTransferPolicy && artifactChunkLiterals.test(readFileSync(file, "utf8")));
assert.deepEqual(duplicateArtifactChunkLimits, [],
  "MCP artifact chunk limits must be imported from artifact_transfer_policy.js");

// The reviewed MAP workload profile has one environment parser as well. The
// live admission decision remains separate from profile validity, and the
// shared control-plane signing key has its own identity/security concern.
const mapTrainingConfigBoundary = join(workerRoot, "map_training_configuration.js");
const mapTrainingConfigBindings = ["MAP_TRAINING_SOURCE_SHA", "MAP_TRAINING_MODAL_IMAGE_ID",
  "MAP_TRAINING_IMAGE_DIGEST", "MAP_TRAINING_HOURLY_MICROUSD", "MAP_TRAINING_QUOTE_EXPIRES_AT",
  "MAP_TRAINING_RUNTIME_SECONDS", "MAP_TRAINING_MONTHLY_MICROUSD", "MAP_TRAINING_ADMISSION_ENABLED"];
const mapTrainingConfigSources = modulesReadingBindingsOutside(mapTrainingConfigBoundary,
  mapTrainingConfigBindings);
assert.deepEqual(mapTrainingConfigSources, [],
  "MAP training source, image, quote and runtime settings may only be read by map_training_configuration.js");

const trainingSecurityConfigBoundary = join(workerRoot, "training_security_configuration.js");
const trainingSecurityConfigSources = modulesReadingBindingsOutside(trainingSecurityConfigBoundary,
  ["MAP_TRAINING_CONTROL_PLANE_SHA"]);
assert.deepEqual(trainingSecurityConfigSources, [],
  "The shared training authorization identity may only be read by training_security_configuration.js");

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

const visiting = new Set();
const visited = new Set();
function visit(file, chain = []) {
  if (visiting.has(file)) {
    const cycle = [...chain, file].map((item) => item.slice(workerRoot.length + 1)).join(" -> ");
    assert.fail(`Worker module cycle: ${cycle}`);
  }
  if (visited.has(file)) return;
  visiting.add(file);
  for (const dependency of graph.get(file) || []) visit(dependency, [...chain, file]);
  visiting.delete(file);
  visited.add(file);
}

for (const file of workerFiles) visit(file);
console.log(`Worker architecture is acyclic across ${workerFiles.length} runtime modules.`);
