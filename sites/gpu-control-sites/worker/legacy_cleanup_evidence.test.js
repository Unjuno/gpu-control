import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import { recordLegacyCleanupEvidence } from "./training_plan_state.js";

test("legacy cleanup evidence is owner and reviewed-run bound and fails closed", async () => {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE training_plans(owner_id TEXT,id TEXT,fingerprint TEXT,dispatch_claimed_at INTEGER,cleanup_confirmed_at INTEGER,provider_result_json TEXT);
    CREATE TABLE legacy_map_cleanup_evidence(owner_id TEXT,run_id TEXT,fingerprint TEXT,observed_at INTEGER,evidence_json TEXT,PRIMARY KEY(owner_id,run_id,fingerprint,observed_at));`);
  const run = "5231ede08ac24a60abe0cc09f36a05fa", fp = "3f2c1f2685b36f42d6876fd54529614e6414d3e9c5336d57066eea1bf30c8f4b", now = 1796900000;
  db.prepare("INSERT INTO training_plans VALUES (?,?,?,?,?,?)").run("owner", run, fp, 1, null, '{"state":"failed"}');
  const D1 = { prepare(sql) { return { bind(...args) { return { run: async () => ({ meta: { changes: Number(db.prepare(sql).run(...args).changes) } }) }; } }; } };
  const proof = { kind: "legacy_map_terminal_idle_v1", observed_at: now,
    app_id: "ap-51xbjlrZ5sK3IcfLp2kGVl", function_id: "fu-8YPXrdr9QSf7UBK4859fxd", call_id_sha256: "95440cc402327e2de5d50ca8cd56665282d5a09fd5e8fbb50fc17f5f259cb677",
    backlog: 0, runners: 0, running_inputs: 0, app_containers: 0, historical_versions: "unavailable" };
  for (const [owner, id, evidence, time] of [
    ["other", run, proof, now], ["owner", "a".repeat(32), proof, now],
    ["owner", run, { ...proof, runners: 1 }, now], ["owner", run, proof, now + 31],
    ["owner", run, { ...proof, call_id_sha256: "a".repeat(64) }, now],
  ]) assert.equal(await recordLegacyCleanupEvidence(D1, owner, id, fp, evidence, time), false);
  assert.equal(await recordLegacyCleanupEvidence(D1, "owner", run, fp, proof, now), true);
  assert.equal(db.prepare("SELECT count(*) AS n FROM legacy_map_cleanup_evidence").get().n, 1);
  db.close();
});
