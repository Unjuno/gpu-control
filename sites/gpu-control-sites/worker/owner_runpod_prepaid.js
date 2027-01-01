// A separately opted-in, one-dispatch prepaid account limit. A price quote,
// endpoint timeout or queue retry policy can never establish this boundary.
// The owner must still approve the resulting paid plan before dispatch.
export function validPrepaidInput(inputs,amount) {
  return amount===undefined || (inputs.provider==='runpod_gpu' && Number.isSafeInteger(amount) &&
    amount>0 && amount<=1_000_000_000 && Number.isSafeInteger(inputs.max_cost_microusd) &&
    amount>=inputs.max_cost_microusd && Number.isSafeInteger(inputs.runtime_seconds));
}

export const PREPAID_SCOPE='prepaid_account_once_v1';
const positive=x=>Number.isSafeInteger(x) && x>0;
const hash=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);

export function prepaidEvidence(record,env,plan,now,amount) {
  if (record?.scope!==PREPAID_SCOPE || !positive(amount) || amount>1_000_000_000 ||
      !hash(record.evidence_sha256) || !Number.isSafeInteger(now) ||
      record.provider_charge_hard_capped!==false || record.prepaid_only!==true ||
      record.auto_top_up!==false || record.overage_allowed!==false ||
      record.paid_fallback_allowed!==false || record.automatic_retries!=='provider_managed' ||
      record.outstanding_microusd!==0 || record.balance_microusd!==amount ||
      !positive(record.observed_at) || !positive(record.expires_at) ||
      record.observed_at>now || record.expires_at<=now ||
      record.expires_at-record.observed_at>3600 ||
      record.endpoint_id!==env.OWNER_RUNPOD_ENDPOINT_ID || record.endpoint_id!==plan.provider_resource_id ||
      record.image_digest!==plan.image_digest || plan.image!==env.OWNER_RUNPOD_WORKER_IMAGE ||
      plan.image!=='ghcr.io/unjuno/gpu-control-runpod-owner@'+record.image_digest ||
      record.gpu_profile!==plan.gpu_profile || plan.gpu_count!==1 ||
      plan.runtime_seconds!==record.runtime_seconds || plan.price_source!=='operator_configured_maximum' ||
      plan.repository!==record.repository || plan.commit!==record.commit ||
      !hash(record.manifest_sha256) || !hash(record.lock_sha256) ||
      record.manifest_sha256!==plan.manifest_sha256 || record.lock_sha256!==plan.lock_sha256 ||
      record.entrypoint!==plan.manifest?.entrypoint || record.task!==plan.manifest?.task ||
      record.stage_image!==plan.staging_image_id ||
      record.hourly_microusd!==plan.configured_max_hourly_microusd ||
      record.compute_reservation_microusd!==plan.max_cost_microusd ||
      !positive(plan.estimated_provider_cost_microusd) || !positive(plan.estimated_staging_cost_microusd) ||
      plan.estimated_total_compute_microusd!==plan.estimated_provider_cost_microusd+plan.estimated_staging_cost_microusd ||
      plan.estimated_total_compute_microusd>plan.max_cost_microusd || plan.max_cost_microusd>amount ||
      !positive(record.modal_included_remaining_microusd) || !positive(record.modal_control_margin_microusd) ||
      record.modal_control_margin_microusd<100000 ||
      record.modal_included_remaining_microusd<plan.estimated_staging_cost_microusd+record.modal_control_margin_microusd ||
      !positive(record.covered_until) ||
      record.covered_until<record.expires_at+plan.staging_max_seconds+plan.estimated_billable_seconds ||
      record.covered_until>plan.staging_quote_expires_at || record.covered_until>plan.quote_expires_at ||
      'large_input_worker_digest' in record || 'wheelhouse_limit_bytes' in record) return null;
  return {scope:PREPAID_SCOPE,evidence_sha256:record.evidence_sha256,observed_at:record.observed_at,
    expires_at:record.expires_at,covered_until:record.covered_until,
    maximum_prepaid_exposure_microusd:amount,compute_reservation_microusd:plan.max_cost_microusd,
    staging_microusd:plan.estimated_staging_cost_microusd,
    included_control_margin_microusd:record.modal_control_margin_microusd,
    additional_charge_cap_microusd:0,auto_top_up:false,overage_allowed:false,
    automatic_retries:'provider_managed',application_resubmissions:0};
}

// This structural check also works on a terminal plan after evidence expiry.
// Any new spend additionally requires matchesRunpodRelease against live config.
export function prepaidPlan(plan) {
  const f=plan?.funding;
  return f?.scope===PREPAID_SCOPE && plan.provider==='runpod_gpu' && plan.release_bound===true &&
    plan.provider_charge_hard_capped===false && plan.paid===true && plan.paid_fallback_allowed===false &&
    plan.price_source==='operator_configured_maximum' && hash(f.evidence_sha256) &&
    f.automatic_retries==='provider_managed' && f.application_resubmissions===0 &&
    f.auto_top_up===false && f.overage_allowed===false && f.additional_charge_cap_microusd===0 &&
    positive(f.maximum_prepaid_exposure_microusd) && f.maximum_prepaid_exposure_microusd<=1_000_000_000 &&
    positive(plan.max_cost_microusd) && f.maximum_prepaid_exposure_microusd>=plan.max_cost_microusd &&
    f.compute_reservation_microusd===plan.max_cost_microusd &&
    f.staging_microusd===plan.estimated_staging_cost_microusd;
}

export function prepaidNotice(plan) {
  if (!prepaidPlan(plan)) return '';
  const balance=(plan.funding.maximum_prepaid_exposure_microusd/1e6).toFixed(6);
  const reservation=(plan.max_cost_microusd/1e6).toFixed(6);
  return ` 前払い専用です。計算の予約枠は$${reservation}、RunPod残高の最大消費額は$${balance}です。`+
    'プロバイダーの自動再試行や起動、待機で予約枠を超える場合があります。自動入金・追加請求は許可しません。';
}

export function verifiedRunpodOffer(offer,plan) {
  if (offer?.provider_charge_hard_capped===true)
    return !plan || (plan.provider_charge_hard_capped===true && offer.evidence_sha256===plan.funding?.evidence_sha256);
  return offer?.provider_charge_hard_capped===false && offer?.funding_scope===PREPAID_SCOPE &&
    hash(offer.evidence_sha256) && positive(offer.maximum_prepaid_exposure_microusd) &&
    (!plan || (prepaidPlan(plan) && offer.evidence_sha256===plan.funding.evidence_sha256 &&
      offer.maximum_prepaid_exposure_microusd===plan.funding.maximum_prepaid_exposure_microusd));
}

// Fixed column names only. The atomic claim and final one-shot send use
// the same discriminator. Never upgrade an unsigned catalog estimate.
export function runpodFundingSql(col) {
  if (!['plan_json','p.plan_json'].includes(col)) throw new Error('INVALID_COLUMN');
  const val=name=>`json_extract(${col},'$.${name}')`;
  const kind=name=>`json_type(${col},'$.${name}')`;
  return `((${kind('provider_charge_hard_capped')}='true'
    AND ${kind('funding.scope')} IS NULL AND ${val('funding.automatic_retries')}=0
    AND ${val('funding.maximum_total_microusd')} BETWEEN
      COALESCE(${val('estimated_total_compute_microusd')},${val('estimated_provider_cost_microusd')}+${val('estimated_staging_cost_microusd')})
      AND ${val('max_cost_microusd')})
    OR ((${kind('provider_charge_hard_capped')}='false' AND ${val('funding.scope')}='${PREPAID_SCOPE}'
      AND ${val('price_source')}='operator_configured_maximum' AND ${kind('release_bound')}='true')
    AND (${kind('funding.auto_top_up')}='false' AND ${kind('funding.overage_allowed')}='false'
      AND ${val('funding.automatic_retries')}='provider_managed' AND ${val('funding.application_resubmissions')}=0)
    AND (${val('funding.additional_charge_cap_microusd')}=0
      AND ${val('funding.compute_reservation_microusd')}=${val('max_cost_microusd')}
      AND ${kind('funding.maximum_prepaid_exposure_microusd')}='integer'
      AND ${val('funding.maximum_prepaid_exposure_microusd')} BETWEEN ${val('max_cost_microusd')} AND 1000000000)))`;
}
