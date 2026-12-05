const RUNPOD_JOB_ID = /^[A-Za-z0-9_-]{4,128}$/;

/** Validate the provider-managed Serverless job ID used by RunPod API routes. */
export function isValidRunpodJobId(value) {
  return typeof value === "string" && RUNPOD_JOB_ID.test(value);
}
