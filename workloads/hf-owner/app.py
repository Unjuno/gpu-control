"""Private owner Space. No public prediction, file upload or credential inputs."""
from contextlib import contextmanager
import hmac
import http.client
import json
import secrets
import os
from pathlib import Path
import re
import tempfile
import threading
import time

from owner_hf_recovery import install_receipt_route, HOST
from stage_transport import install_private_route
from runtime_identity import runtime_identity


def check_sites_pairing(claim, *, connect=None):
    """Prove the configured claim key and evaluator without authorizing a run."""
    digest, nonce, now = runtime_identity(), secrets.token_hex(16), int(time.time())
    message = '\n'.join(('gpu-control/hf-pair/v1', digest, nonce, str(now))).encode('ascii')
    payload = json.dumps({'digest': digest, 'nonce': nonce, 'issued_at': now,
                          'signature': hmac.digest(claim, message, 'sha256').hex()},
                         separators=(',', ':')).encode('ascii')
    connection = None
    try:
        connection = (connect or http.client.HTTPSConnection)('gpu-control-sites.unjuno.chatgpt.site', timeout=5)
        connection.request('POST', '/internal/hf/pairing', payload, {'Content-Type': 'application/json'})
        return connection.getresponse().status == 204
    except (OSError, http.client.HTTPException):
        return False
    finally:
        if connection is not None:
            connection.close()


class ReceiptCache:
    """Secondary local copy only. Sites D1 is the durable result journal."""
    def __init__(self):
        self._lock = threading.Lock()
        self._rows = {}

    def get(self, key):
        with self._lock:
            return self._rows.get(key)

    def put(self, key, value, *, skip_if_exists):
        if (skip_if_exists is not True or not re.fullmatch('hf-eval-v1:[a-f0-9]{32}:[a-f0-9]{64}', key)
                or type(value) is not bytes or not 1 <= len(value) <= 65536):
            raise ValueError('invalid_cache_entry')
        with self._lock:
            if key in self._rows:
                return False
            if len(self._rows) >= 128:
                self._rows.pop(next(iter(self._rows)))
            self._rows[key] = value
            return True


def private_api():
    from fastapi import FastAPI
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    if (os.environ.get('HF_SPACE_ID','').lower() != 'unjuno/gpu-control-owner-eval' or
            os.environ.get('HF_SPACE_HOST','').split(',')[0] != HOST):
        raise RuntimeError('unexpected_space')
    key_names = ('OWNER_HF_TRANSPORT_KEY', 'OWNER_HF_CLAIM_KEY')
    if (not any(name in os.environ for name in key_names) and
            os.environ.get('OWNER_HF_EXECUTION_ENABLED', 'false') == 'false'):
        # First deployment. The fixed CPU check runs once, never on a request.
        # No claim, receipt lookup, source transfer or GPU function is mounted.
        from space_probe import probe_child_policy
        api.state.bootstrap_probe = probe_child_policy()['state']
        return api
    secrets = [os.environ.get(name, '') for name in key_names]
    if not all(re.fullmatch('[a-f0-9]{64}', value) for value in secrets) or hmac.compare_digest(*secrets):
        raise RuntimeError('invalid_space_configuration')
    transport, claim = map(bytes.fromhex, secrets)
    cache = ReceiptCache()
    def receiver():
        if (getattr(api.state, 'pairing', False) is True and
                getattr(api.state, 'isolation', '') == 'fixture_passed'):
            return getattr(api.state, 'receiver', None)
    install_receipt_route(api, store=cache, transport_key=transport, receiver=receiver)
    if os.environ.get('OWNER_HF_EXECUTION_ENABLED') != 'true':
        return api
    # Provision only after comparing the deployed tree with the exact release.
    # Do not take the observed revision from the incoming plan.
    revision = os.environ.get('OWNER_HF_VERIFIED_REVISION','')
    if (not re.fullmatch('[a-f0-9]{40}',revision) or
            os.environ.get('OWNER_HF_VERIFIED_RUNTIME') != runtime_identity() or
            os.environ.get('HF_SPACE_FLAVOR') != 'zero-a10g'):
        raise RuntimeError('unverified_space_runtime')
    from space_probe import probe_child_policy
    if probe_child_policy()['state'] != 'fixture_passed':
        raise RuntimeError('isolation_unavailable')
    from importlib.metadata import version
    from spaces.zero.api import APIClient
    from stage_transport import observe_provider_release
    observe_provider_release(APIClient, version('spaces'))
    @contextmanager
    def host_context():
        if receiver() is None:
            raise RuntimeError('private_receiver_unavailable')
        with tempfile.TemporaryDirectory(prefix='owner-hf-') as scratch:
            yield dict(store=cache, transport_key=transport, claim_key=claim,
                       observed_revision=revision, work_root=Path(scratch).resolve(),
                       deadline=time.monotonic()+105)
    install_private_route(api,host_context=host_context)
    api.state.receiver=(revision, runtime_identity())
    return api


def build_page(api):
    import gradio as gr
    with gr.Blocks(analytics_enabled=False) as page:
        gr.Markdown('GPU Control · Private evaluation')
        if hasattr(api.state, 'bootstrap_probe'):
            gr.Markdown('Execution disabled · No GPU requested')
            gr.Markdown('CPU isolation fixture: ' + api.state.bootstrap_probe)
            gr.Markdown('Evaluator: ' + runtime_identity())
        elif hasattr(api.state, 'pairing'):
            gr.Markdown('Sites pairing · ' + ('verified' if api.state.pairing else 'unverified'))
            gr.Markdown('ZeroGPU profile · ' + ('matched' if os.environ.get('HF_SPACE_FLAVOR') == 'zero-a10g' else 'unverified'))
            gr.Markdown('CPU isolation fixture · ' + api.state.isolation)
            if os.environ.get('OWNER_HF_EXECUTION_ENABLED') != 'true':
                gr.Markdown('Receipt recovery only · No GPU requested')
            elif getattr(api.state,'receiver',None):
                gr.Markdown('Signed receiver installed · GPU requires one authorized plan')
            gr.Markdown('Evaluator: ' + runtime_identity())
    return page


def launch(page, api):
    # ZeroGPU can reserve port 7860 for its proxy. Let Gradio bind its
    # assigned port and install the Spaces request context for every route.
    page.launch(share=False, ssr_mode=False, mcp_server=False, enable_monitoring=False,
                app_kwargs={'routes': list(api.routes), 'docs_url': None,
                            'redoc_url': None, 'openapi_url': None})


if __name__ == '__main__':
    # The host verifies GPU registration even when dispatch is disabled.
    # Register the same guarded function once. Give Gradio no event handler.
    import space_parent
    api = private_api()
    if not hasattr(api.state, 'bootstrap_probe') and os.environ.get('SPACES_ZERO_GPU', '').lower() in ('1','true'):
        from space_probe import probe_child_policy
        api.state.isolation = probe_child_policy()['state']
        api.state.pairing = check_sites_pairing(bytes.fromhex(os.environ['OWNER_HF_CLAIM_KEY']))
    demo = build_page(api)
    launch(demo, api)
