"""Durable one-shot admission for a trusted checkpoint-export caller.

The caller must authenticate the signed owner request, verify the saved D1
export claim and budget reservation, and bind the plan and receipt before
entering this function. The store claim is an additional cross-process fence;
an ambiguous create is never retried here.
"""
from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request


def begin_export_once(*, owner, arguments, account, artifact_repo, store, launch):
    if not callable(launch) or not callable(getattr(store, 'put', None)):
        raise ValueError('invalid_export_control')
    validated = validate_kaggle_checkpoint_export_request(owner, arguments, account=account, artifact_repo=artifact_repo)
    binding = validated['export_binding']
    run_id, fingerprint = arguments['run_id'], arguments['plan_fingerprint']
    marker = {'owner': owner, 'run_id': run_id, 'plan_fingerprint': fingerprint,
              'binding_sha256': binding, 'state': 'claimed'}
    # The key uses the exact run, not the caller-supplied binding, so changing
    # the destination cannot open a second sender for an existing claim.
    if store.put('owner-kaggle-export:' + run_id, marker, skip_if_exists=True) is not True:
        return {'state': 'uncertain', **{key: marker[key] for key in
            ('owner', 'run_id', 'plan_fingerprint', 'binding_sha256')}}
    try:
        result = launch()
    except Exception:
        result = {'state': 'uncertain'}
    if not isinstance(result, dict) or result.get('state') not in ('running', 'uncertain'):
        result = {'state': 'uncertain'}
    response = {'state': result['state'], **{key: marker[key] for key in
                ('owner', 'run_id', 'plan_fingerprint', 'binding_sha256')}}
    sandbox_id = result.get('sandbox_id')
    if isinstance(sandbox_id, str):
        import re
        if re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id):
            response['sandbox_id'] = sandbox_id
    if response['state'] == 'running' and 'sandbox_id' not in response:
        response['state'] = 'uncertain'
    return response
