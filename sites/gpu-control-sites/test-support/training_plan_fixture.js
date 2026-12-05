import { createMigratedSitesDatabase } from "./migrated_sites_database.js";

/** Build one migration-backed owner-training plan and its SQLite D1 binding. */
export function createTrainingPlanFixture({ runId, owner = "owner", fingerprint, plan,
  expiresAt, dispatchClaimedAt = 1, cleanupConfirmedAt = null, providerResult = null }) {
  const { sqlite, DB, close } = createMigratedSitesDatabase();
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
  return { sqlite, DB, close };
}
