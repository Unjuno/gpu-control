import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker from "../worker/index.js";
import { callMcpTool } from "./mcp_tools_call.js";

const IMAGE_DIGEST = `sha256:${"a".repeat(64)}`;
const SOURCE_SHA = "b".repeat(40);

const MIGRATIONS = [
  "0022_training_registrations.sql",
  "0023_training_plans.sql",
  "0024_training_plan_cancellation.sql",
  "0025_training_submission_claim.sql",
  "0026_training_authorizations.sql",
  "0027_training_dispatch_rejection.sql",
  "0028_training_execution_specs.sql",
  "0029_training_authorization_evidence.sql",
  "0030_github_app_connections.sql",
  "0033_github_installation_user_authorization.sql",
  "0035_github_owner_identity.sql",
  "0041_github_user_repository_scope.sql",
  "0042_github_live_user_authorization.sql",
  "0031_training_cleanup_confirmation.sql",
  "0040_training_terminal_result.sql",
];

function seedSchema(db) {
  for (const migration of MIGRATIONS) {
    db.exec(readFileSync(new URL(`../drizzle/${migration}`, import.meta.url), "utf8"));
  }
  db.exec(`CREATE TABLE provider_budget_policies (
    provider TEXT PRIMARY KEY, monthly_limit_microusd INTEGER, per_run_limit_microusd INTEGER NOT NULL);
    INSERT INTO provider_budget_policies VALUES ('runpod_gpu', NULL, 1000000);
    CREATE TABLE provider_free_policies (
      provider TEXT PRIMARY KEY, max_cost_microusd INTEGER NOT NULL, paid_fallback_allowed INTEGER NOT NULL);
    INSERT INTO provider_free_policies VALUES ('kaggle', 0, 0), ('huggingface_space', 0, 0);
    CREATE TABLE modal_compute_budget_policy (
      scope TEXT PRIMARY KEY, monthly_limit_microusd INTEGER NOT NULL,
      per_run_limit_microusd INTEGER NOT NULL, updated_at INTEGER NOT NULL);
    INSERT INTO modal_compute_budget_policy VALUES ('workspace', 30000000, 1000000, 0);
    CREATE TABLE modal_compute_budget_reservations (
      run_id TEXT PRIMARY KEY, source TEXT NOT NULL, plan_fingerprint TEXT NOT NULL,
      period_key TEXT NOT NULL, reserved_microusd INTEGER NOT NULL, created_at INTEGER NOT NULL);
    CREATE TABLE modal_gpu_admission_policy (
      scope TEXT PRIMARY KEY, admission_enabled INTEGER NOT NULL, updated_at INTEGER NOT NULL);
    INSERT INTO modal_gpu_admission_policy VALUES ('workspace', 1, 0);`);
}

function d1Database(db) {
  return {
    prepare(sql) {
      const statement = db.prepare(sql);
      return {
        sql,
        first: async () => statement.get(),
        all: async () => ({ results: statement.all() }),
        bind: (...args) => ({
          sql,
          values: args,
          run: async () => statement.run(...args),
          first: async () => statement.get(...args),
          all: async () => ({ results: statement.all(...args) }),
        }),
      };
    },
    async batch(statements) {
      db.exec("BEGIN");
      try {
        const results = statements.map(({ sql, values }) => {
          const statement = db.prepare(sql);
          if (sql.includes("RETURNING")) {
            const rows = statement.all(...values);
            return { results: rows, meta: { changes: rows.length } };
          }
          const result = statement.run(...values);
          return { results: [], meta: { changes: Number(result.changes) } };
        });
        db.exec("COMMIT");
        return results;
      } catch (error) {
        db.exec("ROLLBACK");
        throw error;
      }
    },
  };
}

export function createTrainingRegistrationFixture() {
  const db = new DatabaseSync(":memory:");
  seedSchema(db);
  const env = {
    CPU_WORKLOAD_ADMISSION_ENABLED: "false",
    GPU_CONTROL_ALLOWED_USER_IDS: "test-owner",
    CPU_WORKLOAD_REPOSITORY: "Unjuno/gpu-control",
    CPU_WORKLOAD_SOURCE_SHA: SOURCE_SHA,
    CPU_WORKLOAD_IMAGE_DIGEST: IMAGE_DIGEST,
    MAP_TRAINING_CONTROL_PLANE_SHA: "e".repeat(40),
    MAP_TRAINING_MONTHLY_MICROUSD: "1000000",
    DB: d1Database(db),
  };
  const call = async (owner, name, args) => {
    const response = await callMcpTool(worker, env, owner, name, args);
    if (response.status === 403) return { error: "SITE_USER_NOT_AUTHORIZED" };
    return JSON.parse((await response.json()).result.content[0].text);
  };
  return { db, env, call, close: () => db.close(), sourceSha: SOURCE_SHA, imageDigest: IMAGE_DIGEST };
}
