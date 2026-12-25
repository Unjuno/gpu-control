"""Private owner Space. No public prediction, file upload or credential inputs."""
from contextlib import contextmanager
import hmac
import os
from pathlib import Path
import re
import tempfile
import threading
import time

from owner_hf_recovery import install_receipt_route, HOST
from stage_transport import install_private_route
from runtime_identity import runtime_identity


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
    install_receipt_route(api, store=cache, transport_key=transport)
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
    @contextmanager
    def host_context():
        with tempfile.TemporaryDirectory(prefix='owner-hf-') as scratch:
            yield dict(store=cache, transport_key=transport, claim_key=claim,
                       observed_revision=revision, work_root=Path(scratch).resolve(),
                       deadline=time.monotonic()+105)
    install_private_route(api,host_context=host_context)
    return api


def build_page(api):
    import gradio as gr
    with gr.Blocks(analytics_enabled=False) as page:
        gr.Markdown('GPU Control · Private evaluation')
        if hasattr(api.state, 'bootstrap_probe'):
            gr.Markdown('Execution disabled · No GPU requested')
            gr.Markdown('CPU isolation fixture: ' + api.state.bootstrap_probe)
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
    demo = build_page(api)
    launch(demo, api)
