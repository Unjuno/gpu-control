import importlib.util
from pathlib import Path


def _module():
    path = Path(__file__).parents[1] / 'examples' / 'huggingface_zero_gpu_remote_probe.py'
    spec = importlib.util.spec_from_file_location('hf_remote_probe', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_probe_uses_only_the_fixed_space_and_returns_only_expected_fields():
    probe = _module()
    calls = []

    class Client:
        def __init__(self, space, *, token, verbose):
            calls.append((space, token, verbose))

        def predict(self, *, api_name):
            calls.append(api_name)
            return {'state': 'enforced', 'isolation_verified': False}

    assert probe.observe_filesystem_probe(lambda: 'secret-token', Client) == {
        'state': 'enforced', 'isolation_verified': False}
    assert calls == [(probe.SPACE_URL, 'secret-token', False), '/probe_landlock_filesystem']


def test_probe_never_copies_provider_output_or_credentials_to_results():
    probe = _module()

    class BadClient:
        def __init__(self, *args, **kwargs):
            print('secret-token')

        def predict(self, **kwargs):
            raise ValueError('secret-token')

    result = probe.observe_filesystem_probe(lambda: 'secret-token', BadClient)
    assert result == {'state': 'unavailable', 'isolation_verified': False, 'stage': 'request',
                      'failure': 'invalid_value'}
    assert 'secret-token' not in str(result)


def test_probe_reports_fixed_failure_stage_without_provider_error():
    probe = _module()

    def fail_with_secret(*_args, **_kwargs):
        raise ValueError('secret-token')

    assert probe.observe_filesystem_probe(fail_with_secret, object) == {
        'state': 'unavailable', 'isolation_verified': False, 'stage': 'credential',
        'failure': 'invalid_value'}
    assert probe.observe_filesystem_probe(lambda: 'secret-token', fail_with_secret) == {
        'state': 'unavailable', 'isolation_verified': False, 'stage': 'space_client',
        'failure': 'invalid_value'}

    class InvalidResponse:
        def __init__(self, *_args, **_kwargs):
            pass

        def predict(self, **_kwargs):
            return {'secret-token': 'untrusted provider output'}

    assert probe.observe_filesystem_probe(lambda: 'secret-token', InvalidResponse) == {
        'state': 'unavailable', 'isolation_verified': False, 'stage': 'response'}


def test_probe_failure_categories_never_copy_private_details():
    probe = _module()
    assert probe._failure_category(ValueError('Could not fetch config for secret-token')) == 'space_config'
    assert probe._failure_category(ValueError('fixed_space_host_mismatch')) == 'space_host_mismatch'
    assert probe._failure_category(TypeError('secret-token')) == 'client_argument'
    class HttpError(Exception):
        response = type('Response', (), {'status_code': 403})()
    assert probe._failure_category(HttpError('secret-token')) == 'http_403'
    assert probe._failure_category(RuntimeError('secret-token')) == 'other'


def test_probe_reports_which_fixed_space_access_check_failed():
    probe = _module()
    calls = []

    def allowed(space, *, token):
        calls.append((space, token))

    def denied(space, *, token):
        assert (space, token) == (probe.SPACE, 'secret-token')
        raise PermissionError('secret-token')

    result = probe.observe_filesystem_probe(lambda: 'secret-token', object,
                                            space_info=allowed, space_runtime=denied)
    assert calls == [(probe.SPACE, 'secret-token')]
    assert result == {'state': 'unavailable', 'isolation_verified': False,
                      'stage': 'space_runtime', 'failure': 'other'}


def test_probe_does_not_construct_client_when_space_config_is_denied():
    probe = _module()
    class Denied(Exception):
        response = type('Response', (), {'status_code': 403})()
    def deny(token):
        assert token == 'secret-token'
        raise Denied('secret-token')
    result = probe.observe_filesystem_probe(lambda: 'secret-token', lambda *_a,**_k: None, space_config=deny)
    assert result == {'state':'unavailable', 'isolation_verified':False, 'stage':'space_config', 'failure':'http_403'}
