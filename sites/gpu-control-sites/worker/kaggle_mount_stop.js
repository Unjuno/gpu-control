// A stopped control worker is not proof of GPU cleanup. This review can
// isolate one validation failure for unrelated work. It cannot resend a
// ticket, change a receipt, release money or select an execution plan.
export function reviewedMountStop(raw, now) {
  const empty={cte:'',params:[],exclude:'',independent:'',hint:''};
  if (typeof raw!=='string'||raw.length>768||!Number.isSafeInteger(now)) return empty;
  let v;
  try { v=JSON.parse(raw); } catch {return empty;}
  if (!v || Object.keys(v).sort().join(',')!=='exit_code,fingerprint,image,observed_at,run,sandbox' ||
      typeof v.run!=='string' || !/^[0-9a-f]{32}$/.test(v.run) ||
      typeof v.fingerprint!=='string'||!/^[0-9a-f]{64}$/.test(v.fingerprint) ||
      typeof v.sandbox!=='string'||!/^sb-[A-Za-z0-9]{8,128}$/.test(v.sandbox) ||
      typeof v.image!=='string'||!/^im-[A-Za-z0-9]{8,128}$/.test(v.image) ||
      v.exit_code!==80 || !Number.isSafeInteger(v.observed_at) || v.observed_at<=0 || v.observed_at>now) return empty;
  return {
    params:[v.run,v.fingerprint,v.image,v.sandbox,v.observed_at],
    cte:`mount_stop AS MATERIALIZED (
      SELECT r.id,r.owner_id,r.fingerprint,json_extract(r.plan_json,'$.commit') AS source_sha,
        json_extract(r.plan_json,'$.image_digest') AS image,
        json_extract(r.plan_json,'$.manifest.entrypoint') AS file
      FROM training_plans r
      JOIN owner_kaggle_stage_stops s ON (s.plan_id,s.owner_id,s.fingerprint)=(r.id,r.owner_id,r.fingerprint)
      JOIN owner_provider_operation_claims d ON (d.plan_id,d.owner_id,d.fingerprint)=(r.id,r.owner_id,r.fingerprint)
        AND d.operation='kaggle_dataset_create' AND d.state='completed' AND d.provider_version=1
      JOIN owner_provider_operation_claims k ON (k.plan_id,k.owner_id,k.fingerprint)=(r.id,r.owner_id,r.fingerprint)
        AND k.operation='kaggle_kernel_push' AND k.state='sending' AND k.provider_version IS NULL
        AND k.dataset_id=d.dataset_id AND k.dataset_version=d.provider_version
      JOIN owner_kaggle_sandboxes ds ON (ds.plan_id,ds.owner_id,ds.fingerprint,ds.operation,ds.binding_sha256)=
        (d.plan_id,d.owner_id,d.fingerprint,d.operation,d.binding_sha256)
      JOIN owner_kaggle_sandboxes ks ON (ks.plan_id,ks.owner_id,ks.fingerprint,ks.operation,ks.binding_sha256)=
        (k.plan_id,k.owner_id,k.fingerprint,k.operation,k.binding_sha256)
      WHERE (r.id=? AND r.fingerprint=? AND r.dispatch_claimed_at IS NOT NULL
        AND r.dispatch_rejection IS NULL AND r.cancelled_at IS NULL AND r.cancel_requested_at IS NULL
        AND r.provider_result_json IS NULL AND r.cleanup_confirmed_at IS NULL)
        AND (json_extract(r.plan_json,'$.provider')='kaggle'
          AND json_extract(r.plan_json,'$.execution_kind')='owner_selected_python'
          AND json_extract(r.plan_json,'$.manifest.task')='evaluate'
          AND json_extract(r.plan_json,'$.commit')=s.source_commit
          AND json_extract(r.plan_json,'$.image_digest')=?
          AND json_type(r.plan_json,'$.dataset_verification_runtime_seconds') IS NULL
          AND json_type(r.plan_json,'$.checkpoint_source') IS NULL)
        AND (ks.sandbox_id=? AND ds.sandbox_id<>ks.sandbox_id
          AND ds.not_created_at IS NULL AND ks.not_created_at IS NULL
          AND s.observed_at>=r.dispatch_claimed_at AND ds.stopped_at>=s.observed_at
          AND ks.stopped_at BETWEEN ds.stopped_at AND ?
          AND ks.sender_stage='validate' AND ks.sender_http_status IS NULL)
        AND NOT EXISTS(SELECT 1 FROM owner_kaggle_kernel_observations o WHERE o.plan_id=r.id)
    )`,
    // The original hold remains in the query. Any other later dispatch,
    // even one already finished, still consumes the one evaluation.
    exclude:` AND NOT EXISTS (SELECT 1 FROM mount_stop m WHERE m.id=prior.id AND m.owner_id=prior.owner_id)`,
    independent:` AND NOT EXISTS (SELECT 1 FROM mount_stop m WHERE m.owner_id=q.owner_id AND
      (m.source_sha=json_extract(q.plan_json,'$.commit') OR m.file=json_extract(q.plan_json,'$.manifest.entrypoint')
       OR m.image=json_extract(q.plan_json,'$.image_digest')))`,
    hint:` AND NOT EXISTS (SELECT 1 FROM mount_stop m WHERE m.owner_id=p.owner_id AND
      (m.source_sha=? OR m.file=? OR m.image=?))`,
  };
}
