// An operator may allow the owner to propose a distinct evaluation while
// two holds remain. Each submission still needs its own execution decision.
// No MCP input selects the exception, changes its expiry or retires a hold.
export function evaluationWindow(env,previous,now) {
  const raw=env.OWNER_KAGGLE_EVALUATION_WINDOW;
  if (typeof raw!=='string' || raw.length>320 || !Number.isSafeInteger(now) ||
      env.OWNER_KAGGLE_STOPPED_FENCE_ENABLED!=='true') return null;
  let v;
  try {v=JSON.parse(raw);} catch {return null;}
  const id=x=>typeof x==='string' && /^[a-f0-9]{32}$/.test(x);
  if (!v || Object.keys(v).sort().join(',')!=='completed,issued_at,previous,until' ||
      !id(previous) || v.previous!==previous || !id(v.completed) || v.completed===previous ||
      !Number.isSafeInteger(v.issued_at) || v.issued_at<=0 || v.issued_at>now ||
      !Number.isSafeInteger(v.until) || v.until<=now || v.until-v.issued_at>86400) return null;
  return v;
}

// Called from capabilities, prepare, submit and the atomic dispatch UPDATE.
// A notebook observation alone is insufficient. The provider receipt, exact
// source and stopped control resources must also agree. Nothing here confirms
// physical machine release, refunds a reservation or authorizes a retry.
export function evaluationEvidence(stop,window,now) {
  if (!window) return stop;
  if (!stop.cte || !Number.isSafeInteger(window.issued_at) || window.issued_at>now ||
      window.until<=now || window.until-window.issued_at>86400) return null;
  const cte=stop.cte+`, finished_evaluations AS MATERIALIZED (
    SELECT r.id,r.owner_id,r.dispatch_claimed_at,s.source_commit,
      json_extract(r.plan_json,'$.repository') AS repository,
      json_extract(r.plan_json,'$.manifest.entrypoint') AS file
    FROM training_plans r
    JOIN owner_kaggle_stage_stops s ON (s.plan_id,s.owner_id,s.fingerprint)=(r.id,r.owner_id,r.fingerprint)
    JOIN owner_provider_operation_claims c ON (c.plan_id,c.owner_id,c.fingerprint)=(r.id,r.owner_id,r.fingerprint)
      AND c.operation='kaggle_dataset_create' AND c.state='completed' AND c.provider_version=1
    JOIN owner_provider_operation_claims g ON (g.plan_id,g.owner_id,g.fingerprint)=(r.id,r.owner_id,r.fingerprint)
      AND g.operation='kaggle_kernel_push' AND g.state='completed' AND g.provider_version=1
      AND g.dataset_id=c.dataset_id AND g.dataset_version=c.provider_version
    JOIN owner_kaggle_sandboxes k ON (k.plan_id,k.owner_id,k.fingerprint,k.operation,k.binding_sha256)=
      (c.plan_id,c.owner_id,c.fingerprint,c.operation,c.binding_sha256)
    JOIN owner_kaggle_sandboxes t ON (t.plan_id,t.owner_id,t.fingerprint,t.operation,t.binding_sha256)=
      (g.plan_id,g.owner_id,g.fingerprint,g.operation,g.binding_sha256)
    JOIN owner_kaggle_kernel_observations h ON (h.plan_id,h.owner_id,h.fingerprint,h.binding_sha256,h.provider_version)=
      (g.plan_id,g.owner_id,g.fingerprint,g.binding_sha256,g.provider_version)
    WHERE (r.dispatch_rejection IS NULL AND r.cancelled_at IS NULL AND r.cancel_requested_at IS NULL
      AND s.source_commit=json_extract(r.plan_json,'$.commit')
      AND json_extract(r.plan_json,'$.provider')='kaggle'
      AND json_extract(r.plan_json,'$.execution_kind')='owner_selected_python')
      AND (json_extract(r.plan_json,'$.manifest.task')='evaluate'
      AND json_extract(r.plan_json,'$.manifest.outputs')='["metrics.json"]'
      AND json_type(r.plan_json,'$.checkpoint_source') IS NULL
      AND json_type(r.plan_json,'$.kaggle_runtime_packages') IS NULL
      AND json_type(r.plan_json,'$.kaggle_runtime_package_names') IS NULL
      AND json_type(r.plan_json,'$.dataset_verification_runtime_seconds') IS NULL)
      AND (json_extract(r.plan_json,'$.runtime_seconds')=120
      AND json_extract(r.plan_json,'$.gpu_count')=1
      AND json_extract(r.plan_json,'$.accelerator')='NvidiaTeslaT4'
      AND json_extract(r.plan_json,'$.provider_max_cost_microusd')=0
      AND json_type(r.plan_json,'$.paid_fallback_allowed')='false')
      AND (k.sandbox_id<>t.sandbox_id AND k.not_created_at IS NULL AND t.not_created_at IS NULL
        AND s.observed_at>=r.dispatch_claimed_at AND k.stopped_at>=s.observed_at
        AND t.stopped_at>=k.stopped_at AND h.provider_state='complete' AND h.observed_at BETWEEN t.stopped_at AND ?)
      AND CASE WHEN json_valid(r.provider_result_json) THEN
        (json_extract(r.provider_result_json,'$.state')='completed_gpu_unverified'
        AND json_extract(r.provider_result_json,'$.execution_kind')='owner_selected_python'
        AND json_type(r.provider_result_json,'$.exit_code')='integer'
        AND json_extract(r.provider_result_json,'$.exit_code')=0)
        AND (json_type(r.provider_result_json,'$.metrics.sha256')='text'
        AND length(json_extract(r.provider_result_json,'$.metrics.sha256'))=64
        AND json_extract(r.provider_result_json,'$.metrics.sha256') NOT GLOB '*[^a-f0-9]*'
        AND json_type(r.provider_result_json,'$.metrics.values')='object')
        ELSE 0 END
    ), reviewed_completion AS MATERIALIZED (
      SELECT e.owner_id,e.dispatch_claimed_at FROM finished_evaluations e
      JOIN mount_stop m ON m.owner_id=e.owner_id AND m.id<>e.id
      JOIN training_plans v ON v.id=m.id AND v.owner_id=m.owner_id
      WHERE e.id=? AND e.dispatch_claimed_at>=v.dispatch_claimed_at
    )`;
  return {...stop,cte,params:[...stop.params,now,window.completed],
    exclude:stop.exclude+` AND NOT EXISTS (SELECT 1 FROM finished_evaluations e
      WHERE e.owner_id=prior.owner_id AND e.id=prior.id)`,
    anchor:` AND EXISTS (SELECT 1 FROM reviewed_completion e WHERE e.owner_id=p.owner_id
      AND e.dispatch_claimed_at>=p.dispatch_claimed_at)`,
    independent:stop.independent+` AND NOT EXISTS (SELECT 1 FROM finished_evaluations e
      WHERE e.owner_id=q.owner_id AND e.repository=json_extract(q.plan_json,'$.repository') COLLATE NOCASE
        AND e.source_commit=json_extract(q.plan_json,'$.commit')
        AND e.file=json_extract(q.plan_json,'$.manifest.entrypoint'))`};
}
