import { getOwnerRunpodArtifactChunk } from './run_artifacts.js';

/** The owner-scoped D1 receipt determines both storage key and expected hash. */
export async function readOwnerRunpodArtifact(env,owner,args) {
  const row=await env.DB.prepare(`SELECT a.artifact_id,a.path,a.sha256,a.size_bytes,c.owner_binding_sha256
    FROM owner_runpod_artifacts a JOIN owner_runpod_execution_claims c
      ON c.plan_id=a.plan_id AND c.owner_id=a.owner_id AND c.plan_fingerprint=a.plan_fingerprint
    JOIN training_plans p ON p.id=a.plan_id AND p.owner_id=a.owner_id AND p.fingerprint=a.plan_fingerprint
    WHERE a.plan_id=? AND a.owner_id=? AND a.artifact_id=? AND a.state='ready'
      AND json_valid(p.plan_json) AND json_extract(p.plan_json,'$.provider')='runpod_gpu'`).bind(
        args.run_id,owner,args.artifact_id).first();
  if (!row) throw new Error('RESULT_NOT_READY');
  const expected={run_id:args.run_id,owner_binding_sha256:row.owner_binding_sha256,
    artifact_id:row.artifact_id,sha256:row.sha256,size_bytes:row.size_bytes};
  const key=`runpod/runs/${args.run_id}/${row.owner_binding_sha256}/${row.artifact_id}/${row.sha256}`;
  const chunk=await getOwnerRunpodArtifactChunk(env,{key,expected,offset:args.offset,maxBytes:args.max_bytes});
  let binary='';
  for(let i=0;i<chunk.bytes.length;i+=0x8000) binary+=String.fromCharCode(...chunk.bytes.subarray(i,i+0x8000));
  return {schema_version:2,status:'ok',human_summary:'RunPod成果物の一部です。全chunkを結合してサイズとSHA-256を照合してください。',
    machine_state:{run_id:args.run_id,artifact_id:row.artifact_id,path:row.path,offset:chunk.offset,next_offset:chunk.next_offset,
      eof:chunk.eof,size_bytes:chunk.size_bytes,sha256:chunk.sha256,data:btoa(binary),
      integrity:'unverified_until_full_file_sha256_matches'},
    next_allowed_actions:chunk.eof?[]:['training_artifact'],blocking_reason:null};
}

/** Do not guess if a run produced more than one possible checkpoint. */
export async function readOwnerRunpodCheckpoint(env,owner,args) {
  const query=await env.DB.prepare(`SELECT a.artifact_id,a.path FROM owner_runpod_artifacts a
    JOIN training_plans p ON p.id=a.plan_id AND p.owner_id=a.owner_id AND p.fingerprint=a.plan_fingerprint
    WHERE a.plan_id=? AND a.owner_id=? AND a.state='ready' AND json_valid(p.plan_json)
      AND json_extract(p.plan_json,'$.provider')='runpod_gpu' LIMIT 17`).bind(args.run_id,owner).all();
  const rows=query?.results;
  if (!Array.isArray(rows) || rows.length>16) throw new Error('RESULT_NOT_READY');
  const matches=rows.filter(row=>typeof row.path==='string' && /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(row.path));
  if (matches.length!==1) throw new Error('RESULT_NOT_READY');
  const result=await readOwnerRunpodArtifact(env,owner,{...args,artifact_id:matches[0].artifact_id});
  return {...result,human_summary:'RunPod checkpointの一部です。全chunkを結合してサイズとSHA-256を照合してください。',
    machine_state:{...result.machine_state,checkpoint_completeness:'unknown'},
    next_allowed_actions:result.machine_state.eof?[]:['training_checkpoint']};
}
