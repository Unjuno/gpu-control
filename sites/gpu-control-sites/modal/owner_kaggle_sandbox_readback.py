"""Launch a fixed, memory-bounded, disposable Kaggle readback Sandbox."""
import json
import re

from owner_kaggle_chunk_readback import PAGE_BYTES

_OPERATIONS = {'quota', 'kernel_token', 'dataset', 'dataset_discover', 'kernel', 'status', 'release', 'output', 'chunk', 'page'}
_ALLOWED = {'operation', 'owner', 'run_id', 'version', 'source_sha256', 'wheelhouse_sha256',
            'runner_sha256', 'accelerator', 'artifact_paths', 'descriptor', 'offset', 'max_bytes',
            'require_checkpoint'}
_LIMIT = 4 * ((PAGE_BYTES + 2) // 3) + 8192
_DOMAINS = ['api.kaggle.com', 'www.kaggle.com', 'www.kaggleusercontent.com',
            'storage.googleapis.com', 'www.googleapis.com']


def sandbox_readback(*, modal, app, image_id, secret, ephemeral_admin, options):
    """A failure or uncertain cleanup never returns unverified provider data."""
    if (not isinstance(image_id, str) or re.fullmatch(r'im-[A-Za-z0-9]{8,128}', image_id) is None or
            not isinstance(options, dict) or not set(options) <= _ALLOWED or
            options.get('operation') not in _OPERATIONS or type(ephemeral_admin) is not bool):
        raise ValueError('invalid_sandbox_readback')
    payload = json.dumps({**options, 'timeout_seconds': 12}, separators=(',', ':'), allow_nan=False)
    if len(payload.encode('utf-8')) > 16384:
        raise ValueError('invalid_sandbox_readback')
    sandbox = None
    verified_result = None
    cleanup_confirmed = False
    try:
        env = {'GPU_CONTROL_READBACK_OPTIONS': payload, 'PYTHONPATH': '/root/site-modal'}
        if ephemeral_admin:
            env['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] = 'true'
        sandbox = modal.Sandbox.create('python', '/root/site-modal/owner_kaggle_readback_sandbox_entrypoint.py',
            app=app, image=modal.Image.from_id(image_id), runtime='gvisor', cpu=(1, 1), memory=(512, 512),
            timeout=30, outbound_domain_allowlist=_DOMAINS, secrets=[secret], env=env)
        sandbox.wait(raise_on_termination=False)
        if sandbox.poll() == 0:
            chunks, size = [], 0
            for chunk in sandbox.stdout:
                if not isinstance(chunk, str):
                    raise ValueError('invalid_sandbox_output')
                size += len(chunk.encode('utf-8'))
                if size > _LIMIT:
                    raise ValueError('invalid_sandbox_output')
                chunks.append(chunk)
            value = json.loads(''.join(chunks))
            if isinstance(value, dict):
                verified_result = value
    except Exception:
        pass
    finally:
        if sandbox is not None:
            try:
                sandbox.terminate(wait=True)
                cleanup_confirmed = type(sandbox.poll()) is int
            except Exception:
                pass
    if not cleanup_confirmed:
        raise RuntimeError('owner_kaggle_sandbox_cleanup_unconfirmed')
    if verified_result is None:
        raise RuntimeError('owner_kaggle_sandbox_readback_failed')
    return verified_result
