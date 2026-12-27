import {verifiedRunpodOffer} from './owner_runpod_prepaid.js';
import {runpodDispatchInventoryClear} from './owner_runpod_workers.js';
import { verifyOwnerRunpodEndpointAccess } from './owner_runpod_status_transport.js';
import { readOwnerRunpodOffer } from './owner_runpod_offer_reader.js';
import { createOwnerRunpodSender } from './owner_runpod_transport.js';
import { submitOwnerRunpodOnce } from './owner_runpod_submit_once.js';

/** Trusted dispatcher after owner authorization and verified input staging.
 * A quote is not a provider-side hard cap, and this is not an MCP endpoint.
 */
export async function submitVerifiedOwnerRunpod(env,{owner,runId,planFingerprint,envelope,fetchImpl=fetch,clock=Date.now}) {
  const offer=await readOwnerRunpodOffer(env,{owner,runId,planFingerprint,fetchImpl,clock});
  if (!verifiedRunpodOffer(offer)) return {state:'not_sent',offer};
  // CPU staging can outlast an earlier queue check. A fresh empty snapshot
  // supplements the atomic submission fence, never replaces it or proves cleanup.
  const queue=await verifyOwnerRunpodEndpointAccess(env,{fetchImpl,observeQueue:true,observeWorkers:true});
  if (!runpodDispatchInventoryClear(queue) || offer.expires_at<=Math.floor(clock()/1000)) return {state:'not_sent',offer};
  const send=createOwnerRunpodSender(env,{fetchImpl});
  const result=await submitOwnerRunpodOnce(env,{owner,runId,planFingerprint,endpointId:env.OWNER_RUNPOD_ENDPOINT_ID,
    envelope,now:Math.floor(clock()/1000),send,clock});
  return {...result,offer};
}
