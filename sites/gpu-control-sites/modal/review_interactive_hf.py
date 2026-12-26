"""Private operator-only command. No CLI action ever contacts a GPU.

Default to validating a current operator decision without writing it. Pass a
review on stdin only after explicit opt-in. The command is not in the image.
"""
import argparse
import json
import re
import sys
import time

from owner_hf_billing import _invalid, _unique_pairs, modal_charges
from owner_hf_capacity import CONTROL_RESERVE
from owner_hf_review import review_key, reviewed


def validate_decision(value, workspace, now):
    if (not isinstance(value,dict) or not reviewed(value,value.get('owner'),value.get('adapter_commit'),now) or
            now-value['reviewed_at']>300):
        raise ValueError('invalid_or_stale_decision')
    costs = modal_charges(workspace, cycle=(value['cycle_start'],value['cycle_end']))
    headroom = (value['modal_limit_microusd'] - costs['modal_metered_microusd']
                - value['safety_margin_microusd'] - value['outstanding_microusd'])
    if headroom < 5*CONTROL_RESERVE or not 0 < costs['control_bound_microusd'] <= CONTROL_RESERVE:
        raise ValueError('insufficient_headroom')


def record_once(store, value, workspace, now):
    validate_decision(value,workspace,now)
    key=review_key(value['adapter_commit'])
    if (store.get(key+':stopped') is not None or store.put(key,value,skip_if_exists=True) is not True or
            store.get(key)!=value or store.get(key+':stopped') is not None):
        raise ValueError('decision_unavailable')


def stop(store, build):
    if not isinstance(build,str) or not re.fullmatch('[a-f0-9]{40}',build):
        raise ValueError('invalid_build')
    key=review_key(build)
    if store.get(key) is None:
        raise ValueError('absent_review')
    store.put(key+':stopped',True,skip_if_exists=True)
    if store.get(key+':stopped') is not True:
        raise ValueError('stop_unconfirmed')


def main():
    import modal
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--publish',action='store_true')
    mode.add_argument('--stop',metavar='ADAPTER_COMMIT')
    args=parser.parse_args()
    workspace=modal.Workspace.from_context()
    workspace.hydrate()
    if workspace.name!='unjuno':
        raise ValueError('workspace_mismatch')
    if args.stop or args.publish:
        store=modal.Dict.from_name('gpu-control-provider-adapter-submissions',
                                   environment_name='main',create_if_missing=False)
    if args.stop:
        stop(store,args.stop)
        print('Review stopped. Preserve active and past execution records.')
        return
    raw=sys.stdin.buffer.read(8193)
    if len(raw)>8192:
        raise ValueError('oversized_decision')
    value=json.loads(raw,object_pairs_hook=_unique_pairs,parse_constant=_invalid)
    if args.publish:
        record_once(store,value,workspace,int(time.time()))
    else:
        validate_decision(value,workspace,int(time.time()))
    print(json.dumps({'published':args.publish,'until':value['until'],'dispatch_authorized':False}))


if __name__=='__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Unconfirmed. Inspect the private journal before any further action.') from None
