// Notebook completion, control stop receipts and a provider snapshot of
// reserved time are independent. This never clears a dispatch or budget hold.
// Use the same eligibility query before the external read, in the atomic
// INSERT, and when serving history. Old or inconsistent databases fail closed.
const eligible = `
  SELECT p.id AS plan_id,p.owner_id,p.fingerprint,c.binding_sha256 AS dataset_binding,
         g.binding_sha256 AS kernel_binding,h.provider_version,h.observed_at AS kernel_observed_at,
         json_extract(p.provider_result_json,'$.metrics.sha256') AS metrics_sha256,
         s.sandbox_id AS stage_sandbox,k.sandbox_id AS dataset_sandbox,
         t.sandbox_id AS kernel_sandbox,v.sandbox_id AS verifier_sandbox
    FROM training_plans p
    JOIN owner_kaggle_stage_stops s ON (s.plan_id,s.owner_id,s.fingerprint)=(p.id,p.owner_id,p.fingerprint)
    JOIN owner_provider_operation_claims c ON (c.plan_id,c.owner_id,c.fingerprint)=(p.id,p.owner_id,p.fingerprint)
      AND c.operation='kaggle_dataset_create'
    JOIN owner_provider_operation_claims g ON (g.plan_id,g.owner_id,g.fingerprint)=(p.id,p.owner_id,p.fingerprint)
      AND g.operation='kaggle_kernel_push'
    JOIN owner_kaggle_sandboxes k ON (k.plan_id,k.owner_id,k.fingerprint,k.operation,k.binding_sha256)=
      (c.plan_id,c.owner_id,c.fingerprint,c.operation,c.binding_sha256)
    JOIN owner_kaggle_sandboxes t ON (t.plan_id,t.owner_id,t.fingerprint,t.operation,t.binding_sha256)=
      (g.plan_id,g.owner_id,g.fingerprint,g.operation,g.binding_sha256)
    JOIN owner_kaggle_kernel_observations h ON (h.plan_id,h.owner_id,h.fingerprint,h.binding_sha256,h.provider_version)=
      (g.plan_id,g.owner_id,g.fingerprint,g.binding_sha256,g.provider_version)
    LEFT JOIN owner_kaggle_dataset_verifications v ON v.plan_id=p.id
   WHERE p.owner_id=? AND p.id IN (SELECT value FROM json_each(?))
     AND p.dispatch_claimed_at IS NOT NULL AND p.dispatch_rejection IS NULL AND p.cancel_requested_at IS NULL
     AND json_valid(p.plan_json) AND json_valid(p.provider_observation_json) AND json_valid(p.provider_result_json)
     AND json_extract(p.plan_json,'$.provider')='kaggle'
     AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
     AND s.source_commit=json_extract(p.plan_json,'$.commit') AND length(s.sandbox_id)>0
     AND c.state='completed' AND g.state='completed' AND c.provider_version=1 AND g.provider_version=1
     AND g.dataset_id=c.dataset_id AND g.dataset_version=c.provider_version
     AND length(k.sandbox_id)>0 AND length(t.sandbox_id)>0 AND k.not_created_at IS NULL AND t.not_created_at IS NULL
     AND s.sandbox_id<>k.sandbox_id AND t.sandbox_id NOT IN (s.sandbox_id,k.sandbox_id)
     AND s.observed_at>=p.dispatch_claimed_at AND k.stopped_at>=s.observed_at AND t.stopped_at>=k.stopped_at
     AND ((v.plan_id IS NULL AND json_type(p.plan_json,'$.dataset_verification_runtime_seconds') IS NULL)
       OR ((v.owner_id,v.fingerprint,v.binding_sha256,v.dataset_id,v.dataset_version)=
            (c.owner_id,c.fingerprint,c.binding_sha256,c.dataset_id,1)
           AND v.state='verified' AND length(v.sandbox_id)>0 AND v.not_created_at IS NULL
           AND v.sandbox_id NOT IN (s.sandbox_id,k.sandbox_id,t.sandbox_id)
           AND v.verified_at=v.sandbox_stopped_at AND v.sandbox_stopped_at BETWEEN k.stopped_at AND t.stopped_at))
     AND h.provider_state='complete' AND h.observed_at>=t.stopped_at
     AND json_extract(p.provider_observation_json,'$.state')='cleanup_pending'
     AND json_extract(p.provider_observation_json,'$.kaggle_phase')='complete'
     AND json_type(p.provider_observation_json,'$.partial_result_reason') IS NULL
     AND json_extract(p.provider_result_json,'$.state')='completed_gpu_unverified'
     AND json_extract(p.provider_result_json,'$.execution_kind')='owner_selected_python'
     AND json_extract(p.provider_result_json,'$.exit_code')=0
     AND json_type(p.provider_result_json,'$.metrics.values')='object'
     AND length(json_extract(p.provider_result_json,'$.metrics.sha256'))=64
     AND json_extract(p.provider_result_json,'$.metrics.sha256') NOT GLOB '*[^a-f0-9]*'`;

export async function releaseCandidate(db,owner,run,fingerprint,now) {
  return db.prepare(`SELECT * FROM (${eligible}) WHERE fingerprint=? AND kernel_observed_at<=?`)
    .bind(owner,JSON.stringify([run]),fingerprint,now).first();
}

// Only the signed status reader calls this after checking the exact private
// version again and receiving an explicit zero (never a missing quota field).
export async function saveKaggleComputeReceipt(db,candidate,checkedAt) {
  const c=candidate;
  await db.prepare(`INSERT INTO owner_kaggle_compute_releases
      (plan_id,owner_id,fingerprint,dataset_binding,kernel_binding,provider_version,
       kernel_observed_at,metrics_sha256,reserved_gpu_seconds,checked_at)
    SELECT plan_id,owner_id,fingerprint,dataset_binding,kernel_binding,provider_version,
           kernel_observed_at,metrics_sha256,0,? FROM (${eligible}) e
    WHERE (fingerprint,dataset_binding,kernel_binding,provider_version,kernel_observed_at,metrics_sha256)=(?,?,?,?,?,?)
      AND (stage_sandbox,dataset_sandbox,kernel_sandbox)=(?,?,?) AND verifier_sandbox IS ?
    ON CONFLICT(plan_id,kernel_observed_at) DO NOTHING`)
    .bind(checkedAt,c.owner_id,JSON.stringify([c.plan_id]),c.fingerprint,c.dataset_binding,c.kernel_binding,
      c.provider_version,c.kernel_observed_at,c.metrics_sha256,c.stage_sandbox,c.dataset_sandbox,
      c.kernel_sandbox,c.verifier_sandbox).run();
}

export async function kaggleComputeReceipts(db,owner,runs) {
  if (!runs.length) return new Map();
  try {
    const {results}=await db.prepare(`SELECT r.plan_id,r.fingerprint,r.metrics_sha256,r.checked_at
      FROM (${eligible}) e JOIN owner_kaggle_compute_releases r
      USING(plan_id,owner_id,fingerprint,dataset_binding,kernel_binding,provider_version,kernel_observed_at,metrics_sha256)
      WHERE r.reserved_gpu_seconds=0 AND r.checked_at>=r.kernel_observed_at AND r.checked_at<=?`)
      .bind(owner,JSON.stringify(runs),Math.floor(Date.now()/1000)).all();
    return new Map(results.map(r=>[r.plan_id,r]));
  } catch { return new Map(); }
}

export function kaggleReleaseFields(receipt,fingerprint,result) {
  if (!receipt || !Number.isSafeInteger(receipt.checked_at) || receipt.fingerprint!==fingerprint ||
      result?.state!=='completed_gpu_unverified' || result?.metrics?.sha256!==receipt.metrics_sha256) return {};
  return {cleanup_state:'confirmed',resource_release_verified:true,
    cleanup_scope:'kaggle_gpu_reservation_and_control_sandboxes',compute_cleanup_state:'confirmed',
    control_cleanup_state:'confirmed',release_checked_at:receipt.checked_at,
    gpu_reserved_seconds_at_check:0,storage_cleanup_state:'not_checked',resubmit_allowed:false};
}
