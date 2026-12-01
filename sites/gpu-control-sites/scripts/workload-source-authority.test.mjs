import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { PROVIDERS } from "../worker/provider_catalog.js";
import { WORKLOADS } from "../worker/workload_registry.js";
import { isNamespaceName } from "../worker/namespace_name.js";

const sourceRegistry = JSON.parse(await readFile(
  new URL("../workloads/registry.json", import.meta.url), "utf8",
));

test("Orbitune source identity is normalized from one registry entry", () => {
  assert.equal(sourceRegistry.schema_version, 2);
  const source = sourceRegistry.sources.orbitune;
  assert.deepEqual(Object.keys(source).sort(), ["commit_sha", "repository"]);
  assert.ok(isNamespaceName(source.repository));
  assert.match(source.commit_sha, /^[0-9a-f]{40}$/);

  for (const key of ["kaggle_training", "huggingface_evaluation"]) {
    const definition = sourceRegistry.workloads[key];
    const contract = WORKLOADS[key];
    assert.equal(definition.source_id, "orbitune");
    assert.equal("repository" in definition, false);
    assert.equal("source_sha" in definition, false);
    assert.equal("source_id" in contract, false);
    assert.equal(contract.repository, source.repository);
    assert.equal(contract.source_sha, source.commit_sha);
    assert.equal(contract.adapter_manifest.source_repository, source.repository);
    assert.equal(contract.adapter_manifest.source_sha, source.commit_sha);
  }
});

test("Sites provider budget ceilings have one catalog authority and match the append-only migrations", async () => {
  const modal = PROVIDERS.modal.sites_budget_ceiling;
  const runpod = PROVIDERS.runpod_gpu.sites_budget_ceiling;
  assert.deepEqual(modal, { monthly_limit_microusd: 30_000_000, per_run_limit_microusd: 1_000_000 });
  assert.deepEqual(runpod, { monthly_limit_microusd: null, per_run_limit_microusd: 1_000_000 });

  const modalMigration = await readFile(new URL("../drizzle/0032_modal_compute_budget.sql", import.meta.url), "utf8");
  assert.match(modalMigration, new RegExp(`monthly_limit_microusd = ${modal.monthly_limit_microusd}`));
  assert.match(modalMigration, new RegExp(`per_run_limit_microusd = ${modal.per_run_limit_microusd}`));
  assert.match(modalMigration, new RegExp(`VALUES \\('workspace', ${modal.monthly_limit_microusd}, ${modal.per_run_limit_microusd}, 0\\)`));

  const runpodMigration = await readFile(new URL("../drizzle/0013_provider_budgets.sql", import.meta.url), "utf8");
  assert.match(runpodMigration, new RegExp(`\\('runpod_gpu', NULL, ${runpod.per_run_limit_microusd}, 0\\)`));

  const freeMigration = await readFile(new URL("../drizzle/0017_free_provider_policies.sql", import.meta.url), "utf8");
  assert.match(freeMigration, /max_cost_microusd INTEGER NOT NULL DEFAULT 0 CHECK \(max_cost_microusd = 0\)/);
  assert.match(freeMigration, /paid_fallback_allowed INTEGER NOT NULL DEFAULT 0 CHECK \(paid_fallback_allowed = 0\)/);
  for (const providerId of ["kaggle", "huggingface_space"]) {
    const provider = PROVIDERS[providerId];
    assert.equal(provider.paid_fallback_allowed, false);
    assert.deepEqual(provider.sites_budget_ceiling, { monthly_limit_microusd: 0, per_run_limit_microusd: 0 });
    assert.ok(freeMigration.includes(`('${providerId}', 0, 0, 0)`),
      `${providerId}: append-only migration seed must match the catalog`);
  }
});
