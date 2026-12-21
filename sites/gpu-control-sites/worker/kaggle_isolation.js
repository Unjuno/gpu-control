// An owner-reviewed fingerprint narrows an unresolved lease, never releases it.
// Both dispatch and blocker lookup bind the prospective plan ID in D1.
export function isolatedKaggleLease(reservation, runId, now) {
  const fp=reservation?.isolatedKaggleFingerprint;
  if (typeof fp!=='string'||!/^[a-f0-9]{64}$/.test(fp)||
      reservation.source!=='owner_selected_training'||reservation.kind==='owner_kaggle_stage')
    return {sql:'',args:[]};
  return {args:[fp,runId,now,now,now],sql:`AND NOT EXISTS (
    SELECT 1 FROM training_plans q
    JOIN owner_kaggle_stage_stops s ON s.plan_id=p.id AND s.owner_id=p.owner_id AND s.fingerprint=p.fingerprint
    JOIN owner_provider_operation_claims d ON d.plan_id=p.id AND d.owner_id=p.owner_id AND d.fingerprint=p.fingerprint
      AND d.operation='kaggle_dataset_create' AND d.state='completed' AND d.provider_version=1
    JOIN owner_provider_operation_claims k ON k.plan_id=p.id AND k.owner_id=p.owner_id AND k.fingerprint=p.fingerprint
      AND k.operation='kaggle_kernel_push' AND k.state='sending' AND k.provider_version IS NULL
      AND k.dataset_id=d.dataset_id AND k.dataset_version=d.provider_version
    JOIN owner_kaggle_sandboxes ds ON ds.plan_id=p.id AND ds.owner_id=p.owner_id AND ds.fingerprint=p.fingerprint
      AND ds.operation=d.operation AND ds.binding_sha256=d.binding_sha256
    JOIN owner_kaggle_sandboxes ks ON ks.plan_id=p.id AND ks.owner_id=p.owner_id AND ks.fingerprint=p.fingerprint
      AND ks.operation=k.operation AND ks.binding_sha256=k.binding_sha256
    WHERE p.fingerprint=? AND q.id=? AND q.owner_id=p.owner_id AND q.id<>p.id
      AND s.observed_at BETWEEN p.dispatch_claimed_at AND ?
      AND ds.stopped_at BETWEEN s.observed_at AND ?
      AND ks.stopped_at BETWEEN ds.stopped_at AND ?
      AND ds.sandbox_id IS NOT NULL AND ks.sandbox_id IS NOT NULL AND ds.sandbox_id<>ks.sandbox_id
      AND ds.not_created_at IS NULL AND ks.not_created_at IS NULL
      AND p.provider_result_json IS NULL
      AND json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(p.plan_json,'$.provider')='kaggle'
      AND json_type(p.plan_json,'$.dataset_verification_runtime_seconds') IS NULL
      AND json_extract(p.plan_json,'$.commit')=s.source_commit
      AND json_extract(q.plan_json,'$.execution_kind')='owner_selected_python'
      AND json_extract(q.plan_json,'$.provider') IN ('modal','runpod_gpu','huggingface_space')
      AND json_type(q.plan_json,'$.checkpoint_source') IS NULL
      AND length(json_extract(q.plan_json,'$.commit'))=40
      AND json_extract(q.plan_json,'$.manifest.task') IN ('train','evaluate')
      AND (json_extract(q.plan_json,'$.commit')<>s.source_commit
        OR json_extract(q.plan_json,'$.manifest.task')<>json_extract(p.plan_json,'$.manifest.task')
        OR json_extract(q.plan_json,'$.manifest.entrypoint')<>json_extract(p.plan_json,'$.manifest.entrypoint'))
      AND NOT EXISTS (SELECT 1 FROM owner_kaggle_kernel_observations h WHERE h.plan_id=p.id)
  )`};
}
