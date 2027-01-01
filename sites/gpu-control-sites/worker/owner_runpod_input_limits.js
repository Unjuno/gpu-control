// Resolve limits from the immutable approved plan. Neither MCP arguments,
// mutable endpoint settings nor an upload header select the receipt tables.
export const RUNPOD_PART_BYTES=8*1024**2;
export const RUNPOD_SOURCE_BYTES=68*1024**2;
export const RUNPOD_LARGE_WHEELS=4*1024**3;
export const RUNPOD_MAX_ARCHIVE=RUNPOD_LARGE_WHEELS+1024**2;
export const RUNPOD_MAX_PARTS=Math.ceil(RUNPOD_MAX_ARCHIVE/RUNPOD_PART_BYTES);

export function largeRunpodInputs(plan) {
  return plan?.provider==='runpod_gpu' && plan.release_bound===true && plan.provider_charge_hard_capped===true &&
    typeof plan.image_digest==='string' && /^sha256:[0-9a-f]{64}$/.test(plan.image_digest) &&
    plan.funding?.large_input_worker_digest===plan.image_digest &&
    plan.funding?.wheelhouse_limit_bytes===RUNPOD_LARGE_WHEELS;
}

const legacy=Object.freeze({inputs:'owner_runpod_inputs',cleanup:'owner_runpod_input_cleanup',
  uploads:'owner_runpod_multipart_uploads',parts:'owner_runpod_multipart_parts',
  wheels:2*1024**3,archive:2*1024**3+1024**2});
const extended=Object.freeze({inputs:'owner_runpod_inputs_v2',cleanup:'owner_runpod_input_cleanup_v2',
  uploads:'owner_runpod_multipart_uploads_v2',parts:'owner_runpod_multipart_parts_v2',
  wheels:RUNPOD_LARGE_WHEELS,archive:RUNPOD_MAX_ARCHIVE});

// Only these compile-time constants are interpolated into SQL.
export const runpodInputTables=large=>large===true ? extended : legacy;
export const runpodInputLimits=plan=>runpodInputTables(largeRunpodInputs(plan));
