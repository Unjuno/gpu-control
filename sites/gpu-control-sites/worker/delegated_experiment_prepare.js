import { canonicalJson as canonical } from "./canonical_json.js";
import { validGatewayApprovedPlan } from "./experiment_input_contract.js";
import { callProviderAdapterTool, providerAdapterConfigured } from "./provider_adapter_client.js";
import { HUMAN_AUTHORIZATION_TTL_SECONDS } from "./human_authorization_policy.js";
import { WORKLOADS } from "./workload_registry.js";
import { isLowercaseHex, lowercaseHexFragment } from "./hex.js";

const KAGGLE_WORKLOAD = WORKLOADS.kaggle_training.id;
const ZERO_GPU_WORKLOAD = WORKLOADS.huggingface_evaluation.id;
const MODAL_GPU_WORKLOAD = WORKLOADS.modal_gpu_canary.id;

/** Prepare and persist one exact adapter-backed plan for the authenticated owner. */
export async function prepareDelegatedExperiment(env, owner, args, services) {
  const sourceRunId = args.workload === ZERO_GPU_WORKLOAD
    ? (args.source_run_id || new RegExp(`^runs/(${lowercaseHexFragment(16)})/orbitune-output\\.zip$`)
      .exec(args.parameters?.artifact_path || "")?.[1] || null)
    : null;
  const adapterArguments = { ...args };
  delete adapterArguments.source_run_id;
  if (!providerAdapterConfigured(env)) throw new Error("GATEWAY_DELEGATION_NOT_CONFIGURED");
  // The public tool accepts equivalent zero-dollar spellings for usability,
  // but the adapter and persisted fingerprint use one canonical free value.
  // Normalize before the adapter prepares the plan so prepare and submit bind
  // the same exact JSON representation.
  let delegatedArgs = [KAGGLE_WORKLOAD, ZERO_GPU_WORKLOAD].includes(args.workload)
    ? { ...adapterArguments, max_cost_usd: "0" }
    : adapterArguments;
  if (args.workload === MODAL_GPU_WORKLOAD) {
    const evidence = await services.readModalGpuProviderEvidence(env, Math.floor(Date.now() / 1000));
    if (!evidence) return { schema_version: 2, status: "blocked",
      human_summary: "Modal Workspace上限・利用額・T4価格の短期証拠が未設定または期限切れです。GPU Functionは起動していません。",
      machine_state: { provider: "modal_gpu", account_evidence_valid: false, gpu_started: false },
      next_allowed_actions: [], blocking_reason: "MODAL_GPU_ACCOUNT_EVIDENCE_REQUIRED" };
    delegatedArgs = { ...args, provider_evidence: evidence };
  }
  const response = await callProviderAdapterTool(env, owner, "experiment_prepare", delegatedArgs);
  const state = response?.machine_state;
  const plan = response?.approved_plan;
  const runId = state?.run_id;
  const fingerprint = state?.plan_fingerprint;
  if (!isLowercaseHex(runId || "", 16) || !isLowercaseHex(fingerprint || "", 32) ||
      !validGatewayApprovedPlan(plan) || plan.workload !== args.workload ||
      plan.repository !== args.repository || plan.source_sha !== args.commit) {
    throw new Error("GATEWAY_DELEGATION_INVALID_RESPONSE");
  }
  const planJson = canonical(plan);
  const now = Math.floor(Date.now() / 1000);
  const expires = now + HUMAN_AUTHORIZATION_TTL_SECONDS;
  await env.DB.prepare(`INSERT OR IGNORE INTO gateway_delegated_plans
    (id, owner_id, idempotency_key, fingerprint, workload, approved_plan_json, state, created_at, expires_at, source_run_id)
    VALUES (?, ?, ?, ?, ?, ?, 'prepared', ?, ?, ?)`)
    .bind(runId, owner, args.idempotency_key, fingerprint, args.workload, planJson, now, expires, sourceRunId).run();
  const persisted = await env.DB.prepare(`SELECT id, fingerprint, workload, approved_plan_json, state, expires_at
    FROM gateway_delegated_plans WHERE owner_id=? AND idempotency_key=?`)
    .bind(owner, args.idempotency_key).first();
  if (!persisted || persisted.id !== runId || persisted.fingerprint !== fingerprint ||
      persisted.workload !== args.workload || persisted.approved_plan_json !== planJson) {
    throw new Error("IDEMPOTENCY_KEY_CONFLICT");
  }
  return { ...response,
    machine_state: { ...response.machine_state, ...(sourceRunId ? { source_run_id: sourceRunId } : {}) },
    provider_approved_plan: plan, expires_at: persisted.expires_at,
    approval_required: true, authorization_surface: "mcp_destructive_write_action",
    authorization_validity_seconds: HUMAN_AUTHORIZATION_TTL_SECONDS,
    max_runs_per_authorization: 1 };
}
