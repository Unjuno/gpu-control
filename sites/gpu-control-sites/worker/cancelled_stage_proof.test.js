import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { createHmac } from "node:crypto";
import test from "node:test";
import { canonicalJson } from "./canonical_json.js";
import { recordCancelledStageAdmission } from "./cancelled_stage_proof.js";

test("only fresh signed owner-bound evidence for the reviewed cancelled run is recorded", async () => {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE training_plans(owner_id TEXT,id TEXT,fingerprint TEXT,plan_json TEXT,dispatch_claimed_at INTEGER,
    cancel_requested_at INTEGER,dispatch_rejection TEXT,cleanup_confirmed_at INTEGER,provider_result_json TEXT);
    CREATE TABLE training_cancelled_stage_admissions(owner_id TEXT,run_id TEXT,fingerprint TEXT,observed_at INTEGER,
    recorded_at INTEGER,attestation_json TEXT,PRIMARY KEY(owner_id,run_id,fingerprint));`);
  const run = "a99f535884854069b39b332e32290c0b", fp="4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4", now=1796909000;
  db.prepare("INSERT INTO training_plans VALUES(?,?,?,?,?,?,?,?,?)").run("owner",run,fp,'{"execution_kind":"owner_selected_python"}',now-300,now-10,null,null,null);
  const DB = {prepare(sql){return {bind(...args){return {run: async()=>({meta:{changes:Number(db.prepare(sql).run(...args).changes)}})};}};}};
  const key=Buffer.alloc(32,7), env={DB,PROVIDER_ADAPTER_KEY_ID:"key1",PROVIDER_ADAPTER_HMAC_KEY_B64:key.toString("base64")};
  const payload={kind:"cancelled_stage_no_gpu_v1",owner:"owner",run_id:run,plan_fingerprint:fp,observed_at:now,
    legacy_adapter_sha:"cdfb08a5307449335a77a40ab79f6e1a11946cbe"};
  const sign=(p)=>({key_id:"key1",payload:p,signature:createHmac("sha256",key).update("gpu-control-cancelled-stage-v1\0"+canonicalJson(p)).digest("hex")});
  assert.equal(sign(payload).signature, "0daca5d7960757f934365f18b74f796e00f11f5701c84273fcfa26fc2e4ecf6f");
  assert.equal(await recordCancelledStageAdmission(env,"other",run,fp,sign(payload),now),false);
  assert.equal(await recordCancelledStageAdmission(env,"owner",run,fp,{...sign(payload),signature:"a".repeat(64)},now),false);
  assert.equal(await recordCancelledStageAdmission(env,"owner",run,fp,sign({...payload,observed_at:now-31}),now),false);
  assert.equal(await recordCancelledStageAdmission(env,"owner",run,fp,sign(payload),now),true);
  const row=db.prepare("SELECT * FROM training_cancelled_stage_admissions").get();
  assert.equal(row.run_id,run); assert.equal(row.recorded_at,now);
  assert.equal(JSON.parse(row.attestation_json).signature, sign(payload).signature);
  assert.equal(await recordCancelledStageAdmission(env,"owner",run,fp,sign(payload),now),false);
  db.close();
});
