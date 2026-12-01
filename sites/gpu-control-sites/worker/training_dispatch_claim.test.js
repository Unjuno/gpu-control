import assert from "node:assert/strict";
import test from "node:test";
import { createTrainingPlanFixture } from "../test-support/training_plan_fixture.js";
import { persistTrainingDispatchRejection } from "./training_dispatch_claim.js";

function seedReservation(sqlite, { runId, fingerprint, source = "map_training" }) {
  sqlite.prepare(`INSERT INTO modal_compute_budget_reservations
    (run_id,source,plan_fingerprint,period_key,reserved_microusd,created_at)
    VALUES (?,?,?,'2026-12',1000000,1)`).run(runId, source, fingerprint);
}

test("definite pre-allocation rejection and unused Modal reservation release are atomic and idempotent", async () => {
  const runId = "a".repeat(32);
  const fingerprint = "b".repeat(64);
  const { sqlite, DB, close } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: 1000, dispatchClaimedAt: 2 });
  try {
    seedReservation(sqlite, { runId, fingerprint });

    await persistTrainingDispatchRejection(DB, { owner: "owner", runId, fingerprint,
      reason: "TRAINING_ADMISSION_DISABLED", source: "map_training" });
    await persistTrainingDispatchRejection(DB, { owner: "owner", runId, fingerprint,
      reason: "TRAINING_ADMISSION_DISABLED", source: "map_training" });

    assert.equal(sqlite.prepare("SELECT dispatch_rejection FROM training_plans WHERE id=?")
      .get(runId).dispatch_rejection, "TRAINING_ADMISSION_DISABLED");
    assert.equal(sqlite.prepare("SELECT COUNT(*) AS count FROM modal_compute_budget_reservations WHERE run_id=?")
      .get(runId).count, 0);
  } finally { close(); }
});

test("rejection cannot release a reservation belonging to another fingerprint", async () => {
  const runId = "c".repeat(32);
  const fingerprint = "d".repeat(64);
  const { sqlite, DB, close } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "owner_selected_python" }, expiresAt: 1000, dispatchClaimedAt: 2 });
  try {
    seedReservation(sqlite, { runId, fingerprint, source: "owner_selected_training" });
    await persistTrainingDispatchRejection(DB, { owner: "owner", runId, fingerprint: "e".repeat(64),
      reason: "TRAINING_AUTHORIZATION_EXPIRED", source: "owner_selected_training" });

    assert.equal(sqlite.prepare("SELECT dispatch_rejection FROM training_plans WHERE id=?")
      .get(runId).dispatch_rejection, null);
    assert.equal(sqlite.prepare("SELECT COUNT(*) AS count FROM modal_compute_budget_reservations WHERE run_id=?")
      .get(runId).count, 1);
  } finally { close(); }
});

test("a stale rejection cannot replace an observed provider run or release its reservation", async () => {
  const runId = "e".repeat(32);
  const fingerprint = "f".repeat(64);
  const { sqlite, DB, close } = createTrainingPlanFixture({ runId, fingerprint,
    plan: { execution_kind: "map_training" }, expiresAt: 1000, dispatchClaimedAt: 2 });
  try {
    seedReservation(sqlite, { runId, fingerprint });
    sqlite.prepare("UPDATE training_plans SET provider_observation_json=? WHERE id=?")
      .run(JSON.stringify({ state: "running" }), runId);

    await persistTrainingDispatchRejection(DB, { owner: "owner", runId, fingerprint,
      reason: "TRAINING_ADMISSION_DISABLED", source: "map_training" });

    assert.equal(sqlite.prepare("SELECT dispatch_rejection FROM training_plans WHERE id=?")
      .get(runId).dispatch_rejection, null);
    assert.equal(sqlite.prepare("SELECT COUNT(*) AS count FROM modal_compute_budget_reservations WHERE run_id=?")
      .get(runId).count, 1);
  } finally { close(); }
});

test("rejection persistence accepts only known no-allocation outcomes", async () => {
  await assert.rejects(() => persistTrainingDispatchRejection({}, {
    owner: "owner", runId: "f".repeat(32), fingerprint: "a".repeat(64),
    reason: "PROVIDER_FAILED", source: "map_training",
  }), { message: "invalid_training_dispatch_rejection" });
});
