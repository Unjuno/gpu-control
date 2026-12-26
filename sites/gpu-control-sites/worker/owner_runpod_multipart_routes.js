import {RUNPOD_MAX_PARTS,RUNPOD_MAX_ARCHIVE,RUNPOD_SOURCE_BYTES,runpodInputTables} from './owner_runpod_input_limits.js';
import { loadOwnerRunpodClaimCredential } from './owner_runpod_claim_credentials.js';
import { beginOwnerRunpodMultipart,putOwnerRunpodMultipartPart,completeOwnerRunpodMultipart,RUNPOD_PART_BYTES }
  from './owner_runpod_multipart.js';

const h32=x=>typeof x==='string' && /^[a-f0-9]{32}$/.test(x);
const h64=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);

async function readPart(request,size) {
  if (!request.body || size<1 || size>RUNPOD_PART_BYTES) throw new Error('INVALID_PART');
  const output=new Uint8Array(size),reader=request.body.getReader();let offset=0;
  try {for (;;) {const {done,value}=await reader.read();if(done) break;
    if (!(value instanceof Uint8Array) || offset+value.length>size) {await reader.cancel();throw new Error('INVALID_PART');}
    output.set(value,offset);offset+=value.length;
  }} finally {reader.releaseLock();}
  if (offset!==size) throw new Error('INVALID_PART');
  return output;
}

/** Private, short-lived run credential only. Never an MCP tool. */
export async function handleOwnerRunpodMultipart(request,env,now=Math.floor(Date.now()/1000)) {
  const reply=(status,value={accepted:false})=>new Response(JSON.stringify(value),{status,headers:{
    'content-type':'application/json; charset=utf-8','cache-control':'no-store','x-content-type-options':'nosniff'}});
  if (env.OWNER_RUNPOD_STAGE_ENABLED!=='true') return new Response(null,{status:404});
  if (request.method!=='POST' || (request.headers.get('content-type')||'').split(';',1)[0].trim().toLowerCase()!=='application/octet-stream')
    return reply(403);
  let binding;
  try {
    const raw=request.headers.get('x-gpu-control-stage');
    if (!raw || raw.length>32768 || !/^[A-Za-z0-9_-]+$/.test(raw)) return reply(403);
    const decoded=atob(raw.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-raw.length%4)%4));
    const body=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(decoded,c=>c.charCodeAt(0))));
    if (!body || typeof body!=='object' || Array.isArray(body) || Object.keys(body).sort().join(',')!==
      'action,issued_at,kind,owner_binding_sha256,part_number,part_sha256,part_size,run_id,sha256,signature,size_bytes,worker_fingerprint,worker_plan' ||
      !['begin','part','complete'].includes(body.action) || !h32(body.run_id) || !h64(body.worker_fingerprint) ||
      !h64(body.owner_binding_sha256) || !h64(body.sha256) || !h64(body.signature) || !['source','wheelhouse'].includes(body.kind) ||
      !Number.isSafeInteger(body.size_bytes) || body.size_bytes<1 || body.size_bytes>(body.kind==='source'?RUNPOD_SOURCE_BYTES:RUNPOD_MAX_ARCHIVE) ||
      !Number.isSafeInteger(body.issued_at) || Math.abs(now-body.issued_at)>60 || !Number.isSafeInteger(body.part_number) ||
      !Number.isSafeInteger(body.part_size) || typeof body.part_sha256!=='string' ||
      (body.action==='part' ? !(body.part_number>=1 && body.part_number<=RUNPOD_MAX_PARTS && body.part_size>=1 &&
        body.part_size<=RUNPOD_PART_BYTES && h64(body.part_sha256)) :
        !(body.part_number===0 && body.part_size===0 && body.part_sha256==='')) ||
      request.headers.get('content-length')!==String(body.part_size)) return reply(403);
    binding=await loadOwnerRunpodClaimCredential(env.DB,body.run_id,env.RUNPOD_STATE_KEY_B64,now);
    if (!binding || !(binding.key instanceof Uint8Array) || binding.key.length!==32) return reply(403);
    const message=['gpu-control/runpod-owner-multipart/v1',body.action,body.run_id,body.worker_fingerprint,
      body.owner_binding_sha256,body.kind,String(body.size_bytes),body.sha256,String(body.part_number),
      String(body.part_size),body.part_sha256,String(body.issued_at)].join('\n');
    const key=await crypto.subtle.importKey('raw',binding.key,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    const signature=Uint8Array.from(body.signature.match(/../g),x=>parseInt(x,16));
    if (!await crypto.subtle.verify('HMAC',key,signature,new TextEncoder().encode(message))) return reply(403);
    if (body.size_bytes>runpodInputTables(binding.largeInputs).archive) return reply(403);
    const common={owner:binding.owner,largeInputs:binding.largeInputs,sizeBytes:body.size_bytes,runId:body.run_id,planFingerprint:binding.planFingerprint,
      workerFingerprint:body.worker_fingerprint,kind:body.kind,sha256:body.sha256};
    const result=body.action==='begin' ? await beginOwnerRunpodMultipart(env,{...common,workerPlan:body.worker_plan,
      ownerBindingSha256:body.owner_binding_sha256,now}) : body.action==='part'
      ? await putOwnerRunpodMultipartPart(env,{...common,partNumber:body.part_number,partSha256:body.part_sha256,
        bytes:await readPart(request,body.part_size)}) : await completeOwnerRunpodMultipart(env,common);
    return reply(200,{accepted:result.state!=='uncertain',...result});
  } catch {return reply(503);}
  finally {if (binding?.key instanceof Uint8Array) binding.key.fill(0);}
}
