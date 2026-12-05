import assert from "node:assert/strict";
import { PROVIDERS } from "../worker/provider_catalog.js";
import worker from "../worker/index.js";
export { worker };
import { callMcpTool } from "./mcp_tools_call.js";

const modalBudgetCeiling = PROVIDERS.modal.sites_budget_ceiling;
const runpodBudgetCeiling = PROVIDERS.runpod_gpu.sites_budget_ceiling;

export const imageDigest = `sha256:${"a".repeat(64)}`;
export const sourceSha = "b".repeat(40);
export const modalApiUrl = "https://unjuno--gpu-control-sites-control-api.us-east.modal.run";
export const siteOrigin = "https://gpu-control-sites.unjuno.chatgpt.site";

const providerAdapterTestProfiles = {
  standard: {
    PROVIDER_ADAPTER_URL: "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run",
    PROVIDER_ADAPTER_KEY_ID: "sites-v1",
    PROVIDER_ADAPTER_HMAC_KEY_B64: Buffer.alloc(32, 7).toString("base64"),
    PROVIDER_ADAPTER_PROXY_TOKEN_ID: "wk-adaptertest123",
    PROVIDER_ADAPTER_PROXY_TOKEN_SECRET: "ws-adaptertestsecret123",
  },
  trainingAuthorization: {
    PROVIDER_ADAPTER_URL: "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run",
    PROVIDER_ADAPTER_KEY_ID: "test-adapter-key",
    PROVIDER_ADAPTER_HMAC_KEY_B64: Buffer.alloc(32, 1).toString("base64"),
    PROVIDER_ADAPTER_PROXY_TOKEN_ID: "wk-testtoken123",
    PROVIDER_ADAPTER_PROXY_TOKEN_SECRET: "ws-testsecret123",
  },
};

export function configureProviderAdapterTestEnvironment(env, profile = "standard") {
  const settings = providerAdapterTestProfiles[profile];
  if (!settings) throw new Error(`unknown provider-adapter test profile: ${profile}`);
  Object.assign(env, settings);
  return env;
}

export function approvedPlan(overrides = {}) {
  return { workload: "tiny-stories-inference-v1", repository: "Unjuno/gpu-control", commit: sourceSha,
    prompt: "A", max_new_tokens: 1, seed: 1, runtime_seconds: 10, estimated_sandbox_cost_usd: "0.0005",
    max_cost_usd: "0.01", cpu_limit_physical_cores: 1, memory_limit_mib: 512, gpu_allowed: false,
    control_function_cost_included: false, ...overrides };
}

export function submitArgs(runId, fingerprint, plan = approvedPlan()) {
  return { run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan };
}

export function storedPlan(runId, fingerprint, plan = approvedPlan(), overrides = {}) {
  return { id: runId, owner_id: "test-owner", fingerprint, workload: plan.workload,
    repository: plan.repository, source_sha: plan.commit,
    parameters_json: JSON.stringify({ prompt: plan.prompt, max_new_tokens: plan.max_new_tokens, seed: plan.seed }),
    runtime_seconds: plan.runtime_seconds, max_cost_usd: plan.max_cost_usd, image_digest: imageDigest,
    state: "prepared", expires_at: Math.floor(Date.now() / 1000) + 300, ...overrides };
}

export function environment({ heartbeatAt, admission = "false", heartbeatDigest = imageDigest, heartbeatSha = sourceSha, cancellationProtocol = 1 } = {}) {
  const healthLimit = new Map();
  const modalReservations = new Map();
  const heartbeat = heartbeatAt === undefined ? null : {
    last_seen_at: heartbeatAt,
    image_digest: heartbeatDigest,
    source_sha: heartbeatSha,
    cancellation_protocol: cancellationProtocol,
  };
  return {
    CPU_WORKLOAD_ADMISSION_ENABLED: admission,
    GPU_CONTROL_ALLOWED_USER_IDS: "test-owner",
    CPU_WORKLOAD_REPOSITORY: "Unjuno/gpu-control",
    CPU_WORKLOAD_SOURCE_SHA: sourceSha,
    CPU_WORKLOAD_IMAGE_DIGEST: imageDigest,
    DB: {
      prepare(sql) {
        const policyRows = sql.includes("FROM provider_budget_policies") ? [
          { provider: "runpod_gpu", ...runpodBudgetCeiling },
        ] : sql.includes("FROM provider_free_policies") ? [
          { provider: "kaggle", max_cost_microusd: 0, paid_fallback_allowed: 0 },
          { provider: "huggingface_space", max_cost_microusd: 0, paid_fallback_allowed: 0 },
        ] : null;
        const row = sql.includes("sqlite_master") ? { name: "human_authorizations" }
          : sql.includes("FROM provider_budget_policies") ? policyRows[0]
          : sql.includes("FROM modal_compute_budget_policy") ? {
            ...modalBudgetCeiling,
          } : sql.includes("FROM modal_gpu_admission_policy") ? { admission_enabled: 0 }
          : sql.includes("FROM modal_compute_budget_reservations") ? {
            monthly_reserved_microusd: [...modalReservations.values()]
              .filter((item) => item.period_key === new Date().toISOString().slice(0, 7))
              .reduce((sum, item) => sum + item.reserved_microusd, 0),
          }
          : heartbeat;
        return {
          first: async (...values) => sql.includes("FROM modal_compute_budget_reservations WHERE run_id=?")
            ? modalReservations.get(values[0]) || null : row,
          all: async () => ({ results: policyRows || [] }),
          bind(...values) {
            return {
              first: async () => sql.includes("FROM modal_compute_budget_reservations WHERE run_id=?")
                ? modalReservations.get(values[0]) || null : row,
              run: async () => {
                if (sql.includes("INSERT OR IGNORE INTO modal_compute_budget_reservations")) {
                  const [runId, source, fingerprint, periodKey, reservedMicrousd, createdAt] = values;
                  const existing = modalReservations.get(runId);
                  if (existing) return { meta: { changes: 0 } };
                  const used = [...modalReservations.values()].filter((item) => item.period_key === periodKey)
                    .reduce((sum, item) => sum + item.reserved_microusd, 0);
                  if (reservedMicrousd > modalBudgetCeiling.per_run_limit_microusd ||
                      used + reservedMicrousd > modalBudgetCeiling.monthly_limit_microusd) {
                    return { meta: { changes: 0 } };
                  }
                  modalReservations.set(runId, { source, plan_fingerprint: fingerprint,
                    period_key: periodKey, reserved_microusd: reservedMicrousd, created_at: createdAt });
                  return { meta: { changes: 1 } };
                }
                if (!sql.includes("modal_health_check_limits")) return { meta: { changes: 1 } };
                const [now, threshold] = values;
                const prior = healthLimit.get("workspace");
                if (prior !== undefined && prior > threshold) return { meta: { changes: 0 } };
                healthLimit.set("workspace", now);
                return { meta: { changes: 1 } };
              },
            };
          },
          run: async () => ({ meta: { changes: 1 } }),
        };
      },
    },
  };
}

export async function capabilities(env) {
  const response = await callMcpTool(worker, env, "test-owner", "experiment_capabilities", {}, { id: 1 });
  assert.equal(response.status, 200);
  const envelope = JSON.parse((await response.json()).result.content[0].text);
  return envelope;
}
