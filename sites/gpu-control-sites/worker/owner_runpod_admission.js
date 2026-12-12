/** Configuration alone does not prove endpoint, isolation, or cleanup health. */
export function ownerRunpodPipelineConfigured(env) {
  const flags=['OWNER_RUNPOD_RELEASE_ENABLED','OWNER_RUNPOD_STAGE_ENABLED','OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED',
    'OWNER_RUNPOD_SOURCE_STATUS_ENABLED','OWNER_RUNPOD_DESCRIBE_ENABLED','OWNER_RUNPOD_UPLOAD_ENABLED',
    'OWNER_RUNPOD_GPU_SUBMIT_ENABLED','OWNER_RUNPOD_STATUS_ENABLED','OWNER_RUNPOD_CANCEL_ENABLED','OWNER_RUNPOD_RESULT_READ_ENABLED'];
  if (!env || flags.some(key=>env[key]!=='true') || typeof env.BUCKET?.put!=='function' || typeof env.BUCKET?.get!=='function' ||
      typeof env.BUCKET?.createMultipartUpload!=='function' || typeof env.BUCKET?.resumeMultipartUpload!=='function') return false;
  try {return typeof env.RUNPOD_STATE_KEY_B64==='string' && atob(env.RUNPOD_STATE_KEY_B64).length===32;}
  catch {return false;}
}
