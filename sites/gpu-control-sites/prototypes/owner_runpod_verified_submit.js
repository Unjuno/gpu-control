import { readOwnerRunpodOffer } from '../worker/owner_runpod_offer_reader.js';
import { createOwnerRunpodSender } from './owner_runpod_transport.js';
import { submitOwnerRunpodOnce } from './owner_runpod_submit_once.js';

/** Trusted dispatcher after owner authorization and verified input staging.
 * A quote is not a provider-side hard cap, and this is not an MCP endpoint.
 */
export async function submitVerifiedOwnerRunpod(env,{owner,runId,planFingerprint,envelope,fetchImpl=fetch,clock=Date.now}) {
  const offer=await readOwnerRunpodOffer(env,{owner,runId,planFingerprint,fetchImpl,clock});
  const send=createOwnerRunpodSender(env,{fetchImpl});
  const result=await submitOwnerRunpodOnce(env,{owner,runId,planFingerprint,endpointId:env.OWNER_RUNPOD_ENDPOINT_ID,
    envelope,now:Math.floor(clock()/1000),send});
  return {...result,offer};
}
