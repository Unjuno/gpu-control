import { validRunpodProfiles } from './owner_runpod_profiles.js';
import {PREPAID_SCOPE} from './owner_runpod_prepaid.js';
import { readOwnerRunpodDraftConfiguration } from './runpod_configuration.js';
import { ownerRunpodTtlSeconds,RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS } from './runpod_execution_policy.js';
import { ownerTrainingExecutionConfig } from './training_runtime_profile.js';
import { ownerRunpodFunding, matchesRunpodFunding } from './owner_runpod_funding.js';

// Fixed source, describe and upload CPU stages, each capped at 600 seconds.
// This is a 10% buffered compute estimate, not a provider billing guarantee.
export const OWNER_RUNPOD_PREPARATION_SECONDS=1800;

// Re-read the owner endpoint and catalog on each preview/prepare. The
// deterministic UTC expiry keeps repeated prepares stable within the day.
// Never substitute a preview observation for a paid release price gate.
function draftConfiguration(env,s,now) {
  if (env?.OWNER_RUNPOD_CATALOG_DRAFT_ENABLED !== 'true') return readOwnerRunpodDraftConfiguration(env,now);
  const snapshot=s?.pool_observation;
  if (env.OWNER_RUNPOD_RELEASE_ENABLED==='true' || s?.owner_endpoint_access!=='verified' ||
      !Number.isSafeInteger(snapshot?.observed_at) || snapshot.observed_at>now || now-snapshot.observed_at>60 ||
      (snapshot.worker_budget_matches!==true && snapshot.initialization_assumption_only!==true) ||
      snapshot.eligible_count!==1 || snapshot.observed_gpu_profile!==env.OWNER_RUNPOD_GPU_PROFILE ||
      !/^sha256:[a-f0-9]{64}$/.test(snapshot.owner_image_digest||'') ||
      env.OWNER_RUNPOD_WORKER_IMAGE!=='ghcr.io/unjuno/gpu-control-runpod-owner@'+snapshot.owner_image_digest ||
      !Number.isSafeInteger(snapshot.max_observed_hourly_microusd) || snapshot.max_observed_hourly_microusd<=0 ||
      snapshot.max_observed_hourly_microusd>Number(env.OWNER_RUNPOD_MAX_HOURLY_MICROUSD)) return null;
  return readOwnerRunpodDraftConfiguration({...env,
    OWNER_RUNPOD_PRICE_EVIDENCE_EXPIRES_AT:String((Math.floor(now/86400)+1)*86400)},now);
}

/** Build an inspectable exact draft; no provider call or admission is implied. */
export function buildOwnerRunpodDraft(env,preview,now=Math.floor(Date.now()/1000),requestedExposure) {
  const s=preview?.machine_state, config=draftConfiguration(env,s,now), m=s?.manifest;
  const runtime=s?.requested_runtime_seconds??300, ceiling=s?.requested_max_cost_microusd??1_000_000;
  if (!config || preview?.blocking_reason!=='OWNER_RUNPOD_ADAPTER_NOT_READY' || s?.provider!=='runpod_gpu' ||
      !s.source_readiness?.ready || !/^[a-f0-9]{32}$/.test(s.registration_id||'') ||
      !/^[a-f0-9]{32}$/.test(s.execution_spec_id||'') || !/^[a-f0-9]{40}$/.test(s.commit||'') ||
      !/^[a-f0-9]{64}$/.test(s.manifest_sha256||'') || !/^[a-f0-9]{64}$/.test(s.dependency_lock?.sha256||'') ||
      typeof s.repository!=='string' || !m || m.schema_version!==1 || m.python_version!=='3.12' ||
      !['train','evaluate'].includes(m.task) || !validRunpodProfiles(m.gpu_profiles) || !m.gpu_profiles.includes(config.gpuProfile) ||
      m.arguments!==undefined && (!Array.isArray(m.arguments) || m.arguments.some(x=>typeof x!=='string')) ||
      typeof m.entrypoint!=='string' || m.dependencies_lock!==s.dependency_lock.path ||
      !Number.isSafeInteger(runtime) || runtime<120 || runtime>3000 ||
      !Number.isSafeInteger(ceiling) || ceiling<1 || ceiling>1_000_000) return null;
  const billedSeconds=ownerRunpodTtlSeconds(runtime)+RUNPOD_WORKER_IDLE_TIMEOUT_SECONDS;
  const estimate=Math.ceil(config.hourlyMicrousd*billedSeconds/3600);
  if (!Number.isSafeInteger(estimate) || estimate<1 || estimate>ceiling) return null;
  const staging=ownerTrainingExecutionConfig(env);
  const stageImage=env.OWNER_RUNPOD_STAGE_IMAGE_ID;
  const stagingKnown=typeof stageImage==='string' && /^im-[A-Za-z0-9]{8,128}$/.test(stageImage) &&
    Number.isSafeInteger(staging.staging_hourly_microusd) && staging.staging_hourly_microusd>0 &&
    staging.staging_hourly_microusd<=1_000_000_000 && Number.isSafeInteger(staging.quote_expires_at) &&
    staging.quote_expires_at>now && staging.quote_expires_at<=now+30*86400;
  const stagingEstimate=stagingKnown ? Math.ceil(staging.staging_hourly_microusd*OWNER_RUNPOD_PREPARATION_SECONDS/3240) : null;
  if (stagingKnown && (!Number.isSafeInteger(stagingEstimate) || estimate+stagingEstimate>ceiling)) return null;
  const plan={execution_kind:'owner_selected_python',provider:'runpod_gpu',registration_id:s.registration_id,
    execution_spec_id:s.execution_spec_id,repository:s.repository,commit:s.commit,control_plane_sha:config.controlPlaneSha,
    manifest:m,manifest_sha256:s.manifest_sha256,lock_sha256:s.dependency_lock.sha256,
    ...(s.experiment_overlay ? {experiment_overlay:s.experiment_overlay} : {}),
    dependencies_lock:m.dependencies_lock,command:['python',m.entrypoint,...(m.arguments||[])],
    image:config.image,image_digest:config.image.slice(config.image.lastIndexOf('@')+1),
    provider_resource_id:config.endpointId,gpu_profile:config.gpuProfile,gpu_count:1,runtime_seconds:runtime,
    max_cost_microusd:ceiling,configured_max_hourly_microusd:config.hourlyMicrousd,
    estimated_provider_cost_microusd:estimate,estimated_billable_seconds:billedSeconds,
    staging_image_id:stagingKnown ? stageImage : null,
    staging_hourly_microusd:stagingKnown ? staging.staging_hourly_microusd : null,
    staging_quote_expires_at:stagingKnown ? staging.quote_expires_at : null,
    staging_max_seconds:OWNER_RUNPOD_PREPARATION_SECONDS,estimated_staging_cost_microusd:stagingEstimate,
    estimated_total_compute_microusd:stagingKnown ? estimate+stagingEstimate : null,
    quote_expires_at:config.quoteExpiresAt,
    price_source:env.OWNER_RUNPOD_CATALOG_DRAFT_ENABLED==='true'?'catalog_estimate':'operator_configured_maximum',
    release_bound:false,
    provider_charge_hard_capped:false,paid:true,paid_fallback_allowed:false};
  const funding=ownerRunpodFunding(env,plan,now,requestedExposure);
  return funding ? {...plan,funding,release_bound:true,provider_charge_hard_capped:funding.scope!==PREPAID_SCOPE} : plan;
}

// Old drafts have no release binding. Never upgrade them when settings change.
export function matchesRunpodRelease(env,plan,now=Math.floor(Date.now()/1000)) {
  if (env?.OWNER_RUNPOD_RELEASE_ENABLED!=='true' || env.OWNER_RUNPOD_CATALOG_DRAFT_ENABLED==='true' ||
      !matchesRunpodFunding(env,plan,now)) return false;
  const current=readOwnerRunpodDraftConfiguration(env,now);
  const staging=ownerTrainingExecutionConfig(env);
  return Boolean(current && plan.quote_expires_at===current.quoteExpiresAt &&
    plan.staging_image_id===env.OWNER_RUNPOD_STAGE_IMAGE_ID &&
    plan.staging_hourly_microusd===staging.staging_hourly_microusd &&
    plan.staging_quote_expires_at===staging.quote_expires_at && plan.staging_quote_expires_at>now &&
    plan.configured_max_hourly_microusd===current.hourlyMicrousd && plan.image===current.image &&
    plan.provider_resource_id===current.endpointId && plan.gpu_profile===current.gpuProfile &&
    plan.control_plane_sha===current.controlPlaneSha);
}
