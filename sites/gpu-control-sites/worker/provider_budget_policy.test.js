import assert from "node:assert/strict";
import test from "node:test";

import { assessModalTrainingBudget, prepareModalComputeBudgetReservation,
  readProviderBudgetPolicy, releaseCancelledRunpodReservation, reserveProviderBudget } from "./provider_budget_policy.js";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";

const imageDigest = `sha256:${"a".repeat(64)}`;

function insertPlan(sqlite, id, owner = "owner") {
  sqlite.prepare(`INSERT INTO plans
    (id,owner_id,idempotency_key,fingerprint,workload,repository,source_sha,image_digest,parameters_json,
     runtime_seconds,max_cost_usd,state,created_at,expires_at,provider)
    VALUES (?,?,?,?,?,?,?,?,?,1,'0.00','prepared',1,61,'runpod_gpu')`)
    .run(id, owner, `fixture-${id}`, "b".repeat(64), "orbitune-runpod-training-canary-v1",
      "Unjuno/orbitune", "c".repeat(40), imageDigest, "{}");
}

function insertRun(sqlite, { id, owner, state, cleanupState = "pending", failureCode = null }) {
  insertPlan(sqlite, id, owner);
  sqlite.prepare(`INSERT INTO runs
    (id,owner_id,plan_id,state,cleanup_state,failure_code,created_at,updated_at)
    VALUES (?,?,?,?,?,?,1,1)`).run(id, owner, id, state, cleanupState, failureCode);
}

function database({ modalMonthly = 30_000_000, modalPerRun = 1_000_000,
  runpodMonthly = null, runpodPerRun = 1_000_000, modalReserved = 0, freePolicies } = {}) {
  const result = (value) => ({ first: async () => value, all: async () => ({ results: value }), bind() { return this; } });
  return { prepare(sql) {
    if (sql.includes("FROM provider_budget_policies")) return result({
      provider: "runpod_gpu", monthly_limit_microusd: runpodMonthly, per_run_limit_microusd: runpodPerRun,
    });
    if (sql.includes("FROM modal_compute_budget_policy")) return result({
      monthly_limit_microusd: modalMonthly, per_run_limit_microusd: modalPerRun,
    });
    if (sql.includes("FROM modal_compute_budget_reservations")) return result({ monthly_reserved_microusd: modalReserved });
    if (sql.includes("FROM modal_gpu_admission_policy")) return result({
      admission_enabled: 1,
    });
    if (sql.includes("FROM provider_free_policies")) return result(freePolicies || [
      { provider: "kaggle", max_cost_microusd: 0, paid_fallback_allowed: 0 },
      { provider: "huggingface_space", max_cost_microusd: 0, paid_fallback_allowed: 0 },
    ]);
    throw new Error("unexpected query");
  } };
}

test("capability budget terms come from the same provider-specific D1 policies used by reservation", async () => {
  const db = database();
  const prepare = db.prepare.bind(db);
  db.prepare = (sql) => {
    assert.doesNotMatch(sql, /modal_gpu_admission_policy/,
      "budget projection must not read the independent GPU workload admission gate");
    return prepare(sql);
  };
  const result = await readProviderBudgetPolicy(db);
  assert.equal(result.state, "ready");
  assert.deepEqual(result.provider_budgets, [
    { provider: "modal", policy_available: true, scope: "modal_compute_shared_across_routes",
      monthly_limit_usd: "30.00", per_run_limit_usd: "1.00", monthly_limit_microusd: 30_000_000,
      per_run_limit_microusd: 1_000_000, monthly_reserved_microusd: 0, monthly_reserved_usd: "0.00",
      monthly_remaining_microusd: 30_000_000, monthly_remaining_usd: "30.00",
      routes: ["modal_cpu", "modal_gpu"] },
    { provider: "runpod_gpu", policy_available: true, scope: "provider_reservation",
      monthly_limit_usd: null, per_run_limit_usd: "1.00", monthly_limit_microusd: null,
      per_run_limit_microusd: 1_000_000 },
    { provider: "kaggle", policy_available: true, scope: "registered_free_workload_policy", monthly_limit_usd: "0.00",
      per_run_limit_usd: "0.00", paid_fallback_allowed: false },
    { provider: "huggingface_space", policy_available: true, scope: "registered_free_workload_policy", monthly_limit_usd: "0.00",
      per_run_limit_usd: "0.00", paid_fallback_allowed: false },
  ]);
});

test("missing or contradictory policy fails closed without guessed dollar amounts", async () => {
  for (const freePolicies of [
    [
      { provider: "kaggle", max_cost_microusd: 0, paid_fallback_allowed: 1 },
      { provider: "huggingface_space", max_cost_microusd: 0, paid_fallback_allowed: 0 },
    ],
    [
      { provider: "kaggle", max_cost_microusd: 1, paid_fallback_allowed: 0 },
      { provider: "huggingface_space", max_cost_microusd: 0, paid_fallback_allowed: 0 },
    ],
  ]) {
    const result = await readProviderBudgetPolicy(database({ freePolicies }));
    assert.equal(result.state, "unavailable");
    assert.ok(result.provider_budgets.every((policy) => !Object.hasOwn(policy, "monthly_limit_usd") &&
      policy.blocker === "PROVIDER_BUDGET_POLICY_UNAVAILABLE"));
  }
});

test("paid D1 policy must match the catalog-owned monthly, per-run, and unlimited-monthly ceilings", async () => {
  for (const options of [
    { modalMonthly: 29_000_000 },
    { modalPerRun: 900_000 },
    { runpodMonthly: 1_000_000 },
    { runpodPerRun: 900_000 },
  ]) {
    const result = await readProviderBudgetPolicy(database(options));
    assert.equal(result.state, "unavailable", JSON.stringify(options));
    assert.ok(result.provider_budgets.every((policy) => policy.blocker === "PROVIDER_BUDGET_POLICY_UNAVAILABLE"));
  }
});

test("provider budget reservation enforces its per-run policy and exact retry binding", async (t) => {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
  t.after(close);
  for (const id of ["a", "b", "c"].map((char) => char.repeat(32))) insertPlan(sqlite, id);
  const reservation = { runId: "a".repeat(32), provider: "runpod_gpu",
    requestedMicrousd: 1_000_000, now: 1_798_000_000 };
  assert.equal(await reserveProviderBudget({ DB }, reservation), true);
  assert.equal(await reserveProviderBudget({ DB }, reservation), true,
    "an exact retry observes the existing reservation");
  assert.equal(await reserveProviderBudget({ DB }, { ...reservation, requestedMicrousd: 900_000 }), false,
    "the same run cannot silently change its reserved amount");
  assert.equal(await reserveProviderBudget({ DB }, { ...reservation,
    runId: "b".repeat(32), requestedMicrousd: 1_000_001 }), false,
    "a new run cannot exceed the provider per-run policy");
  assert.equal(await reserveProviderBudget({ DB }, { ...reservation,
    runId: "c".repeat(32), provider: "unknown" }), false,
    "a provider without a policy cannot reserve budget");
});

test("only an owner-bound terminal pre-submit cancellation releases its RunPod reservation", async (t) => {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
  t.after(close);
  const runRows = [
    { id: "1".repeat(32), owner: "owner-a", state: "cancelled", cleanupState: "confirmed",
      failureCode: "caller_cancelled_before_start" },
    { id: "2".repeat(32), owner: "owner-b", state: "cancelled", cleanupState: "confirmed",
      failureCode: "caller_cancelled_before_start" },
    { id: "3".repeat(32), owner: "owner-a", state: "running" },
    { id: "4".repeat(32), owner: "owner-a", state: "cancelled", cleanupState: "confirmed",
      failureCode: "caller_cancelled_before_start" },
  ];
  for (const run of runRows) {
    insertRun(sqlite, run);
    sqlite.prepare(`INSERT INTO provider_budget_reservations
      (run_id,provider,period_key,reserved_microusd,created_at)
      VALUES (?,'runpod_gpu','2026-11',1000000,1)`).run(run.id);
  }
  sqlite.prepare("UPDATE plans SET provider='modal_cpu' WHERE id=?").run(runRows[3].id);

  const ownerRunId = runRows[0].id;
  const otherRunId = runRows[1].id;
  const activeRunId = runRows[2].id;
  const result = await releaseCancelledRunpodReservation(DB, { runId: ownerRunId, ownerId: "owner-a" });
  assert.equal(result.meta.changes, 1);
  assert.equal(sqlite.prepare("SELECT count(*) AS n FROM provider_budget_reservations WHERE run_id=?").get(ownerRunId).n, 0);
  assert.equal(sqlite.prepare("SELECT count(*) AS n FROM provider_budget_reservations WHERE run_id=?").get(otherRunId).n, 1);
  assert.equal(sqlite.prepare("SELECT count(*) AS n FROM provider_budget_reservations WHERE run_id=?").get(activeRunId).n, 1);
  assert.equal(sqlite.prepare("SELECT count(*) AS n FROM provider_budget_reservations WHERE run_id=?").get(runRows[3].id).n, 1,
    "a RunPod-labelled reservation attached to another provider's plan is not released");
});

test("Modal compute policy must match the bounded monthly and per-run limits", async () => {
  const result = await readProviderBudgetPolicy(database({ modalMonthly: 0 }));
  assert.equal(result.state, "unavailable");
  assert.ok(result.provider_budgets.every((policy) => !Object.hasOwn(policy, "per_run_limit_usd")));
});

test("Modal capabilities expose reserved and remaining Sites budget without calling it billed usage", async () => {
  const result = await readProviderBudgetPolicy(database({ modalReserved: 29_990_000 }));
  const modal = result.provider_budgets.find((item) => item.provider === "modal");
  assert.equal(modal.monthly_reserved_microusd, 29_990_000);
  assert.equal(modal.monthly_reserved_usd, "29.99");
  assert.equal(modal.monthly_remaining_microusd, 10_000);
  assert.equal(modal.monthly_remaining_usd, "0.01");
});

test("Modal training budget assessment owns ceilings and remaining reservations only", async () => {
  const policy = await readProviderBudgetPolicy(database({ modalReserved: 29_500_000 }));
  const common = { maxCostMicrousd: 600_000, monthlyLimitMicrousd: 10_000_000,
    monthlyMaximumMicrousd: 20_000_000 };
  const capability = assessModalTrainingBudget(policy, common);
  assert.equal(capability.ready, true);
  assert.equal(capability.monthlyRemainingPositive, true);
  assert.equal(capability.remainingSatisfied, true);
  assert.equal(assessModalTrainingBudget(policy, { ...common }).ready, true);
  assert.equal(assessModalTrainingBudget(policy, { ...common,
    requireRemaining: true }).blocker, "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY",
  "status blocks when the full exact run ceiling no longer fits the remaining Sites reservation");
  assert.equal(assessModalTrainingBudget(policy, { ...common, monthlyLimitMicrousd: 20_000_001,
    monthlyMaximumMicrousd: 20_000_000 }).blocker, "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY");
  assert.equal(assessModalTrainingBudget(policy, { ...common, maxCostMicrousd: 1_000_001 }).blocker,
    "TRAINING_BUDGET_EXCEEDS_MODAL_PROVIDER_POLICY");
});

test("Modal CPU, fixed GPU, and training share one atomic monthly reservation ledger", async (t) => {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
  t.after(close);
  const seedReservation = sqlite.prepare(`INSERT INTO modal_compute_budget_reservations
    (run_id,source,plan_fingerprint,period_key,reserved_microusd,created_at)
    VALUES (?,'modal_cpu',?,'2026-11',1000000,1)`);
  for (let index = 0; index < 29; index++) {
    const seedId = (0xa0 + index).toString(16);
    seedReservation.run(seedId.padStart(32, "0"), seedId.padStart(64, "0"));
  }
  const reserve = async (id, source, amount, month = "2026-11") => {
    const reservation = { runId: id.toString(16).padStart(32, "0"), source,
      fingerprint: id.toString(16).padStart(64, "0"), periodKey: month,
      requestedMicrousd: amount, now: 1_798_000_000 };
    const inserted = await prepareModalComputeBudgetReservation(DB, reservation).run();
    const existing = await DB.prepare(`SELECT source, plan_fingerprint, period_key, reserved_microusd
        FROM modal_compute_budget_reservations WHERE run_id=?`).bind(reservation.runId).first();
    return inserted.meta.changes === 1 || (existing?.source === source &&
      existing.plan_fingerprint === reservation.fingerprint && existing.period_key === month &&
      existing.reserved_microusd === amount);
  };
  assert.equal(await reserve(1, "modal_cpu", 750_000), true);
  assert.equal(await reserve(2, "map_training", 250_000), true);
  assert.equal(await reserve(1, "modal_cpu", 750_000), true, "exact retries are idempotent");
  assert.equal(await reserve(1, "modal_gpu_canary", 750_000), false,
    "a run ID cannot be reused for a different Modal workload");
  assert.equal(await reserve(3, "modal_gpu_canary", 10_000), false,
    "the fixed GPU route cannot bypass CPU and training reservations");
  assert.equal(await reserve(4, "owner_selected_training", 10_000), false,
    "a route cannot exceed the remaining account reservation budget");
  assert.equal(await reserve(5, "owner_selected_training", 1_000_001), false,
    "a single run cannot exceed its provider ceiling");
  assert.equal(sqlite.prepare("SELECT SUM(reserved_microusd) AS total FROM modal_compute_budget_reservations")
    .get().total, 30_000_000);
});
