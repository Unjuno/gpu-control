import { sha256Hex } from "./sha256.js";

export async function loadApprovedTrainingPlan(db, owner, runId, fingerprint) {
  const row = await db.prepare(`SELECT plan_json, fingerprint, dispatch_claimed_at
    FROM training_plans WHERE owner_id=? AND id=?`).bind(owner, runId).first();
  if (!row || row.fingerprint !== fingerprint || row.dispatch_claimed_at === null) {
    throw new Error("RUN_NOT_FOUND");
  }
  if (typeof row.plan_json !== "string" || new TextEncoder().encode(row.plan_json).length > 65536)
    throw new Error("TRAINING_PLAN_INVALID");
  let plan;
  try { plan = JSON.parse(row.plan_json); } catch { throw new Error("TRAINING_PLAN_INVALID"); }
  if (!plan || typeof plan !== "object" || Array.isArray(plan)) throw new Error("TRAINING_PLAN_INVALID");
  // Provider and execution-kind routing both come from this plan. Verify
  // its owner-bound identity before trusting either field.
  if (await sha256Hex(JSON.stringify([owner,row.plan_json])) !== fingerprint)
    throw new Error("TRAINING_PLAN_INVALID");
  return { ...plan, run_id: runId };
}
