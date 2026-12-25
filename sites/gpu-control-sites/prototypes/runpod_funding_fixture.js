// Test-only upstream hard limit. No such guarantee is inferred in production.
import { ownerRunpodFunding } from '../worker/owner_runpod_funding.js';

export function reviewedBound(plan,now,change={}) {
  return JSON.stringify({scope:'provider_enforced_per_job_v1',evidence_sha256:'5'.repeat(64),
    endpoint_id:plan.provider_resource_id,image_digest:plan.image_digest,gpu_profile:plan.gpu_profile,
    runtime_seconds:plan.runtime_seconds,auto_top_up:false,overage_allowed:false,automatic_retries:0,
    provider_charge_hard_capped:true,prepaid_reserved:true,observed_at:now-10,expires_at:now+3000,covered_until:now+10000,
    compute_with_startup_idle_microusd:plan.estimated_provider_cost_microusd,restart_microusd:1,
    storage_microusd:100,staging_microusd:plan.estimated_staging_cost_microusd,control_and_transfer_microusd:1,
    ...change});
}

export function bindFixture(plan,now) {
  plan.control_plane_sha='c'.repeat(40);
  plan.estimated_provider_cost_microusd=Math.ceil(plan.estimated_billable_seconds*plan.configured_max_hourly_microusd/3600);
  const env={OWNER_RUNPOD_WORKER_IMAGE:plan.image,OWNER_RUNPOD_ENDPOINT_ID:plan.provider_resource_id,
    OWNER_RUNPOD_GPU_PROFILE:plan.gpu_profile,OWNER_RUNPOD_STAGE_IMAGE_ID:plan.staging_image_id,
    OWNER_RUNPOD_MAX_HOURLY_MICROUSD:String(plan.configured_max_hourly_microusd),
    OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:String(plan.quote_expires_at),
    OWNER_TRAINING_STAGING_HOURLY_MICROUSD:String(plan.staging_hourly_microusd),
    OWNER_TRAINING_QUOTE_EXPIRES_AT:String(plan.staging_quote_expires_at),MAP_TRAINING_CONTROL_PLANE_SHA:plan.control_plane_sha,
    OWNER_RUNPOD_RELEASE_ENABLED:'true',OWNER_RUNPOD_COST_EVIDENCE:reviewedBound(plan,now)};
  Object.assign(plan,{provider_charge_hard_capped:true,release_bound:true,price_source:'operator_configured_maximum',
    funding:ownerRunpodFunding(env,plan,now)});
  return env;
}
