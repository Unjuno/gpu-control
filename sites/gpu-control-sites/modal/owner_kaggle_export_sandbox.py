"""Launch one fixed checkpoint export after an authenticated durable claim.

This primitive is not a public route. The caller must verify the owner, reserve
the cost, persist a one-shot claim before calling, and reconcile an ambiguous
creation without calling again. The Sandbox expires even if the caller dies.
"""
import json
import re

from owner_kaggle_adapter_readback import validate_kaggle_checkpoint_export_request
from owner_kaggle_export_sender import export_sender_identity

_DOMAINS = ['api.kaggle.com', 'www.kaggle.com', 'www.kaggleusercontent.com',
            'huggingface.co', 'cas-server.xethub.hf.co', 'transfer.xethub.hf.co',
            'cas-server.xethub-eu.hf.co', 'transfer.xethub-eu.hf.co',
            'us.aws.cdn.hf.co', 'us.gcp.cdn.hf.co', 'cdn-lfs-us-1.hf.co', 'cdn-lfs-eu-1.hf.co']


def start_export_sandbox(*, modal, app, image_id, owner, arguments, account, artifact_repo,
                         kaggle_secret, hf_secret, ephemeral_admin):
    """Return the exact sandbox handle or uncertain; never retry creation."""
    if (not isinstance(image_id, str) or re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) is None or
            type(ephemeral_admin) is not bool or kaggle_secret is None or hf_secret is None):
        raise ValueError('invalid_export_configuration')
    validated = validate_kaggle_checkpoint_export_request(owner, arguments, account=account, artifact_repo=artifact_repo)
    identity = export_sender_identity(owner, arguments['run_id'], arguments['plan_fingerprint'], validated['export_binding'])
    request = json.dumps({'owner': owner, 'arguments': arguments}, separators=(',', ':'), allow_nan=False)
    if len(request.encode('utf-8')) > 65536:
        raise ValueError('invalid_export_request')
    env = {'GPU_CONTROL_KAGGLE_ACCOUNT': account, 'GPU_CONTROL_ARTIFACT_REPO': artifact_repo,
           'GPU_CONTROL_EXPORT_SCRATCH': '/dev/shm', 'GPU_CONTROL_EXPORT_RUNTIME_SECONDS': '300',
           'PYTHONPATH': '/root/site-modal',
           # hf-xet 1.8 may otherwise retry direct S3 uploads, which are not in
           # our domain allowlist. Keep writes on the Xet service endpoints.
           'HF_XET_CLIENT_LEGACY_DIRECT_XORB_UPLOAD': '1'}
    if ephemeral_admin:
        env['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] = 'true'
    sandbox = None
    try:
        sandbox = modal.Sandbox.create('python', '/root/site-modal/owner_kaggle_export_entrypoint.py',
            app=app, image=modal.Image.from_id(image_id), name=identity['name'], tags=identity['tags'],
            # Downloading the immutable revision leaves both the original and
            # the verified Hub copy in tmpfs. Allow room for both 1 GiB files,
            # SDK buffers and the interpreter under a fixed hard limit.
            runtime='gvisor', cpu=(1, 1), memory=(4096, 4096), timeout=300,
            outbound_domain_allowlist=_DOMAINS, secrets=[kaggle_secret, hf_secret], env=env)
        sandbox_id = sandbox.object_id
        if not isinstance(sandbox_id, str) or re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox_id) is None:
            return {'state': 'uncertain'}
        sandbox.stdin.write(request)
        sandbox.stdin.write_eof()
        sandbox.stdin.drain()
        return {'state': 'running', 'sandbox_id': sandbox_id}
    except Exception:
        # The provider may have accepted creation or upload. Recover by the
        # fixed name and tags; stopping or creating another sender here can
        # race with a successful upload.
        return {'state': 'uncertain', **({'sandbox_id': sandbox.object_id} if sandbox is not None and
            isinstance(getattr(sandbox, 'object_id', None), str) and
            re.fullmatch(r'sb-[A-Za-z0-9]{8,128}', sandbox.object_id) else {})}
