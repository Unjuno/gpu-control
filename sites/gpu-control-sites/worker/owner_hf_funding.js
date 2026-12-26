// Keep provider spend, reserved Modal credit and additional charges separate.
// A repository, an MCP argument and the quota response cannot enable funding.
export const HF_CONTROL_RESERVE = 100_000;
const sha = x => typeof x==='string' && /^[a-f0-9]{40}$/.test(x);

export function hfControlTerms(env) {
  if (!sha(env.OWNER_HF_ADAPTER_COMMIT)) return {staging_and_control_cost:'unknown'};
  return {staging_and_control_cost:'included_modal_credit',adapter_commit:env.OWNER_HF_ADAPTER_COMMIT,
    control_reservation_microusd:HF_CONTROL_RESERVE,additional_charge_cap_microusd:0};
}

export function hfControlMatches(env,plan) {
  if (env.OWNER_HF_ADAPTER_COMMIT===undefined)
    return !['control_reservation_microusd','additional_charge_cap_microusd','adapter_commit']
      .some(k=>Object.hasOwn(plan,k)) && plan.staging_and_control_cost==='unknown';
  return sha(env.OWNER_HF_ADAPTER_COMMIT) &&
    Object.entries(hfControlTerms(env)).every(([key,value])=>plan[key]===value);
}

export function hfControlCovered(plan,evidence,run,fp,now) {
  if (plan.control_reservation_microusd===undefined)
    return evidence.staging_and_control_cap_microusd===0 && !Object.hasOwn(evidence,'included_control');
  const credit=evidence.included_control;
  return plan.staging_and_control_cost==='included_modal_credit' && plan.additional_charge_cap_microusd===0 &&
    plan.control_reservation_microusd===HF_CONTROL_RESERVE &&
    sha(plan.adapter_commit) && credit?.adapter_commit===plan.adapter_commit &&
    credit.run_id===run && credit.plan_fingerprint===fp &&
    credit.no_automatic_top_up===true && credit.additional_charge_cap_microusd===0 &&
    credit.source==='modal_included_credit' && credit.workspace==='unjuno' &&
    Number.isSafeInteger(credit.available_after_reservations_microusd) &&
    credit.available_after_reservations_microusd>=HF_CONTROL_RESERVE &&
    Number.isSafeInteger(evidence.staging_and_control_cap_microusd) &&
    evidence.staging_and_control_cap_microusd===HF_CONTROL_RESERVE &&
    Number.isSafeInteger(credit.observed_at) && credit.observed_at<=now && now-credit.observed_at<=3600 &&
    Number.isSafeInteger(credit.expires_at) && credit.expires_at>now+120 &&
    credit.expires_at<=credit.observed_at+3600 &&
    Number.isSafeInteger(credit.covered_until) && credit.covered_until>=credit.expires_at+600 &&
    typeof credit.evidence_sha256==='string' && /^[0-9a-f]{64}$/.test(credit.evidence_sha256);
}
