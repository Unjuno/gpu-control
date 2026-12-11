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
        def __init__(self, space, **kwargs):
            calls.append((space, kwargs['hf_token'], kwargs['verbose']))

        def predict(self, *, api_name):
            calls.append(api_name)
            return {'state': 'enforced', 'isolation_verified': False}

    assert probe.observe_filesystem_probe(lambda: 'secret-token', Client) == {
        'state': 'enforced', 'isolation_verified': False}
    assert calls == [(probe.SPACE, 'secret-token', False), '/probe_landlock_filesystem']


def test_probe_never_copies_provider_output_or_credentials_to_results():
    probe = _module()

    class BadClient:
        def __init__(self, *args, **kwargs):
            print('secret-token')

        def predict(self, **kwargs):
            raise ValueError('secret-token')

    result = probe.observe_filesystem_probe(lambda: 'secret-token', BadClient)
    assert result == {'state': 'unavailable', 'isolation_verified': False}
    assert 'secret-token' not in str(result)
