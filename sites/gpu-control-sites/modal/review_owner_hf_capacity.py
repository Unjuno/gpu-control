"""Local operator tool. Read a reviewed deployment and account snapshot on stdin.

This file is excluded from the provider image. Never accept the snapshot from
chat, a repository manifest or the public Site. Inspect the private host and
both providers first. No write unless --publish was supplied explicitly.
"""
import argparse
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
import re
import sys
import time

from owner_hf_capacity import capacity_key, capacity_remaining


def _micros(amount):
    return int((Decimal(str(amount))*1_000_000).to_integral_value(rounding=ROUND_CEILING))


def materialize(review, workspace, now):
    """Recheck the live Modal account. The original observation never renews."""
    if (not isinstance(review,dict) or workspace.name != 'unjuno' or
            not isinstance(review.get('owner'),str) or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}',review['owner']) or
            any(not isinstance(review.get(k),str) or not re.fullmatch('[a-f0-9]{40}',review[k])
                for k in ('adapter_commit','control_plane_sha','space_revision')) or
            not isinstance(review.get('image_digest'),str) or
            not re.fullmatch('hf-python-sha256:[a-f0-9]{64}',review['image_digest']) or
            not isinstance(review.get('evidence_sha256'),str) or
            not re.fullmatch('[a-f0-9]{64}',review['evidence_sha256']) or
            type(review.get('verified_at')) is not int or not 0 <= now-review['verified_at'] <= 300 or
            any(k in review for k in ('modal_metered_microusd','modal_billed_microusd','control_bound_microusd'))):
        raise ValueError('invalid_review')
    bill=workspace.billing.summary()
    rates=workspace.billing.rates()
    cpu,memory,egress=[Decimal(str(rates[k])) for k in ('cpu_hour_cost','mem_gib_hour_cost','egress_gib_cost')]
    if cpu<=0 or memory<=0 or egress<0 or bill.billed_cost!=0 or bill.metered_cost<0:
        raise ValueError('coverage_unverified')
    # The reviewed receiver profile allows at most five control invocations,
    # each bounded by startup, request and scaledown. Reserve total transfer
    # headroom independently from the no-wheel source limit.
    bound=(4*cpu+4*memory)*1250/3600+egress/4
    record=dict(review,modal_metered_microusd=_micros(bill.metered_cost),
                modal_billed_microusd=0,control_bound_microusd=_micros(bound))
    record['evidence_sha256']=hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()
    if capacity_remaining(record,record['owner'],record['adapter_commit'],now) is None:
        raise ValueError('incomplete_coverage')
    return record


def publish(store, record, now):
    if capacity_remaining(record,record['owner'],record['adapter_commit'],now) is None:
        raise ValueError('stale_coverage')
    key=capacity_key(record['adapter_commit'],now)
    if store.put(key,record,skip_if_exists=True) is not True or store.get(key)!=record:
        raise ValueError('slot_unavailable')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true')
    args=parser.parse_args()
    try:
        import modal
        review=json.loads(sys.stdin.buffer.read(8193))
        workspace=modal.Workspace.from_context()
        workspace.hydrate()
        record=materialize(review,workspace,int(time.time()))
        if args.publish:
            store=modal.Dict.from_name('gpu-control-provider-adapter-submissions',
                environment_name='main',create_if_missing=False)
            publish(store,record,int(time.time()))
        print(json.dumps({k:record[k] for k in ('max_runs','max_seconds','expires_at','control_bound_microusd')}
                         | {'published':args.publish}))
    except Exception:
        # A write may have succeeded before an interrupted readback.
        raise SystemExit('Capacity unavailable or unconfirmed. Inspect the existing hour before any retry.') from None


if __name__=='__main__':
    main()
