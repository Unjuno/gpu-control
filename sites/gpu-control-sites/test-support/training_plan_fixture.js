import { DatabaseSync } from "node:sqlite";
import { applySitesMigrations } from "./apply_sites_migrations.js";

/** Build one migration-backed owner-training plan and its SQLite D1 binding. */
export function createTrainingPlanFixture({ runId, owner = "owner", fingerprint, plan,
  expiresAt, dispatchClaimedAt = 1, cleanupConfirmedAt = null, providerResult = null }) {
  const sqlite = new DatabaseSync(":memory:");
  applySitesMigrations(sqlite);
  const registrationId = `registration-${runId.slice(0, 12)}`;
  sqlite.prepare(`INSERT INTO training_registrations
    (id,owner_id,repository,source_sha,created_at) VALUES (?,?,?, ?,1)`)
    .run(registrationId, owner, "owner/project", "c".repeat(40));
  sqlite.prepare(`INSERT INTO training_plans
    (id,owner_id,registration_id,idempotency_key,fingerprint,plan_json,created_at,expires_at,
     dispatch_claimed_at,cleanup_confirmed_at,provider_result_json)
    VALUES (?,?,?,?,?,?,1,?,?,?,?)`)
    .run(runId, owner, registrationId, `fixture-${runId}`, fingerprint, JSON.stringify(plan), expiresAt,
      dispatchClaimedAt, cleanupConfirmedAt,
      providerResult === null ? null : JSON.stringify(providerResult));
  const DB = { prepare(sql) { return { bind(...values) {
    const statement = sqlite.prepare(sql);
    return { first: async () => statement.get(...values),
      run: async () => {
        const result = statement.run(...values);
        return { meta: { changes: Number(result.changes) } };
      } };
  } }; } };
  return { sqlite, DB };
}
