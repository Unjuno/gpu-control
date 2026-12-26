import {largeRunpodInputs} from './owner_runpod_input_limits.js';
/** Configuration alone does not prove endpoint, isolation, or cleanup health. */
export function ownerRunpodPipelineConfigured(env) {
  const flags=['OWNER_RUNPOD_RELEASE_ENABLED','OWNER_RUNPOD_STAGE_ENABLED','OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED',
    'OWNER_RUNPOD_SOURCE_STATUS_ENABLED','OWNER_RUNPOD_DESCRIBE_ENABLED','OWNER_RUNPOD_UPLOAD_ENABLED',
    'OWNER_RUNPOD_GPU_SUBMIT_ENABLED','OWNER_RUNPOD_STATUS_ENABLED','OWNER_RUNPOD_CANCEL_ENABLED','OWNER_RUNPOD_RESULT_READ_ENABLED'];
  if (!env || flags.some(key=>env[key]!=='true') || typeof env.BUCKET?.put!=='function' || typeof env.BUCKET?.get!=='function' ||
      typeof env.BUCKET?.head!=='function' || typeof env.BUCKET?.delete!=='function' ||
      typeof env.BUCKET?.createMultipartUpload!=='function' || typeof env.BUCKET?.resumeMultipartUpload!=='function') return false;
  try {return typeof env.RUNPOD_STATE_KEY_B64==='string' && atob(env.RUNPOD_STATE_KEY_B64).length===32;}
  catch {return false;}
}

// A missing result table or cleanup callback would strand a paid job. Check
// the same storage contract during discovery, approval and the final claim.
// A migration is not itself permission to create provider resources.
export async function runpodStorageReadiness(db) {
  try {
    const row=await db.prepare(`SELECT
      SUM(type='table' AND name IN ('owner_runpod_source_stages','owner_runpod_input_descriptions',
        'owner_runpod_upload_stages','owner_runpod_execution_claims','owner_runpod_claim_credentials',
        'owner_runpod_inputs','owner_runpod_submissions','owner_runpod_multipart_uploads',
        'owner_runpod_multipart_parts','owner_runpod_artifacts','owner_runpod_input_cleanup')) AS required,
      SUM(type='trigger' AND name='owner_runpod_submission_observation') AS observation,
      SUM(type='table' AND name IN ('owner_runpod_inputs_v2','owner_runpod_input_cleanup_v2',
        'owner_runpod_multipart_uploads_v2','owner_runpod_multipart_parts_v2')) AS extended,
      SUM(type='trigger' AND name IN ('owner_runpod_inputs_v2_plan','owner_runpod_inputs_legacy_plan')) AS fences
      FROM sqlite_master WHERE name GLOB 'owner_runpod_*'`).first();
    if (!row || !['required','observation','extended','fences'].every(k=>Number.isSafeInteger(row[k])))
      return {standard:null,large:null};
    const standard=row.required===11 && row.observation===1;
    return {standard,large:standard && row.extended===4 && row.fences===2};
  } catch {return {standard:null,large:null};}
}

export async function runpodStorageReady(db,plan) {
  const readiness=await runpodStorageReadiness(db);
  return (largeRunpodInputs(plan)?readiness.large:readiness.standard)===true;
}
