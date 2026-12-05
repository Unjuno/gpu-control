import { createMigratedSitesDatabase } from "./migrated_sites_database.js";
import { PROVIDER_ROUTES } from "../worker/provider_catalog.js";

const ENDPOINT_ID = PROVIDER_ROUTES.runpod_gpu.endpoint_id;
export const SOURCE = "1".repeat(40);
const IMAGE = `ghcr.io/unjuno/gpu-control-runpod-canary@sha256:${"a".repeat(64)}`;
const KEY = Buffer.from(Array.from({ length: 32 }, (_, i) => i)).toString("base64");

function lifecycleDatabase(DB) {
  return { ...DB, failNextLeaseTransition: false, failLeaseTransitionTo: null, async batch(statements) {
    const leaseTransition = statements.find((statement) =>
      statement.sql.includes("UPDATE provider_account_leases SET state=?"));
    if (leaseTransition && (this.failNextLeaseTransition ||
        this.failLeaseTransitionTo === leaseTransition.values[0])) {
      this.failNextLeaseTransition = false;
      this.failLeaseTransitionTo = null;
      throw new Error("injected account lease transition failure");
    }
    return DB.batch(statements);
  } };
}

export function environment() {
  const { sqlite: raw, DB } = createMigratedSitesDatabase();
  return { raw, env: { DB: lifecycleDatabase(DB), RUNPOD_API_KEY: "rpa_test_abcdefghijklmnopqrstuvwxyz",
    RUNPOD_WORKLOAD_IMAGE: IMAGE, RUNPOD_GPU_ID: "NVIDIA RTX 2000 Ada Generation",
    RUNPOD_SERVERLESS_HOURLY_PRICE_USD: "0.240000",
    RUNPOD_SERVERLESS_GPU_POOL_ID: "ADA_24",
    RUNPOD_WORKLOAD_SOURCE_SHA: SOURCE, RUNPOD_WORKLOAD_ADMISSION_ENABLED: "true",
    RUNPOD_LIVE_COMPLETION_TRANSPORT_VERIFIED: "true",
    RUNPOD_STATE_KEY_B64: KEY, RUNPOD_ACCOUNT_SCOPE_ID: "primary",
    RUNPOD_ACCOUNT_SCOPE_HMAC_KEY_B64: KEY } };
}

export class FakeRunpod {
  constructor() { this.creates = 0; this.terminated = 0; this.jobId = "job-test-123"; }
  async getVerifiedOffer() { return { gpuId: "NVIDIA RTX 2000 Ada Generation", cloud: "SERVERLESS", gpuCount: 1,
    hourlyPriceUsd: 0.24, availability: "CONFIGURED", dataCenterId: ENDPOINT_ID, checkedAt: 100,
    validForSeconds: 300, source: "runpod-serverless-endpoint-config" }; }
  async submitJob() { this.creates += 1; return { id: this.jobId, status: "IN_QUEUE" }; }
  async getJob() { return { id: this.jobId, status: "IN_PROGRESS" }; }
  async cancelJob() { this.terminated += 1; return { id: this.jobId, status: "CANCELLED" }; }
  async getSubmissionReceipt() { return null; }
}
