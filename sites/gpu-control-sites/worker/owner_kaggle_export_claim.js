// The context comes from the owned, immutable saved run, never the MCP caller.
import { loadOwnerKagglePartialCheckpointContext } from './owner_kaggle_receipt.js';
import { canonicalJson } from './canonical_json.js';
import { sha256Hex } from './sha256.js';
import { utcMonthKey } from './provider_budget_policy.js';

const HEX32=/^[a-f0-9]{32}$/, HEX40=/^[a-f0-9]{40}$/, HEX64=/^[a-f0-9]{64}$/;
const REPO=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/;
// The fixed sender requests one CPU and 4 GiB for at most 300 seconds. The
// separately configured rate must cover that exact tuple, not the 1 GiB
// staging rate. Provider control-function fees remain outside this estimate.
const EXPORT_RUNTIME_SECONDS=300;

function exportConfiguration(env) {
  if (typeof env?.OWNER_KAGGLE_EXPORT_HF_REPO !== 'string' || !REPO.test(env.OWNER_KAGGLE_EXPORT_HF_REPO) ||
      typeof env?.OWNER_KAGGLE_EXPORT_MAX_MICROUSD !== 'string' || !/^[1-9][0-9]{0,6}$/.test(env.OWNER_KAGGLE_EXPORT_MAX_MICROUSD))
    throw new Error('EXPORT_CONFIGURATION_INVALID');
  const amount=Number(env.OWNER_KAGGLE_EXPORT_MAX_MICROUSD);
  if (!Number.isSafeInteger(amount) || amount > 1_000_000) throw new Error('EXPORT_CONFIGURATION_INVALID');
  return {amount,repo:env.OWNER_KAGGLE_EXPORT_HF_REPO};
}

function exportQuoteCoversReservation(env, amount, now) {
  // A distinct key prevents an old 2 GiB quote from silently authorizing
  // the larger sender after a deployment changes its resource tuple.
  const rate=env?.OWNER_KAGGLE_EXPORT_4G_HOURLY_MICROUSD;
  const expiry=env?.OWNER_KAGGLE_EXPORT_QUOTE_EXPIRES_AT;
  if (typeof rate!=='string' || !/^[1-9][0-9]{0,9}$/.test(rate) ||
      typeof expiry!=='string' || !/^[1-9][0-9]{0,10}$/.test(expiry)) return false;
  const hourly=Number(rate), until=Number(expiry);
  return Number.isSafeInteger(hourly) && hourly<=1_000_000_000 && Number.isSafeInteger(until) &&
    until>now && until<=now+30*86400 && Math.ceil(hourly*EXPORT_RUNTIME_SECONDS/3600)<=amount;
}

/** Reserve once against the shared Modal compute ledger; no provider call. */
export async function claimOwnerKaggleCheckpointExport(env, owner, runId) {
  if (typeof owner !== 'string' || !owner || owner.length > 256 || !HEX32.test(runId || '') ||
      typeof env?.DB?.batch !== 'function') throw new Error('EXPORT_CONFIGURATION_INVALID');
  const {amount,repo}=exportConfiguration(env);
  const now=Math.floor(Date.now()/1000), period=utcMonthKey(now);
  const context=await loadOwnerKagglePartialCheckpointContext(env.DB,owner,runId,now);
  const d=context.descriptor, fingerprint=context.fingerprint, source=context.commit;
  if (context.owner !== owner || context.run_id !== runId || !HEX64.test(fingerprint || '') || !HEX40.test(source || '') ||
      !d || d.filename !== 'checkpoint.pt' || !HEX64.test(d.sha256 || '') ||
      !Number.isSafeInteger(d.size_bytes) || d.size_bytes<1 || d.size_bytes>1024**3) throw new Error('EXPORT_BINDING_INVALID');
  const binding=await sha256Hex(canonicalJson(['kaggle-checkpoint-export-v1',owner,runId,fingerprint,source,repo,d.sha256,d.size_bytes]));
  const reservation=(await sha256Hex(canonicalJson(['kaggle-checkpoint-export-reservation-v1',owner,runId,fingerprint]))).slice(0,32);
  if (reservation===runId) throw new Error('EXPORT_BINDING_INVALID');
  const existing=await env.DB.prepare(`SELECT * FROM owner_kaggle_checkpoint_exports WHERE plan_id=? AND owner_id=?`)
    .bind(runId,owner).first();
  // Existing in-flight work must remain observable after its quote expires;
  // only a new or not-yet-sent export requires a current covering quote.
  if (existing && existing.state!=='claimed') return validateAndRoll(env.DB,existing,{runId,owner,fingerprint,binding,source,repo,d,reservation,period,amount});
  if (!exportQuoteCoversReservation(env,amount,now)) return {state:'blocked',reason:'EXPORT_QUOTE_UNAVAILABLE'};
  if (existing) return validateAndRoll(env.DB,existing,{runId,owner,fingerprint,binding,source,repo,d,reservation,period,amount});
  // Both statements execute in a D1 batch transaction. The run's original
  // reservation plus this export must fit the per-run ceiling; all export
  // reservations also enter the existing shared monthly ledger.
  const active=`p.id=? AND p.owner_id=? AND p.fingerprint=? AND p.dispatch_claimed_at IS NOT NULL
    AND p.provider_result_json IS NULL AND json_valid(p.plan_json) AND json_valid(p.provider_observation_json)
    AND json_extract(p.plan_json,'$.provider')='kaggle'
    AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
    AND json_extract(p.plan_json,'$.commit')=?
    AND json_extract(p.provider_observation_json,'$.state')='cleanup_pending'
    AND json_extract(p.provider_observation_json,'$.partial_result_reason')='CHECKPOINT_EXCEEDS_READ_LIMIT'
    AND json_extract(p.provider_observation_json,'$.checkpoint_state')='unverified'
    AND json_extract(p.provider_observation_json,'$.checkpoint_reported_sha256')=?
    AND json_extract(p.provider_observation_json,'$.checkpoint_reported_size_bytes')=?`;
  const activeArgs=[runId,owner,fingerprint,source,d.sha256,d.size_bytes];
  const budget=env.DB.prepare(`INSERT OR IGNORE INTO modal_compute_budget_reservations
      (run_id,source,plan_fingerprint,period_key,reserved_microusd,created_at)
    SELECT ?, 'owner_selected_training', ?, ?, ?, ? FROM modal_compute_budget_policy b
    JOIN training_plans p ON ${active}
    JOIN modal_compute_budget_reservations original ON original.run_id=p.id
      AND original.plan_fingerprint=p.fingerprint AND original.source='owner_selected_training'
    WHERE b.scope='workspace' AND original.reserved_microusd+?<=b.per_run_limit_microusd
      AND COALESCE((SELECT SUM(r.reserved_microusd) FROM modal_compute_budget_reservations r WHERE r.period_key=?),0)+?
        <=b.monthly_limit_microusd
      AND NOT EXISTS (SELECT 1 FROM owner_kaggle_checkpoint_exports e WHERE e.plan_id=p.id)`)
    .bind(reservation,fingerprint,period,amount,now,...activeArgs,amount,period,amount);
  const claim=env.DB.prepare(`INSERT OR IGNORE INTO owner_kaggle_checkpoint_exports
      (plan_id,owner_id,fingerprint,binding_sha256,source_sha,checkpoint_sha256,checkpoint_size,repo_id,reservation_id,state,created_at,updated_at)
    SELECT p.id,p.owner_id,p.fingerprint,?,?,?,?,?,?,'claimed',?,? FROM training_plans p
    JOIN modal_compute_budget_reservations r ON r.run_id=? AND r.source='owner_selected_training'
      AND r.plan_fingerprint=p.fingerprint AND r.period_key=? AND r.reserved_microusd=?
    WHERE ${active}`)
    .bind(binding,source,d.sha256,d.size_bytes,repo,reservation,now,now,reservation,period,amount,...activeArgs);
  await env.DB.batch([budget,claim]);
  const row=await env.DB.prepare('SELECT * FROM owner_kaggle_checkpoint_exports WHERE plan_id=? AND owner_id=?')
    .bind(runId,owner).first();
  if (!row) return {state:'blocked',reason:'EXPORT_BUDGET_OR_EVIDENCE_UNAVAILABLE'};
  return validateAndRoll(env.DB,row,{runId,owner,fingerprint,binding,source,repo,d,reservation,period,amount});
}

async function validateAndRoll(db,row,{runId,owner,fingerprint,binding,source,repo,d,reservation,period,amount}) {
  if (row.plan_id!==runId || row.owner_id!==owner || row.fingerprint!==fingerprint || row.binding_sha256!==binding ||
      row.source_sha!==source || row.checkpoint_sha256!==d.sha256 || row.checkpoint_size!==d.size_bytes ||
      row.repo_id!==repo || row.reservation_id!==reservation || !['claimed','sending','completed'].includes(row.state))
    throw new Error('EXPORT_BINDING_INVALID');
  if (row.state==='claimed') {
    // A never-sent claim can move to the new month only if its old reservation
    // is still exact and the new month has capacity. A concurrent sender and
    // this update are serialized by D1; sending claims never move or retry.
    await db.prepare(`UPDATE modal_compute_budget_reservations SET period_key=?
      WHERE run_id=? AND source='owner_selected_training' AND plan_fingerprint=? AND reserved_microusd=? AND period_key<>?
      AND EXISTS (SELECT 1 FROM owner_kaggle_checkpoint_exports e
        JOIN modal_compute_budget_reservations original ON original.run_id=e.plan_id
          AND original.source='owner_selected_training' AND original.plan_fingerprint=e.fingerprint
        JOIN modal_compute_budget_policy b ON b.scope='workspace'
        WHERE e.plan_id=? AND e.owner_id=? AND e.binding_sha256=? AND e.reservation_id=? AND e.state='claimed'
          AND original.reserved_microusd+?<=b.per_run_limit_microusd
          AND (SELECT COALESCE(SUM(r.reserved_microusd),0) FROM modal_compute_budget_reservations r WHERE r.period_key=?)+?
            <=b.monthly_limit_microusd)`)
      .bind(period,reservation,fingerprint,amount,period,runId,owner,binding,reservation,amount,period,amount).run();
    const latest=await db.prepare('SELECT state,binding_sha256 FROM owner_kaggle_checkpoint_exports WHERE plan_id=? AND owner_id=?')
      .bind(runId,owner).first();
    if (!latest || latest.binding_sha256!==binding || !['claimed','sending','completed'].includes(latest.state))
      throw new Error('EXPORT_BINDING_INVALID');
    if (latest.state!=='claimed') return {state:latest.state,binding_sha256:binding,reservation_id:reservation};
    const budget=await db.prepare(`SELECT r.reserved_microusd,r.period_key FROM modal_compute_budget_reservations r
      WHERE r.run_id=? AND r.source='owner_selected_training' AND r.plan_fingerprint=?`).bind(reservation,fingerprint).first();
    if (!budget || budget.reserved_microusd!==amount || budget.period_key!==period)
      return {state:'blocked',reason:'EXPORT_BUDGET_OR_EVIDENCE_UNAVAILABLE'};
  }
  return {state:row.state,binding_sha256:binding,reservation_id:reservation};
}

/** Claim the sole external send; a lost response must never repeat this step. */
export async function beginOwnerKaggleCheckpointExport(env, owner, runId, binding) {
  if (typeof owner!=='string' || !owner || !HEX32.test(runId || '') || !HEX64.test(binding || ''))
    throw new Error('EXPORT_BINDING_INVALID');
  if (typeof env?.DB?.prepare !== 'function') throw new Error('EXPORT_CONFIGURATION_INVALID');
  const {amount,repo}=exportConfiguration(env);
  const db=env.DB;
  const now=Math.floor(Date.now()/1000), period=utcMonthKey(now);
  if (!exportQuoteCoversReservation(env,amount,now)) return false;
  const row=await db.prepare(`UPDATE owner_kaggle_checkpoint_exports SET state='sending',sandbox_intent_at=?,updated_at=?
    WHERE plan_id=? AND owner_id=? AND binding_sha256=? AND repo_id=? AND state='claimed'
    AND sandbox_intent_at IS NULL AND sandbox_id IS NULL AND sandbox_stopped_at IS NULL
    AND EXISTS (SELECT 1 FROM training_plans p WHERE p.id=owner_kaggle_checkpoint_exports.plan_id
      AND p.owner_id=owner_kaggle_checkpoint_exports.owner_id AND p.fingerprint=owner_kaggle_checkpoint_exports.fingerprint
      AND p.dispatch_claimed_at IS NOT NULL AND p.provider_result_json IS NULL
      AND json_valid(p.plan_json) AND json_valid(p.provider_observation_json)
      AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(p.plan_json,'$.commit')=owner_kaggle_checkpoint_exports.source_sha
      AND json_extract(p.provider_observation_json,'$.state')='cleanup_pending'
      AND json_extract(p.provider_observation_json,'$.partial_result_reason')='CHECKPOINT_EXCEEDS_READ_LIMIT'
      AND json_extract(p.provider_observation_json,'$.checkpoint_state')='unverified'
      AND json_extract(p.provider_observation_json,'$.checkpoint_reported_sha256')=owner_kaggle_checkpoint_exports.checkpoint_sha256
      AND json_extract(p.provider_observation_json,'$.checkpoint_reported_size_bytes')=owner_kaggle_checkpoint_exports.checkpoint_size)
    AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations r JOIN modal_compute_budget_reservations original
      ON original.run_id=owner_kaggle_checkpoint_exports.plan_id
        AND original.source='owner_selected_training' AND original.plan_fingerprint=owner_kaggle_checkpoint_exports.fingerprint
      JOIN modal_compute_budget_policy b ON b.scope='workspace'
      WHERE r.run_id=owner_kaggle_checkpoint_exports.reservation_id
      AND r.source='owner_selected_training' AND r.plan_fingerprint=owner_kaggle_checkpoint_exports.fingerprint
      AND r.period_key=? AND r.reserved_microusd=? AND r.reserved_microusd+original.reserved_microusd<=b.per_run_limit_microusd
      AND (SELECT COALESCE(SUM(x.reserved_microusd),0) FROM modal_compute_budget_reservations x
        WHERE x.period_key=?)<=b.monthly_limit_microusd)
    RETURNING state`).bind(now,now,runId,owner,binding,repo,period,amount,period).first();
  return row?.state==='sending';
}

/** Save identity from an authenticated adapter, never from an MCP argument. */
export async function recordOwnerKaggleExportSender(db,owner,runId,binding,sandboxId) {
  if (typeof owner!=='string' || !owner || !HEX32.test(runId || '') || !HEX64.test(binding || '') ||
      typeof sandboxId!=='string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(sandboxId)) throw new Error('EXPORT_BINDING_INVALID');
  const row=await db.prepare(`UPDATE owner_kaggle_checkpoint_exports SET sandbox_id=?,updated_at=?
    WHERE plan_id=? AND owner_id=? AND binding_sha256=? AND state='sending' AND sandbox_intent_at IS NOT NULL
      AND sandbox_stopped_at IS NULL AND (sandbox_id IS NULL OR sandbox_id=?) RETURNING sandbox_id`)
    .bind(sandboxId,Math.floor(Date.now()/1000),runId,owner,binding,sandboxId).first();
  return row?.sandbox_id===sandboxId;
}

/** Trusted adapter must independently inspect the previously recorded Sandbox. */
export async function recordOwnerKaggleExportStopped(db,owner,runId,binding,sandboxId) {
  if (typeof owner!=='string' || !owner || !HEX32.test(runId || '') || !HEX64.test(binding || '') ||
      typeof sandboxId!=='string' || !/^sb-[A-Za-z0-9]{8,128}$/.test(sandboxId)) throw new Error('EXPORT_BINDING_INVALID');
  const now=Math.floor(Date.now()/1000);
  const row=await db.prepare(`UPDATE owner_kaggle_checkpoint_exports SET sandbox_stopped_at=COALESCE(sandbox_stopped_at,?),updated_at=?
    WHERE plan_id=? AND owner_id=? AND binding_sha256=? AND state='sending' AND sandbox_intent_at IS NOT NULL
      AND sandbox_id=? RETURNING sandbox_stopped_at`).bind(now,now,runId,owner,binding,sandboxId).first();
  return Number.isSafeInteger(row?.sandbox_stopped_at) && row.sandbox_stopped_at>0;
}

/** Persist only a verified receipt after the exact trusted sender stopped.
 * Absence of a remote file is never stop evidence. */
export async function completeOwnerKaggleCheckpointExport(db, owner, runId, binding, receipt) {
  if (typeof owner!=='string' || !owner || !HEX32.test(runId || '') || !HEX64.test(binding || '') ||
      typeof db?.prepare!=='function' || !receipt || typeof receipt!=='object' || Array.isArray(receipt) ||
      Object.keys(receipt).sort().join(',')!==['path_in_repo','private','repo_id','repo_type','revision','run_id',
        'service','sha256','size_bytes','source_sha'].sort().join(',') ||
      receipt.service!=='huggingface_hub' || receipt.repo_type!=='model' || receipt.private!==true ||
      receipt.run_id!==runId || receipt.path_in_repo!==`runs/${runId}/checkpoint.pt` ||
      typeof receipt.repo_id!=='string' || !REPO.test(receipt.repo_id) ||
      !HEX40.test(receipt.revision || '') || !HEX40.test(receipt.source_sha || '') ||
      !HEX64.test(receipt.sha256 || '') || !Number.isSafeInteger(receipt.size_bytes) ||
      receipt.size_bytes<1 || receipt.size_bytes>1024**3) throw new Error('EXPORT_RECEIPT_INVALID');
  const json=canonicalJson(receipt);
  if (new TextEncoder().encode(json).length>2048) throw new Error('EXPORT_RECEIPT_INVALID');
  const now=Math.floor(Date.now()/1000);
  const updated=await db.prepare(`UPDATE owner_kaggle_checkpoint_exports SET state='completed',receipt_json=?,updated_at=?
    WHERE plan_id=? AND owner_id=? AND binding_sha256=? AND state='sending' AND repo_id=? AND source_sha=?
      AND sandbox_id IS NOT NULL AND sandbox_stopped_at IS NOT NULL
      AND checkpoint_sha256=? AND checkpoint_size=?
      AND EXISTS (SELECT 1 FROM training_plans p WHERE p.id=owner_kaggle_checkpoint_exports.plan_id
        AND p.owner_id=owner_kaggle_checkpoint_exports.owner_id AND p.fingerprint=owner_kaggle_checkpoint_exports.fingerprint
        AND p.dispatch_claimed_at IS NOT NULL AND json_valid(p.plan_json)
        AND json_extract(p.plan_json,'$.provider')='kaggle'
        AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
        AND json_extract(p.plan_json,'$.commit')=owner_kaggle_checkpoint_exports.source_sha)
      AND EXISTS (SELECT 1 FROM modal_compute_budget_reservations r
        WHERE r.run_id=owner_kaggle_checkpoint_exports.reservation_id
        AND r.source='owner_selected_training' AND r.plan_fingerprint=owner_kaggle_checkpoint_exports.fingerprint)
    RETURNING receipt_json`).bind(json,now,runId,owner,binding,receipt.repo_id,receipt.source_sha,receipt.sha256,receipt.size_bytes).first();
  if (updated?.receipt_json===json) return true;
  const previous=await db.prepare(`SELECT receipt_json FROM owner_kaggle_checkpoint_exports
    WHERE plan_id=? AND owner_id=? AND binding_sha256=? AND state='completed'`).bind(runId,owner,binding).first();
  return previous?.receipt_json===json;
}
