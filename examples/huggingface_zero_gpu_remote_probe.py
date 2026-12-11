"""Run the fixed CPU-only probe using a repo-scoped CI OIDC credential.

This does not enable or exercise owner-selected code execution. Provider
output and exceptions are untrusted: only the fixed result schema is logged.
"""
import contextlib
import io
import json
import sys

SPACE = 'Unjuno/gpu-control-owner-eval'


def observe_filesystem_probe(get_token, client_factory):
    """Return only the fixed diagnostic fields; never return the credential."""
    stage = 'credential'
    try:
        # Provider SDK messages may contain private URLs or credentials.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            token = get_token()
            if not isinstance(token, str) or not token or len(token) > 8192:
                return {'state': 'unavailable', 'isolation_verified': False, 'stage': stage}
            stage = 'space_client'
            client = client_factory(SPACE, hf_token=token, verbose=False)
            stage = 'request'
            value = client.predict(api_name='/probe_landlock_filesystem')
        stage = 'response'
        if (not isinstance(value, dict) or set(value) != {'state', 'isolation_verified'} or
                value.get('state') not in {'enforced', 'failed', 'unavailable', 'unknown'} or
                value.get('isolation_verified') is not False):
            return {'state': 'unavailable', 'isolation_verified': False, 'stage': stage}
        return {'state': value['state'], 'isolation_verified': False}
    except BaseException:
        return {'state': 'unavailable', 'isolation_verified': False, 'stage': stage}


def main():
    try:
        from gradio_client import Client
        from huggingface_hub import get_token
        result = observe_filesystem_probe(get_token, Client)
    except BaseException:
        result = {'state': 'unavailable', 'isolation_verified': False, 'stage': 'dependencies'}
    print(json.dumps({'probe': 'cpu_filesystem_fixture', **result}, sort_keys=True))
    return 1 if result['state'] == 'unavailable' else 0


if __name__ == '__main__':
    sys.exit(main())
