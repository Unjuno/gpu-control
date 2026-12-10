import json
import sys

from owner_kaggle_readback_entrypoint import main


ARGS = ['kernel', '--owner', 'example', '--run-id', 'a' * 32, '--version', '1',
        '--runner-sha256', 'b' * 64, '--accelerator', 'NvidiaTeslaT4']


def test_outputs_only_bounded_verified_json(monkeypatch, capsys):
    def fake_readback(_api, _args):
        print('untrusted provider output')
        print('untrusted provider error', file=sys.stderr)
        return {'state': 'submitted', 'version': 1, 'binding_verified': True}
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', fake_readback)
    limits = []
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: limits.append(True)) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {'state': 'submitted', 'version': 1, 'binding_verified': True}
    assert captured.err == '' and limits == [True]


def test_provider_errors_do_not_expose_exception_details(monkeypatch, capsys):
    def fail(*_args):
        raise RuntimeError('sensitive-provider-error')
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', fail)
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: None) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
    assert captured.err == '' and 'sensitive-provider-error' not in captured.out


def test_oversized_result_is_not_returned(monkeypatch, capsys):
    monkeypatch.setattr('owner_kaggle_readback_entrypoint.run_readback', lambda *_: {'output': 'x' * 9000})
    assert main(ARGS, api_factory=lambda: object(), apply_limits=lambda: None) == 1
    assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'


def test_invalid_input_never_constructs_provider_client(capsys):
    calls = []
    invalid = ['dataset', '--owner', 'example', '--run-id', 'a' * 32, '--version', '1',
               '--source-sha256', 'invalid', '--wheelhouse-sha256', 'b' * 64]
    assert main(invalid, api_factory=lambda: calls.append(True), apply_limits=lambda: None) == 1
    assert calls == []
    assert json.loads(capsys.readouterr().out)['reason'] == 'PROVIDER_READBACK_FAILED'
