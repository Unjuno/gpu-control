import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { isNamespaceName } from "../worker/namespace_name.js";

const root = fileURLToPath(new URL("../", import.meta.url));
const registry = JSON.parse(readFileSync(`${root}/workloads/registry.json`, "utf8"));
const providerCatalog = JSON.parse(readFileSync(`${root}/workloads/provider-catalog.json`, "utf8"));
assert.equal(registry.schema_version, 2);
assert.ok(registry.sources && typeof registry.sources === "object");
for (const [sourceId, source] of Object.entries(registry.sources)) {
  assert.match(sourceId, /^[a-z][a-z0-9_]*$/);
  assert.ok(isNamespaceName(source.repository));
  assert.match(source.commit_sha, /^[0-9a-f]{40}$/);
}
const workloads = Object.fromEntries(Object.entries(registry.workloads).map(([key, workload]) => {
  if (workload.source_id === undefined) return [key, workload];
  const source = registry.sources[workload.source_id];
  assert.ok(source, `${workload.id}: unknown source ${workload.source_id}`);
  assert.equal(workload.repository, undefined, `${workload.id}: repository must come from its source`);
  assert.equal(workload.source_sha, undefined, `${workload.id}: source_sha must come from its source`);
  const manifest = workload.adapter_manifest;
  const { source_id: _sourceId, ...contract } = workload;
  if (manifest) {
    assert.equal(manifest.source_repository, undefined,
      `${workload.id}: adapter source repository must come from its source`);
    assert.equal(manifest.source_sha, undefined,
      `${workload.id}: adapter source SHA must come from its source`);
  }
  return [key, {
    ...contract,
    repository: source.repository,
    source_sha: source.commit_sha,
    ...(manifest ? { adapter_manifest: {
      ...manifest, source_repository: source.repository, source_sha: source.commit_sha,
    } } : {}),
  }];
}));
const referencedSourceIds = new Set(Object.values(registry.workloads)
  .map((workload) => workload.source_id).filter((sourceId) => sourceId !== undefined));
assert.deepEqual([...referencedSourceIds].sort(), Object.keys(registry.sources).sort(),
  "every canonical source must be referenced and every source reference must resolve");
assert.equal(providerCatalog.schema_version, 1);
assert.ok(providerCatalog.providers && typeof providerCatalog.providers === "object");
assert.ok(providerCatalog.routes && typeof providerCatalog.routes === "object");
for (const [providerId, provider] of Object.entries(providerCatalog.providers)) {
  assert.match(providerId, /^[a-z][a-z0-9_]*$/);
  assert.equal(provider.budget_provider === null || provider.budget_provider === providerId, true);
  assert.ok(["usage_billed", "included_quota"].includes(provider.billing_model));
  assert.equal(typeof provider.credit_eligible, "boolean");
  if (provider.budget_provider === null) assert.equal(provider.quota_limited, true);
  if (provider.billing_model === "included_quota") assert.equal(provider.paid_fallback_allowed, false);
  if (provider.billing_model === "usage_billed") {
    const ceiling = provider.sites_budget_ceiling;
    assert.ok(ceiling && Object.keys(ceiling).sort().join(",") ===
      "monthly_limit_microusd,per_run_limit_microusd", `${providerId}: missing Sites budget ceiling`);
    assert.ok(ceiling.monthly_limit_microusd === null ||
      Number.isSafeInteger(ceiling.monthly_limit_microusd) && ceiling.monthly_limit_microusd > 0,
    `${providerId}: invalid Sites monthly budget ceiling`);
    assert.ok(Number.isSafeInteger(ceiling.per_run_limit_microusd) && ceiling.per_run_limit_microusd > 0,
      `${providerId}: invalid Sites per-run budget ceiling`);
  } else {
    const ceiling = provider.sites_budget_ceiling;
    assert.ok(ceiling && Object.keys(ceiling).sort().join(",") ===
      "monthly_limit_microusd,per_run_limit_microusd", `${providerId}: missing included-quota cost ceiling`);
    assert.deepEqual(ceiling, { monthly_limit_microusd: 0, per_run_limit_microusd: 0 },
      `${providerId}: included-quota routes must reject monetary spend`);
    assert.equal(provider.paid_fallback_allowed, false,
      `${providerId}: included-quota routes cannot fall back to paid execution`);
  }
}
for (const [routeId, route] of Object.entries(providerCatalog.routes)) {
  assert.match(routeId, /^[a-z][a-z0-9_]*$/);
  assert.ok(providerCatalog.providers[route.provider], `${routeId}: unknown provider ${route.provider}`);
  assert.equal(typeof route.requires_gpu, "boolean");
  assert.equal(typeof route.adapter_hosted, "boolean");
  if (routeId === "runpod_gpu") assert.match(route.endpoint_id, /^[A-Za-z0-9_-]{4,128}$/,
    "RunPod route must pin one valid Serverless endpoint ID");
}
for (const workload of Object.values(workloads)) {
  const route = providerCatalog.routes[workload.provider];
  assert.ok(route, `${workload.id}: unknown provider route ${workload.provider}`);
  assert.equal(workload.requires_gpu, route.requires_gpu, `${workload.id}: GPU capability disagrees with ${workload.provider}`);
  assert.equal(Boolean(workload.adapter_manifest), route.adapter_hosted,
    `${workload.id}: adapter manifest requirement disagrees with ${workload.provider}`);
  if (workload.provider_resource_id !== undefined) {
    assert.match(workload.provider_resource_id, /^[A-Za-z0-9_-]{4,128}$/,
      `${workload.id}: invalid provider_resource_id`);
  }
}
assert.equal(Object.keys(workloads).length, 5);
const ids = Object.values(workloads).map((item) => item.id);
assert.equal(new Set(ids).size, ids.length, "workload ids must be unique");
const capabilityOrders = Object.values(workloads).map((item) => item.capability_order);
assert.ok(capabilityOrders.every((order) => Number.isSafeInteger(order) && order >= 0),
  "every workload needs a non-negative capability_order");
assert.equal(new Set(capabilityOrders).size, capabilityOrders.length,
  "workload capability_order values must be unique");
for (const workload of Object.values(workloads)) {
  assert.match(workload.id, /^[a-z0-9-]+$/);
  assert.ok(isNamespaceName(workload.repository));
  assert.match(workload.cost_ceiling_usd, /^(?:0|[0-9]+\.[0-9]{2})$/);
  assert.equal(typeof workload.requires_gpu, "boolean");
  if (workload.adapter_manifest) {
    assert.equal(workload.adapter_manifest.provider, workload.provider);
    assert.equal(workload.adapter_manifest.source_repository, workload.repository);
    assert.match(workload.adapter_manifest.source_sha, /^[0-9a-f]{40}$/);
    if (workload.adapter_manifest.image_digest) assert.match(workload.adapter_manifest.image_digest, /^sha256:[0-9a-f]{64}$/);
  }
  if (workload.source_revision) assert.match(workload.source_revision, /^[0-9a-f]{40}$/);
}

const compact = JSON.stringify(workloads);
const js = `// Generated from workloads/registry.json by scripts/generate_workload_registry.mjs.\nexport const WORKLOADS = Object.freeze(${compact});\nexport const WORKLOAD_IDS = Object.freeze(Object.values(WORKLOADS).map((item) => item.id));\n`;
const providerJs = `// Generated from workloads/provider-catalog.json by scripts/generate_workload_registry.mjs.\nexport const PROVIDER_CATALOG = Object.freeze(${JSON.stringify(providerCatalog)});\nexport const PROVIDERS = Object.freeze(Object.fromEntries(Object.entries(PROVIDER_CATALOG.providers).map(([id, provider]) => [id, Object.freeze({ id, ...provider })])));\nexport const PROVIDER_ROUTES = Object.freeze(Object.fromEntries(Object.entries(PROVIDER_CATALOG.routes).map(([id, route]) => [id, Object.freeze({ id, ...route })])));\nexport const PROVIDER_ROUTE_IDS = Object.freeze(Object.keys(PROVIDER_ROUTES));\nexport const PROVIDER_BUDGET_IDS = Object.freeze([...new Set(Object.values(PROVIDERS).map((provider) => provider.budget_provider).filter(Boolean))]);\nexport const FREE_PROVIDER_BUDGET_IDS = Object.freeze(Object.values(PROVIDERS).filter((provider) => provider.billing_model === "included_quota" && provider.budget_provider).map((provider) => provider.budget_provider));\n`;
const pyJsonLiteral = JSON.stringify(JSON.stringify(workloads));
const py = `# Generated from workloads/registry.json by scripts/generate_workload_registry.mjs.\nimport json\n\nWORKLOADS = json.loads(${pyJsonLiteral})\n` +
  Object.entries({
    WORKLOAD: "tiny_stories", RUNPOD_WORKLOAD: "runpod_canary", KAGGLE_WORKLOAD: "kaggle_training",
    HF_WORKLOAD: "huggingface_evaluation", MODAL_GPU_WORKLOAD: "modal_gpu_canary",
  }).map(([constant, name]) => `${constant} = WORKLOADS[${JSON.stringify(name)}]["id"]`).join("\n") +
  `\nORBITUNE_REPOSITORY = WORKLOADS["kaggle_training"]["repository"]\n` +
  `ORBITUNE_SOURCE_SHA = WORKLOADS["kaggle_training"]["source_sha"]\n`;
const pyProviderCatalogLiteral = JSON.stringify(JSON.stringify(providerCatalog));
const pyProviderCatalog = `# Generated from workloads/provider-catalog.json by scripts/generate_workload_registry.mjs.\nimport json\n\nPROVIDER_CATALOG = json.loads(${pyProviderCatalogLiteral})\n` +
  `PROVIDERS = {key: {"id": key, **value} for key, value in PROVIDER_CATALOG["providers"].items()}\n` +
  `PROVIDER_ROUTES = {key: {"id": key, **value} for key, value in PROVIDER_CATALOG["routes"].items()}\n`;

const outputs = [
  [`${root}/worker/workload_registry.js`, js],
  [`${root}/worker/provider_catalog.js`, providerJs],
  [`${root}/modal/workload_registry.py`, py],
  [`${root}/modal/provider_catalog.py`, pyProviderCatalog],
];
const check = process.argv.includes("--check");
let stale = false;
for (const [path, content] of outputs) {
  let current = "";
  try { current = readFileSync(path, "utf8"); } catch {}
  if (current !== content) {
    stale = true;
    if (!check) writeFileSync(path, content);
  }
}
if (check && stale) {
  console.error("Generated workload registry is stale. Run npm run generate:registry.");
  process.exitCode = 1;
} else if (!check) console.log("Generated Worker and Modal workload registry modules.");
