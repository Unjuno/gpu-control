"""Run the fixed CPU-only probe using a repo-scoped CI OIDC credential.

This does not enable or exercise owner-selected code execution. Provider
output and exceptions are untrusted: only the fixed result schema is logged.
"""
import contextlib
import io
import json
import sys

SPACE = 'Unjuno/gpu-control-owner-eval'
# A repository-scoped read-only publisher can read this Space's metadata but
# need not have access to the separate get_space_runtime management API. The
# fixed HTTPS host avoids sending its token to a URL supplied by the provider.
SPACE_URL = 'https://unjuno-gpu-control-owner-eval.hf.space/'


def _failure_category(error):
    """Classify known SDK errors without exposing their untrusted messages."""
    status = getattr(getattr(error, 'response', None), 'status_code', None)
    if type(status) is int and status in {401, 403, 404, 429}:
        return f'http_{status}'
    if isinstance(error, TypeError):
        return 'client_argument'
    if isinstance(error, ValueError):
        message = str(error)
        if message == 'fixed_space_host_mismatch':
            return 'space_host_mismatch'
        if message.startswith('Could not fetch config for '):
            return 'space_config'
        if message.startswith('Could not fetch api info for '):
            return 'space_api_info'
        if message.startswith('The current space is in the invalid state: '):
            return 'space_runtime'
        return 'invalid_value'
    name = type(error).__name__
    if name in {'AuthenticationError', 'RepositoryNotFoundError', 'EntryNotFoundError',
                'ConnectError', 'ConnectTimeout', 'ReadTimeout', 'HTTPStatusError'}:
        return name
    return 'other'


def observe_filesystem_probe(get_token, client_factory, *, space_info=None, space_runtime=None, space_config=None):
    """Return only the fixed diagnostic fields; never return the credential."""
    stage = 'credential'
    try:
        # Provider SDK messages may contain private URLs or credentials.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            token = get_token()
            if not isinstance(token, str) or not token or len(token) > 8192:
                return {'state': 'unavailable', 'isolation_verified': False, 'stage': stage}
            if space_info is not None:
                stage = 'space_metadata'
                space_info(SPACE, token=token)
            if space_runtime is not None:
                stage = 'space_runtime'
                space_runtime(SPACE, token=token)
            if space_config is not None:
                stage = 'space_config'
                space_config(token)
            stage = 'space_client'
            client = client_factory(SPACE_URL, token=token, verbose=False)
            stage = 'request'
            value = client.predict(api_name='/probe_landlock_filesystem')
        stage = 'response'
        if (not isinstance(value, dict) or set(value) != {'state', 'isolation_verified'} or
                value.get('state') not in {'enforced', 'failed', 'unavailable', 'unknown'} or
                value.get('isolation_verified') is not False):
            return {'state': 'unavailable', 'isolation_verified': False, 'stage': stage}
        return {'state': value['state'], 'isolation_verified': False}
    except Exception as error:
        return {'state': 'unavailable', 'isolation_verified': False, 'stage': stage,
                'failure': _failure_category(error)}


def main():
    try:
        import httpx
        from gradio_client import Client
        from huggingface_hub import get_token, space_info
        def check_info(space, *, token):
            value = space_info(space, token=token)
            host = getattr(value, 'host', None)
            if not isinstance(host, str) or host.rstrip('/') != SPACE_URL.rstrip('/'):
                raise ValueError('fixed_space_host_mismatch')
        def check_config(token):
            with httpx.Client(follow_redirects=False, trust_env=False, timeout=10) as client:
                response = client.get(SPACE_URL + 'config', headers={'x-hf-authorization':'Bearer ' + token})
                response.raise_for_status()
        result = observe_filesystem_probe(get_token, Client, space_info=check_info, space_config=check_config)
    except BaseException:
        result = {'state': 'unavailable', 'isolation_verified': False, 'stage': 'dependencies'}
    print(json.dumps({'probe': 'cpu_filesystem_fixture', **result}, sort_keys=True))
    return 1 if result['state'] == 'unavailable' else 0


if __name__ == '__main__':
    sys.exit(main())
