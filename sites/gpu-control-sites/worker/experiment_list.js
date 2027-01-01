import {kaggleComputeReceipts,kaggleReleaseFields} from './kaggle_compute_evidence.js';
import {kaggleRecoveryFor,pendingKaggleRecords,unresolvedKaggleFields} from './kaggle_pending_history.js';
import {kaggleProgress} from './kaggle_progress.js';
import {readProviderObservation,savedFailure,savedGpuObservation} from './training_stored_record.js';
import { safeJson, validGatewayApprovedPlan } from "./experiment_input_contract.js";
import { GOOGLE_COLAB_WORKLOAD, retiredColabSnapshot, validGoogleColabApprovedPlan } from "./retired_colab_history.js";
import { providerAdapterConfigured } from "./provider_adapter_client.js";
import { executionOrigin } from "./execution_origin.js";

export async function listExperiments(env, owner, args) {
  const limit = args.limit || 20;
  const cursor = args.cursor ? args.cursor.split(":") : null;
  const cursorAt = cursor ? Number(cursor[0]) : null;
  const cursorId = cursor?.[1] || null;
  const localBindings = [owner];
  let localWhere = "r.owner_id = ?";
  if (cursor) { localWhere += " AND (r.created_at < ? OR (r.created_at = ? AND r.id < ?))"; localBindings.push(cursorAt, cursorAt, cursorId); }
  if (args.workload) { localWhere += " AND p.workload = ?"; localBindings.push(args.workload); }
  if (args.provider && !["retired_local_runner", "unknown"].includes(args.provider)) {
    localWhere += " AND p.provider = ?"; localBindings.push(args.provider);
  }
  if (args.state) { localWhere += " AND r.state = ?"; localBindings.push(args.state); }
  const { results: localRows } = await env.DB.prepare(`SELECT r.id AS run_id, r.state, r.created_at, r.updated_at,
      r.completed_at, r.cleanup_state, r.result_json, r.result_artifact_id,
      r.lease_id, r.cleanup_receipt_json, p.workload, p.repository, p.source_sha, p.image_digest, p.provider
    FROM runs r JOIN plans p ON p.id = r.plan_id WHERE ${localWhere}
    ORDER BY r.created_at DESC, r.id DESC LIMIT ?`).bind(...localBindings, limit + 1).all();
  const localExperiments = localRows.map((row) => ({ run_id: row.run_id, state: row.state,
    created_at: row.created_at, updated_at: row.updated_at, finished_at: row.completed_at,
    workload: row.workload, repository: row.repository, source_sha: row.source_sha,
    provider: row.provider || executionOrigin({ ...row, id: row.run_id }),
    execution_origin: executionOrigin({ ...row, id: row.run_id }),
    result_available: Boolean(row.result_json || row.result_artifact_id),
    cleanup_state: row.cleanup_state || "unknown" }));
  let trainingExperiments = [];
  const pending=(!args.provider || args.provider==='kaggle') ? await pendingKaggleRecords(env,owner) : [];
  const pendingIds=pending.map(item=>item.run_id).filter(Boolean);
  const lookupFailed=pending.some(item=>!item.run_id);
  const trainingBindings = [owner];
  let trainingWhere = "p.owner_id = ? AND p.dispatch_claimed_at IS NOT NULL";
  if (cursor) { trainingWhere += " AND (p.created_at < ? OR (p.created_at = ? AND p.id < ?))";
    trainingBindings.push(cursorAt, cursorAt, cursorId); }
  // Filter each source before LIMIT; otherwise newer unrelated runs can hide
  // an older match and produce a false empty page without a continuation.
  const safePlan = "CASE WHEN json_valid(p.plan_json) THEN p.plan_json ELSE '{}' END";
  const safeResult = "CASE WHEN json_valid(p.provider_result_json) THEN p.provider_result_json ELSE '{}' END";
  const safeObservation = "CASE WHEN json_valid(p.provider_observation_json) THEN p.provider_observation_json ELSE '{}' END";
  if (args.provider) {
    trainingWhere += ` AND COALESCE(json_extract(${safePlan}, '$.provider'), 'modal') = ?`;
    trainingBindings.push(args.provider);
  }
  if (args.workload) {
    trainingWhere += ` AND COALESCE(json_extract(${safePlan}, '$.workload'), 'owner-selected-training') = ?`;
    trainingBindings.push(args.workload);
  }
  if (args.state) {
    const resultState = `json_extract(${safeResult}, '$.state')`;
    const observationState = `json_extract(${safeObservation}, '$.state')`;
    const phase = `json_extract(${safeObservation}, '$.kaggle_phase')`;
    trainingWhere += ` AND (CASE
      WHEN ${resultState} IN ('succeeded','completed_gpu_unverified','failed','cancelled') THEN ${resultState}
      WHEN p.dispatch_rejection IS NOT NULL THEN 'blocked'
      ${pendingIds.length ? `WHEN p.id IN (SELECT value FROM json_each(?)) AND p.cleanup_confirmed_at IS NULL
        AND p.provider_result_json IS NULL THEN 'uncertain'` : ""}
      ${lookupFailed ? `WHEN json_extract(${safePlan},'$.provider')='kaggle' AND p.cleanup_confirmed_at IS NULL
        AND p.provider_result_json IS NULL AND COALESCE(${observationState},'') NOT IN ('succeeded','completed_gpu_unverified','failed','cancelled')
        AND NOT COALESCE(json_type(${safeObservation},'$.observed_at')='integer' AND (
          (${observationState}='staging' AND ${phase} IN ('queued','pending')) OR
          (${observationState}='running' AND ${phase}='running') OR
          (${observationState}='cleanup_pending' AND ${phase} IN ('complete','error','cancelled'))),0)
        THEN 'uncertain'` : ""}
      WHEN p.cancel_requested_at IS NOT NULL THEN 'cancel_requested'
      WHEN ${observationState} IN ('staging','running','cleanup_pending','cancel_requested','cancelled','succeeded','failed','uncertain') THEN ${observationState}
      ELSE 'dispatching' END) = ?`;
    if (pendingIds.length) trainingBindings.push(JSON.stringify(pendingIds));
    trainingBindings.push(args.state);
  }
  try {
    const { results } = await env.DB.prepare(`SELECT p.id AS run_id, p.created_at, p.fingerprint,
        p.dispatch_rejection, p.cleanup_confirmed_at, p.provider_result_json, p.provider_observation_json, p.cancel_requested_at,
        p.plan_json, r.repository, r.source_sha AS source_sha
      FROM training_plans p JOIN training_registrations r
        ON r.id=p.registration_id AND r.owner_id=p.owner_id
      WHERE ${trainingWhere} ORDER BY p.created_at DESC, p.id DESC LIMIT ?`)
      .bind(...trainingBindings, limit + 1).all();
    const receipts=await kaggleComputeReceipts(env.DB,owner,results.filter(r=>r.provider_result_json &&
      !r.dispatch_rejection && safeJson(r.plan_json)?.provider==='kaggle').map(r=>r.run_id));
    trainingExperiments = results.flatMap((row) => {
      let plan = {}; let result = null; let observation = null;
      try { plan = JSON.parse(row.plan_json); } catch { return []; }
      try { result = row.provider_result_json ? JSON.parse(row.provider_result_json) : null; } catch {}
      try { observation = row.provider_observation_json ? JSON.parse(row.provider_observation_json) : null; } catch {}
      const isolated=plan.provider==='kaggle' && row.provider_result_json===null &&
        row.cleanup_confirmed_at===null && row.dispatch_rejection===null &&
        kaggleRecoveryFor(pending,{provider:plan.provider,run_id:row.run_id,cleanup_state:'unknown',state:observation?.state,
          ...kaggleProgress(readProviderObservation(row.provider_observation_json))});
      const state = isolated ? 'uncertain' : ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(result?.state) ? result.state
        : row.dispatch_rejection ? 'blocked' : row.cancel_requested_at != null ? 'cancel_requested'
        : ["staging", "running", "cleanup_pending", "cancel_requested", "cancelled", "succeeded", "failed", "uncertain"]
          .includes(observation?.state) ? observation.state : "dispatching";
      const updatedAt = state === 'cancel_requested' && Number.isSafeInteger(row.cancel_requested_at)
        ? Math.max(row.cancel_requested_at, observation?.observed_at || row.created_at)
        : observation?.observed_at || row.created_at;
      return [{ run_id: row.run_id, state, created_at: row.created_at, updated_at: updatedAt,
        finished_at: ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(state) ? updatedAt : null,
        workload: plan.workload || "owner-selected-training", repository: row.repository, source_sha: row.source_sha,
        provider: plan.provider || "modal", execution_origin: plan.provider || "modal",
        result_available: Boolean(result), cleanup_state: state==='blocked' ? 'not_required' : row.cleanup_confirmed_at !== null ? "confirmed" : "unknown",
        ...(plan.provider==='kaggle' && observation?.kaggle_phase==='complete'
          ? kaggleReleaseFields(receipts.get(row.run_id),row.fingerprint,result) : {}),
        ...(isolated ? unresolvedKaggleFields(isolated.reason) : {}),
        ...(state==='blocked' ? {submitted:false,resubmit_allowed:false} : {}),
        ...(state==='blocked' && plan.provider==='runpod_gpu' && row.dispatch_rejection==='RUNPOD_DEPENDENCY_SIZE_EXCEEDED' ?
          {reason:'RUNPOD_DEPENDENCY_SIZE_EXCEEDED',staging_cleanup_state:'confirmed',staging_reservation_retained:true} : {}),
        ...(plan.provider === 'runpod_gpu' && plan.execution_kind === 'owner_selected_python' &&
          observation?.state === 'cleanup_pending' && ['completed','failed','timed_out','cancelled'].includes(observation.provider_terminal_state)
          ? {provider_terminal_state:observation.provider_terminal_state} : {}),
        ...(!row.dispatch_rejection && plan.execution_kind==='owner_selected_python' ? savedFailure(plan,result) : {}),
        ...(!row.dispatch_rejection && plan.provider==='runpod_gpu' && plan.execution_kind==='owner_selected_python'
          ? savedGpuObservation({provider:plan.provider,run_id:row.run_id,task:plan.manifest?.task,
              history_entrypoint:plan.manifest?.entrypoint},result,row.fingerprint) : {}),
        ...(state === "completed_gpu_unverified" ? { gpu_usage_evidence: "unverified" } : {}),
        ...(observation?.observed_at ? { observed_at: observation.observed_at } : {}) }];
    });
  } catch (error) {
    if (!String(error?.message || "").includes("no such table") &&
        !String(error?.message || "").includes("no such column")) throw error;
  }
  const now = Math.floor(Date.now() / 1000);
  const delegatedBindings = [owner];
  let delegatedWhere = "owner_id = ?";
  if (cursor) { delegatedWhere += " AND (created_at < ? OR (created_at = ? AND id < ?))"; delegatedBindings.push(cursorAt, cursorAt, cursorId); }
  if (args.workload) { delegatedWhere += " AND workload = ?"; delegatedBindings.push(args.workload); }
  if (args.provider) { delegatedWhere += " AND json_extract(approved_plan_json, '$.provider') = ?"; delegatedBindings.push(args.provider); }
  let delegatedExperiments = [];
  try {
    const { results: delegatedRows } = await env.DB.prepare(`SELECT * FROM (
      SELECT id AS run_id, state AS plan_state,
        cancelled_at, submit_attempted_at, provider_state, provider_response_json, terminal_at,
        created_at, COALESCE(updated_at, created_at) AS updated_at,
        workload, source_run_id, approved_plan_json, expires_at,
        CASE WHEN cancelled_at IS NOT NULL AND state='prepared' THEN 'cancelled'
          WHEN state='prepared' AND expires_at < ? THEN 'expired'
          WHEN state='prepared' THEN 'prepared'
          WHEN submit_attempted_at IS NOT NULL AND provider_state IS NULL THEN 'uncertain'
          ELSE COALESCE(provider_state, 'queued') END AS projected_state
      FROM gateway_delegated_plans WHERE ${delegatedWhere}
    ) WHERE (? IS NULL OR projected_state = ?)
      ORDER BY created_at DESC, run_id DESC LIMIT ?`)
      .bind(now, ...delegatedBindings, args.state ?? null, args.state ?? null, limit + 1).all();
    delegatedExperiments = delegatedRows.flatMap((row) => {
      const plan = safeJson(row.approved_plan_json);
      const retired = row.workload === GOOGLE_COLAB_WORKLOAD;
      if (retired ? !validGoogleColabApprovedPlan(plan) : !validGatewayApprovedPlan(plan)) return [];
      const response = safeJson(row.provider_response_json);
      const result = response?.result || response?.machine_state?.result || null;
      const state = row.projected_state;
      const history = retired ? retiredColabSnapshot(row.run_id, state, response, row.submit_attempted_at) : null;
      const cleanup = history?.cleanup_state || response?.machine_state?.cleanup_state || result?.cleanup_state ||
        (response?.cleanup_confirmed === true || (state === "cancelled" && !row.submit_attempted_at)
          ? "confirmed" : "unknown");
      const finishedAt = row.terminal_at || (state === "cancelled" ? row.cancelled_at : null) ||
        (["succeeded", "failed", "expired"].includes(state) ? row.updated_at : null);
      return [{ run_id: row.run_id, state, created_at: row.created_at, updated_at: row.updated_at,
        finished_at: finishedAt, workload: row.workload, repository: plan.repository,
        source_sha: plan.source_sha, image_digest: plan.image_digest, provider: plan.provider,
        execution_origin: plan.provider, result_available: history?.result_available ?? Boolean(result), cleanup_state: cleanup,
        ...(row.source_run_id ? { source_run_id: row.source_run_id } : {}) }];
    });
  } catch (error) {
    if (!String(error?.message || "").includes("no such column")) throw error;
  }
  const byRun = new Map();
  for (const experiment of [...localExperiments, ...delegatedExperiments, ...trainingExperiments]) {
    if (!byRun.has(experiment.run_id)) byRun.set(experiment.run_id, experiment);
  }
  const filtered = [...byRun.values()].filter((item) =>
    (!args.workload || item.workload === args.workload) &&
    (!args.provider || item.provider === args.provider || item.execution_origin === args.provider) &&
    (!args.state || item.state === args.state));
  filtered.sort((left, right) => (right.created_at || 0) - (left.created_at || 0) || right.run_id.localeCompare(left.run_id));
  const hasMore = filtered.length > limit;
  const experiments = filtered.slice(0, limit);
  const last = experiments.at(-1);
  const nextCursor = hasMore && last ? `${last.created_at}:${last.run_id}` : null;
  return { schema_version: 2, status: "ok", experiments, page: { limit, has_more: hasMore, next_cursor: nextCursor },
    ...(providerAdapterConfigured(env) ? { provider_adapter: { configured: true } } : {}) };
}
