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

export function bindFixture(plan,now,prepaid=false) {
  if (prepaid) {
    plan.image='ghcr.io/unjuno/gpu-control-runpod-owner@'+plan.image_digest;
    plan.quote_expires_at=plan.staging_quote_expires_at=now+5000;
    plan.price_source='operator_configured_maximum';
  }
  plan.control_plane_sha='c'.repeat(40);
  plan.estimated_provider_cost_microusd=Math.ceil(plan.estimated_billable_seconds*plan.configured_max_hourly_microusd/3600);
  const env={OWNER_RUNPOD_WORKER_IMAGE:plan.image,OWNER_RUNPOD_ENDPOINT_ID:plan.provider_resource_id,
    OWNER_RUNPOD_GPU_PROFILE:plan.gpu_profile,OWNER_RUNPOD_STAGE_IMAGE_ID:plan.staging_image_id,
    OWNER_RUNPOD_MAX_HOURLY_MICROUSD:String(plan.configured_max_hourly_microusd),
    OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:String(plan.quote_expires_at),
    OWNER_TRAINING_STAGING_HOURLY_MICROUSD:String(plan.staging_hourly_microusd),
    OWNER_TRAINING_QUOTE_EXPIRES_AT:String(plan.staging_quote_expires_at),MAP_TRAINING_CONTROL_PLANE_SHA:plan.control_plane_sha,
    OWNER_RUNPOD_RELEASE_ENABLED:'true',OWNER_RUNPOD_COST_EVIDENCE:reviewedBound(plan,now)};
  if (prepaid) {
    plan.estimated_total_compute_microusd=plan.estimated_provider_cost_microusd+plan.estimated_staging_cost_microusd;
    env.OWNER_RUNPOD_COST_EVIDENCE=prepaidFixture(plan,now);
    plan.release_bound=true;
    plan.funding=ownerRunpodFunding(env,plan,now,15000000);
    return env;
  }
  Object.assign(plan,{provider_charge_hard_capped:true,release_bound:true,price_source:'operator_configured_maximum',
    funding:ownerRunpodFunding(env,plan,now)});
  return env;
}

export function prepaidFixture(plan,now,patch={}) {
  return JSON.stringify({scope:'prepaid_account_once_v1',evidence_sha256:'6'.repeat(64),
    endpoint_id:plan.provider_resource_id,image_digest:plan.image_digest,gpu_profile:plan.gpu_profile,
    runtime_seconds:plan.runtime_seconds,auto_top_up:false,overage_allowed:false,automatic_retries:'provider_managed',
    provider_charge_hard_capped:false,prepaid_only:true,paid_fallback_allowed:false,observed_at:now-2,
    expires_at:now+1200,covered_until:now+4500,stage_image:plan.staging_image_id,
    outstanding_microusd:0,balance_microusd:15000000,compute_reservation_microusd:plan.max_cost_microusd,
    repository:plan.repository,commit:plan.commit,entrypoint:plan.manifest.entrypoint,task:plan.manifest.task,
    manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,hourly_microusd:plan.configured_max_hourly_microusd,
    modal_included_remaining_microusd:4000000,modal_control_margin_microusd:200000,
    standalone_cuda_worker_digest:plan.image_digest,...patch});
}
