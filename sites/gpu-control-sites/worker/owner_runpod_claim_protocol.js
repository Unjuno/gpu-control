import { claimOwnerRunpodExecution } from './owner_runpod_execution_claim.js';

const HEX32=/^[a-f0-9]{32}$/;
const HEX64=/^[a-f0-9]{64}$/;
const DOMAIN='gpu-control/runpod-owner-claim/v1';

/** Authenticated worker claim. This function does not create an HTTP route.
 * loadBinding must retrieve a protected, server-created binding by run ID;
 * it must never trust client-supplied owner identity or key material. */
export async function authenticateOwnerRunpodClaim(db, body, now, loadBinding) {
  const rejected={accepted:false};
  if (!body || typeof body !== 'object' || Array.isArray(body) ||
      Object.keys(body).sort().join(',') !== 'issued_at,owner_binding_sha256,run_id,signature,worker_fingerprint' ||
      !HEX32.test(body.run_id) || !HEX64.test(body.worker_fingerprint) ||
      !HEX64.test(body.owner_binding_sha256) || !HEX64.test(body.signature) ||
      !Number.isSafeInteger(body.issued_at) || !Number.isSafeInteger(now) ||
      now < 0 || Math.abs(now-body.issued_at)>60 || typeof loadBinding !== 'function') return rejected;
  let binding;
  try { binding=await loadBinding(body.run_id); } catch { return rejected; }
  if (!binding || typeof binding.owner !== 'string' || !HEX64.test(binding.planFingerprint) ||
      !(binding.key instanceof Uint8Array) || binding.key.length !== 32 ||
      !Number.isSafeInteger(binding.expiresAt) || now>=binding.expiresAt) {
    if (binding?.key instanceof Uint8Array) binding.key.fill(0);
    return rejected;
  }
  try {
    const bytes=new TextEncoder().encode([DOMAIN,body.run_id,body.worker_fingerprint,
      body.owner_binding_sha256,String(body.issued_at)].join('\n'));
    const signature=Uint8Array.from(body.signature.match(/../g), value=>parseInt(value,16));
    const key=await crypto.subtle.importKey('raw',binding.key,{name:'HMAC',hash:'SHA-256'},false,['verify']);
    if (!await crypto.subtle.verify('HMAC',key,signature,bytes)) return rejected;
    const accepted=await claimOwnerRunpodExecution(db,{owner:binding.owner,runId:body.run_id,
      planFingerprint:binding.planFingerprint,workerFingerprint:body.worker_fingerprint,
      ownerBindingSha256:body.owner_binding_sha256,now});
    return {accepted};
  } catch { return rejected; }
  finally { binding.key.fill(0); }
}
