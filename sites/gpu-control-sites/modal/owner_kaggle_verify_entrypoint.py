"""Fixed read-only Dataset verifier; never executes the uploaded source.

The enclosing Sandbox must have a one-shot owner-bound grant, a dedicated
read-only personal Kaggle token or explicitly enabled short-lived control
credential, network restrictions and a hard runtime deadline.
The output is not proof that the Sandbox stopped or that GPU work ran.
"""
import contextlib
import json
import os
import re
import time

from owner_kaggle_live_readback import _DiscardOutput, verify_dataset_streamed
from owner_kaggle_metadata import make_owner_dataset_metadata
from owner_kaggle_provider import verify_private_dataset
from owner_kaggle_readback_entrypoint import _read_only_personal_scopes, _personal_ephemeral_admin


def verify_once(api, *, owner, run_id, source_sha256, wheelhouse_sha256, binding_sha256,
                runtime_seconds, max_total_bytes, verify=verify_dataset_streamed, clock=time.monotonic,
                allow_trusted_ephemeral_admin=False):
    dataset = make_owner_dataset_metadata(owner, run_id)['id']
    if (any(not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None
            for value in (source_sha256, wheelhouse_sha256, binding_sha256)) or
            type(runtime_seconds) is not int or not 30 <= runtime_seconds <= 600 or
            type(max_total_bytes) is not int or not 1 <= max_total_bytes <= 4 * 1024**3 + 64 * 1024**2):
        raise ValueError('invalid_kaggle_verifier')
    if (not _read_only_personal_scopes(api, owner) and not
            (allow_trusted_ephemeral_admin is True and _personal_ephemeral_admin(api, owner))):
        raise ValueError('read_only_scope_unverified')
    result = verify(api, owner=owner, run_id=run_id, version=1, source_sha256=source_sha256,
        wheelhouse_sha256=wheelhouse_sha256, deadline=clock() + runtime_seconds - 10,
        max_total_bytes=max_total_bytes, verify_private=lambda account, run: verify_private_dataset(api, account, run))
    if (not isinstance(result, dict) or result.get('state') != 'verified' or result.get('dataset_id') != dataset or
            result.get('version') != 1 or type(result.get('version')) is not int or result.get('private') is not True or
            result.get('status') != 'ready' or
            result.get('binding_verified') is not True or result.get('source_sha256') != source_sha256 or
            result.get('wheelhouse_sha256') != wheelhouse_sha256):
        raise ValueError('dataset_verification_invalid')
    return {'state':'verified', 'run_id':run_id, 'dataset_id':dataset, 'version':1,
            'source_sha256':source_sha256, 'wheelhouse_sha256':wheelhouse_sha256,
            'binding_sha256':binding_sha256}


def main():
    # SDK output can contain token-bearing URLs. Suppress it rather than log.
    with contextlib.redirect_stdout(_DiscardOutput()), contextlib.redirect_stderr(_DiscardOutput()):
        from kaggle.api.kaggle_api_extended import KaggleApi
        api = KaggleApi()
        api.authenticate()
        result = verify_once(api, owner=os.environ.get('GPU_CONTROL_KAGGLE_ACCOUNT'),
            run_id=os.environ.get('GPU_CONTROL_RUN_ID'), source_sha256=os.environ.get('GPU_CONTROL_SOURCE_SHA256'),
            wheelhouse_sha256=os.environ.get('GPU_CONTROL_WHEELHOUSE_SHA256'),
            binding_sha256=os.environ.get('GPU_CONTROL_BINDING_SHA256'),
            runtime_seconds=int(os.environ.get('GPU_CONTROL_VERIFY_RUNTIME_SECONDS', '0')),
            max_total_bytes=int(os.environ.get('GPU_CONTROL_VERIFY_MAX_BYTES', '0')),
            allow_trusted_ephemeral_admin=os.environ.get('GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN') == 'true')
    print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        print('{"state":"uncertain"}', flush=True)
        raise SystemExit(1) from None
