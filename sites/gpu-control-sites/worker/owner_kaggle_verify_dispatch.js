import { advanceOwnerProviderOperation } from './owner_provider_claims.js';
import { ownerProviderBindingDigest } from './owner_provider_dispatch.js';
import { beginKaggleDatasetVerification, claimKaggleDatasetVerification,
  recordKaggleVerificationObservation } from './owner_kaggle_verify_claim.js';

// Call only with the owner-bound approved plan and the descriptor restored
// from D1. An existing claim permits inspection, never a second Sandbox.
export async function progressKaggleDatasetVerification(db, identity, descriptor, send, inspect, {allowStart=true} = {}) {
  if (identity?.operation !== 'kaggle_dataset_create' || identity.datasetVersion !== null ||
      await ownerProviderBindingDigest(identity, descriptor) !== identity.bindingSha256)
    throw new Error('OWNER_PROVIDER_BINDING_INVALID');
  const {owner,runId,fingerprint,bindingSha256,datasetId,now}=identity;
  const receipt={owner,run_id:runId,fingerprint,binding_sha256:bindingSha256,
    dataset_id:datasetId,dataset_version:1,source_sha256:descriptor.source_sha256,
    wheelhouse_sha256:descriptor.wheelhouse_sha256};
  const claim=allowStart ? await claimKaggleDatasetVerification(db,identity)
    : await db.prepare(`SELECT state,0 AS created FROM owner_kaggle_dataset_verifications
        WHERE plan_id=? AND owner_id=? AND fingerprint=? AND binding_sha256=? AND dataset_id=? AND dataset_version=1`)
        .bind(runId,owner,fingerprint,bindingSha256,datasetId).first();
  if (!claim) return {state:'uncertain'};
  // A worker may stop after inserting the claim but before consuming it.
  // Resume that unsent claim with the same atomic transition. Concurrent
  // callers can observe claimed, but only one may advance it to sending.
  if (allowStart && claim.state === 'claimed') {
    if (!await beginKaggleDatasetVerification(db,identity)) return {state:'uncertain'};
    try {
      const response=await send({...receipt,issued_at:now,expires_at:now+30});
      if (response?.state === 'precreate_blocked')
        await recordKaggleVerificationObservation(db,identity,descriptor,response);
    } catch { /* The durable sending fence forbids resending after a timeout. */ }
    return {state:'uncertain'};
  }
  if (claim.state === 'sending') {
    try {
      const response=await inspect(receipt);
      await recordKaggleVerificationObservation(db,identity,descriptor,response);
    } catch { /* The same receipt can be inspected again; it cannot create. */ }
  }
  const row=await db.prepare(`SELECT state,sandbox_stopped_at FROM owner_kaggle_dataset_verifications
    WHERE plan_id=? AND owner_id=? AND fingerprint=? AND binding_sha256=? AND dataset_id=?
      AND dataset_version=1`).bind(runId,owner,fingerprint,bindingSha256,datasetId).first();
  if (row?.state !== 'verified') return {state:'uncertain',
    ...(row?.state === 'uncertain' && row.sandbox_stopped_at !== null ? {phase:'verification_stopped_unverified'} : {})};
  const completed=await advanceOwnerProviderOperation(db,identity,'completed',1);
  // A concurrent status can already have advanced this same claim. The caller
  // reloads it on the next request rather than guessing its provider state.
  return completed ? {state:'completed',version:1} : {state:'uncertain'};
}
