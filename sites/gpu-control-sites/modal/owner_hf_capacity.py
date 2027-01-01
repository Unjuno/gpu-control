"""Allocate short-lived, prechecked infrastructure coverage to an exact plan.

Only a trusted operator can publish observations to the private adapter journal.
No plan, chat input, quota probe or repository file can populate a window.
Window consumption does not authorize dispatch. Sites still checks the live
quota, owner, exact approval, budget, lease and single GPU claim.
"""
import hashlib
import json
import re

from owner_hf_review import REVIEW_FLAGS, checked_window, current_review

CONTROL_RESERVE = 100_000
_FLAGS = REVIEW_FLAGS
_AMOUNTS = ('verified_at', 'expires_at', 'covered_until', 'max_runs', 'max_seconds',
            'free_seconds', 'hf_prepaid_microusd', 'modal_included_microusd',
            'modal_limit_microusd', 'modal_metered_microusd', 'modal_billed_microusd',
            'outstanding_microusd', 'safety_margin_microusd', 'control_bound_microusd',
            'additional_charge_cap_microusd')
_FIELDS = {*_FLAGS, *_AMOUNTS, 'owner', 'workspace', 'adapter_commit', 'control_plane_sha',
           'space_revision', 'image_digest', 'evidence_sha256', 'scope'}


def capacity_key(build, now):
    # One immutable entry per deployment and UTC hour. No extending the
    # observation, replenishing spent slots or falling back to another build.
    return f'hf-capacity-v1:{build}:{now // 3600}'


def capacity_remaining(record, owner, build, now):
    """Return reviewed headroom only for this build and billing observation."""
    if (not isinstance(record, dict) or set(record) != _FIELDS or
            record['scope'] != 'owner_tensor_no_wheels_v1' or record['owner'] != owner or
            record['workspace'] != 'unjuno' or record['adapter_commit'] != build or
            not isinstance(build, str) or not re.fullmatch('[0-9a-f]{40}', build) or
            not isinstance(record['evidence_sha256'], str) or
            not re.fullmatch('[0-9a-f]{64}', record['evidence_sha256']) or
            any(record[k] is not True for k in _FLAGS) or
            any(type(record[k]) is not int or not 0 <= record[k] <= 9007199254740991 for k in _AMOUNTS) or
            not now // 3600 * 3600 <= record['verified_at'] <= now < now+120 <
                record['expires_at'] <= (now // 3600 + 1)*3600 or
            record['covered_until'] < record['expires_at']+600 or
            not 1 <= record['max_runs'] <= 5 or not 1 <= record['max_seconds'] <= 60 or
            record['free_seconds'] < record['max_seconds']*record['max_runs'] or
            record['hf_prepaid_microusd'] or record['modal_billed_microusd'] or
            record['additional_charge_cap_microusd'] or
            not 0 < record['control_bound_microusd'] <= CONTROL_RESERVE or
            record['safety_margin_microusd'] < CONTROL_RESERVE or
            not 0 < record['modal_limit_microusd'] <= record['modal_included_microusd']):
        return None
    headroom = (record['modal_limit_microusd'] - record['modal_metered_microusd']
                - record['outstanding_microusd'] - record['safety_margin_microusd'])
    return headroom if headroom >= record['max_runs'] * CONTROL_RESERVE else None


def bind_capacity(store, owner, plan, fingerprint, build, now, *, observe=None):
    """Run only on the authenticated release preflight for a validated v2 plan."""
    overlay = plan.get('experiment_overlay')
    lock = overlay.get('lock_text') if isinstance(overlay,dict) else None
    if (not isinstance(build, str) or not re.fullmatch('[a-f0-9]{40}', build) or
            plan.get('adapter_commit') != build or plan.get('control_reservation_microusd') != CONTROL_RESERVE or
            plan.get('staging_and_control_cost') != 'included_modal_credit' or
            type(plan.get('additional_charge_cap_microusd')) is not int or plan['additional_charge_cap_microusd'] or
            plan.get('checkpoint_source') is not None or plan['manifest'].get('python_version') != '3.12' or
            plan['manifest'].get('outputs') != ['metrics.json'] or
            plan['manifest'].get('kaggle_runtime_packages') is not None or
            lock not in ('# no additional wheels','# no additional wheels\n') or
            plan.get('lock_sha256') != hashlib.sha256(lock.encode()).hexdigest()):
        return None
    key = capacity_key(build, now)
    record = store.get(key)
    review_digest = None
    # An expired, malformed or exhausted manual allocation never falls
    # through to another funding source. Only a separately opted-in build
    # can use fresh observations, and only at exact-plan preflight.
    if record is None and observe is not None:
        fresh = checked_window(store, owner, plan, build, now, observe)
        if fresh is None:
            return None
        record, review_digest = fresh
        key = f'hf-interactive-v1:unjuno:{now//86400}'
    available = capacity_remaining(record, owner, build, now)
    if (available is None or plan['runtime_seconds'] > record['max_seconds'] or
            record['space_revision'] != plan['expected_space_revision'] or
            record['image_digest'] != plan['image_digest'] or
            record['control_plane_sha'] != plan['control_plane_sha']):
        return None
    run = plan['run_id']
    identity = {'run_id':run, 'plan_fingerprint':fingerprint, 'evidence_sha256':record['evidence_sha256']}
    # D1 independently enforces five mandatory checks per rolling 24h.
    # A daily journal ceiling cannot be reset by switching builds.
    slots = 5 if review_digest else record['max_runs']
    if available < slots * CONTROL_RESERVE:
        return None
    # A concurrent or interrupted check of this exact plan cannot take
    # a second daily slot even if metering or timestamps have changed.
    if review_digest and store.put(f'hf-interactive-plan-v1:{run}',fingerprint,skip_if_exists=True) is not True:
        return None
    for index in range(slots):
        slot = f'{key}:slot:{index}'
        if store.put(slot, identity, skip_if_exists=True) is not True and store.get(slot) != identity:
            continue
        # Retain the slot even on timeout or failed quota/admission. A lost
        # write may only converge on precisely the same per-run evidence.
        digest = hashlib.sha256(json.dumps([slot, identity], sort_keys=True).encode()).hexdigest()
        credit = dict(run_id=run, plan_fingerprint=fingerprint, adapter_commit=build,
                      source='modal_included_credit', workspace='unjuno', no_automatic_top_up=True,
                      available_after_reservations_microusd=available-index*CONTROL_RESERVE,
                      additional_charge_cap_microusd=0, observed_at=record['verified_at'],
                      expires_at=record['expires_at'], covered_until=record['covered_until'], evidence_sha256=digest)
        release = {k:record[k] for k in ('owner','verified_at','expires_at','space_revision',
                   'control_plane_sha','image_digest', *_FLAGS) if k != 'no_automatic_top_up'}
        release.update(provider_cost_cap_microusd=0, staging_and_control_cap_microusd=CONTROL_RESERVE,
                       included_control=credit)
        if review_digest:
            release['interactive_review_sha256'] = review_digest
        target = f'hf-release-v2:{run}:{fingerprint}'
        if store.put(target, release, skip_if_exists=True) is True or store.get(target) == release:
            return release
        return None
    return None


def coverage_status(store, owner, build, now):
    """Owner-only hints. No quota request, balance read, grant or provider job."""
    if not isinstance(build,str) or not re.fullmatch('[a-f0-9]{40}',build):
        return 'unknown'
    key = capacity_key(build, now)
    record = store.get(key)
    if record is None:
        if current_review(store, owner, build, now) is None:
            return 'review_required'
        if (now//3600+1)*3600 <= now+120:
            return 'hour_ending'
        key = f'hf-interactive-v1:unjuno:{now//86400}'
        slots = 5
        mode = 'live_checks_required'
    else:
        if capacity_remaining(record, owner, build, now) is None:
            return 'review_required'
        slots = record['max_runs']
        mode = 'window_checked_at_submit'
    return mode if any(store.get(f'{key}:slot:{i}') is None for i in range(slots)) else 'exhausted'
