import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";

import { attachRunLabels, persistRunLabel, validRunLabel } from "./experiment_run_context.js";

function d1(sqlite) {
  return { prepare(sql) {
    const statement = sqlite.prepare(sql);
    return { bind(...values) {
      return {
        async first() { return statement.get(...values); },
        async all() { return { results: statement.all(...values) }; },
        async run() { return { meta: { changes: Number(statement.run(...values).changes) } }; },
      };
    } };
  } };
}

function contextDb() {
  const sqlite = new DatabaseSync(":memory:");
  sqlite.exec(`CREATE TABLE experiment_run_context (
    owner_id TEXT NOT NULL, run_id TEXT NOT NULL, label TEXT NOT NULL, created_at INTEGER NOT NULL,
    PRIMARY KEY(owner_id, run_id)
  )`);
  return d1(sqlite);
}

test("run labels are short, display-safe strings", () => {
  assert.equal(validRunLabel("MAP-44M baseline"), true);
  assert.equal(validRunLabel("orbitune 比較 1"), true);
  assert.equal(validRunLabel("x".repeat(80)), true);
  assert.equal(validRunLabel("x".repeat(81)), false);
  assert.equal(validRunLabel(" leading space"), false);
  assert.equal(validRunLabel("newline\nlabel"), false);
  assert.equal(validRunLabel(""), false);
});

test("run label is immutable per owner/run and stays owner scoped", async () => {
  const db = contextDb();
  const runId = "a".repeat(32);
  assert.equal(await persistRunLabel(db, "owner-a", runId, "MAP-44M run 1", 100), "MAP-44M run 1");
  assert.equal(await persistRunLabel(db, "owner-a", runId, undefined, 101), "MAP-44M run 1");
  await assert.rejects(() => persistRunLabel(db, "owner-a", runId, "different label", 102), /RUN_LABEL_CONFLICT/);
  assert.equal(await persistRunLabel(db, "owner-b", runId, "other owner's run", 103), "other owner's run");

  const response = { status: "ok", machine_state: { run_id: runId, state: "running" } };
  const ownerA = await attachRunLabels(db, "owner-a", response, runId);
  const ownerB = await attachRunLabels(db, "owner-b", response, runId);
  assert.equal(ownerA.machine_state.run_label, "MAP-44M run 1");
  assert.equal(ownerB.machine_state.run_label, "other owner's run");
});

test("run labels are added to cross-provider lists without exposing other owners", async () => {
  const db = contextDb();
  const visibleRun = "b".repeat(32);
  const hiddenRun = "c".repeat(32);
  await persistRunLabel(db, "owner-a", visibleRun, "Kaggle compare");
  await persistRunLabel(db, "owner-b", hiddenRun, "private label");
  const response = { status: "ok", experiments: [
    { run_id: visibleRun, provider: "kaggle" }, { run_id: hiddenRun, provider: "modal" },
  ], runs: [{ run_id: visibleRun, state: "succeeded" }] };
  const labeled = await attachRunLabels(db, "owner-a", response);
  assert.equal(labeled.experiments[0].run_label, "Kaggle compare");
  assert.equal(labeled.experiments[1].run_label, undefined);
  assert.equal(labeled.runs[0].run_label, "Kaggle compare");
});

test("run labels attach to details nested in machine_state", async () => {
  const db = contextDb();
  const runId = "e".repeat(32);
  await persistRunLabel(db, "owner-a", runId, "Nested detail");
  const response = { status: "ok", machine_state: { run_id: runId, state: "running" } };
  const labeled = await attachRunLabels(db, "owner-a", response, runId);
  assert.equal(labeled.machine_state.run_label, "Nested detail");
});

test("older database versions keep unlabeled run reads available", async () => {
  const db = d1(new DatabaseSync(":memory:"));
  const response = { status: "ok", machine_state: { experiments: [{ run_id: "d".repeat(32) }] } };
  assert.equal(await attachRunLabels(db, "owner-a", response), response);
});

test("label lookup failures do not break run reads", async () => {
  const db = { prepare() { throw new Error("D1 temporarily unavailable"); } };
  const response = { status: "ok", experiments: [{ run_id: "f".repeat(32) }] };
  assert.equal(await attachRunLabels(db, "owner-a", response), response);
});
