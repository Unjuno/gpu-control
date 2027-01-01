"""Optional private review for interactive, one-shot ZeroGPU preflights.

This is a deployment and account-settings review, never a quota observation
or an execution grant. Nothing creates a review from a provider request.
"""
from datetime import datetime, timezone
import hashlib
import json
import re

from owner_hf_billing import empty_prepaid_account, modal_charges

REVIEW_FLAGS = ('private_space', 'security_reviewed', 'scratch_bounded', 'isolation_verified',
                'prepaid_extension_disabled', 'recovery_verified', 'cleanup_supported',
                'source_transport_verified', 'no_automatic_top_up')
_NUMBERS = {'cycle_start','cycle_end','reviewed_at','until','modal_limit_microusd',
            'modal_included_microusd','outstanding_microusd','safety_margin_microusd'}
_HASHES = {'adapter_commit':40,'control_plane_sha':40,'space_revision':40,
           'evidence_sha256':64, 'owner_approval_sha256':64}
_KEYS = {*REVIEW_FLAGS, *_NUMBERS, *_HASHES, 'scope', 'owner', 'workspace', 'image_digest'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def review_key(build):
    return f'hf-interactive-review-v1:{build}'


def cycle_review_key(build, now):
    """One immutable operator decision per UTC billing cycle and adapter build."""
    month = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m')
    return f'hf-interactive-review-v2:{build}:{month}'


def reviewed(record, owner, build, now):
    """Fail closed on stale approvals, unknown fields or rollover into a new cycle."""
    if (not isinstance(record,dict) or set(record) != _KEYS or
            record['scope'] != 'owner_interactive_tensor_30s_v1' or
            not isinstance(owner,str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}',owner) or
            record['owner'] != owner or record['workspace'] != 'unjuno' or record['adapter_commit'] != build or
            not isinstance(record['image_digest'],str) or
            not re.fullmatch('hf-python-sha256:[a-f0-9]{64}',record['image_digest']) or
            any(not isinstance(record[k],str) or not re.fullmatch(f'[a-f0-9]{{{n}}}',record[k])
                for k,n in _HASHES.items()) or
            any(record[k] is not True for k in REVIEW_FLAGS) or
            any(type(record[k]) is not int or not 0 <= record[k] <= 9007199254740991 for k in _NUMBERS)):
        return False
    dt = datetime.fromtimestamp(now,timezone.utc)
    start = datetime(dt.year,dt.month,1,tzinfo=timezone.utc)
    end = datetime(dt.year+(dt.month==12),dt.month%12+1,1,tzinfo=timezone.utc)
    return (record['cycle_start']==int(start.timestamp()) and record['cycle_end']==int(end.timestamp()) and
            record['cycle_start'] <= record['reviewed_at'] <= now < now+720 < record['until'] <= record['cycle_end'] and
            0 < record['modal_limit_microusd'] <= record['modal_included_microusd'] <= 30_000_000 and
            record['safety_margin_microusd'] >= 1_000_000 and
            record['modal_limit_microusd'] >= record['outstanding_microusd']+record['safety_margin_microusd']+500_000)


def current_review(store, owner, build, now):
    key = review_key(build)
    value = store.get(cycle_review_key(build, now))
    # Keep pre-upgrade decisions readable through their own expiry. Never
    # override a new record (including a denied one) with a legacy decision.
    if value is None:
        value = store.get(key)
    if reviewed(value,owner,build,now) and store.get(key+':stopped') is None:
        return value
    return None


def current_measurements(record):
    # No caller-supplied host, credential, funding amount or quota. Quota is
    # checked separately by the adapter with the same private credential.
    import modal
    if not empty_prepaid_account():
        raise ValueError('unconfirmed_prepaid_account')
    workspace=modal.Workspace.from_context()
    workspace.hydrate()
    return modal_charges(workspace, cycle=(record['cycle_start'],record['cycle_end']))


def checked_window(store, owner, plan, build, now, observe):
    """Return ephemeral proof for this plan only. Never republish an hourly slot."""
    record = current_review(store,owner,build,now)
    if (not record or observe is None or (now//3600+1)*3600 <= now+120 or
            plan['runtime_seconds']>30 or
            record['space_revision']!=plan['expected_space_revision'] or
            record['image_digest']!=plan['image_digest'] or record['control_plane_sha']!=plan['control_plane_sha']):
        return None
    secs = observe(plan)
    if type(secs) is not int or not plan['runtime_seconds'] <= secs <= 315360000:
        return None
    charges = current_measurements(record)
    window = {k:record[k] for k in ('owner','workspace','space_revision','adapter_commit',
              'image_digest','control_plane_sha','modal_included_microusd','modal_limit_microusd',
              'outstanding_microusd','safety_margin_microusd',*REVIEW_FLAGS)}
    window.update(scope='owner_tensor_no_wheels_v1', verified_at=now,
                  expires_at=min(now+480,record['until']-600,(now//3600+1)*3600),
                  covered_until=record['until'], max_runs=1, max_seconds=plan['runtime_seconds'],
                  free_seconds=secs, hf_prepaid_microusd=0, additional_charge_cap_microusd=0, **charges)
    window['evidence_sha256']=digest([digest(record),plan['run_id'],window])
    return window, digest(record)
