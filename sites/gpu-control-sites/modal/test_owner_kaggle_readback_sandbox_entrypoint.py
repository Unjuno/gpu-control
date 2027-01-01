import json

import owner_kaggle_readback_sandbox_entrypoint as entrypoint


def test_sandbox_readback_uses_fixed_root_and_passes_only_control_options(monkeypatch, capsys):
    seen = []
    monkeypatch.setenv('GPU_CONTROL_READBACK_OPTIONS', json.dumps({'operation': 'quota', 'owner': 'user'}))
    monkeypatch.setattr(entrypoint, 'readback_owner_kaggle',
                        lambda **kwargs: seen.append(kwargs) or {'state': 'ok', 'remaining_seconds': 42})
    entrypoint.main()
    assert seen == [{'operation': 'quota', 'owner': 'user', 'trusted_root': '/dev/shm'}]
    assert json.loads(capsys.readouterr().out) == {'state': 'ok', 'remaining_seconds': 42}


def test_sandbox_readback_rejects_root_override_and_suppresses_errors(monkeypatch, capsys):
    monkeypatch.setenv('GPU_CONTROL_READBACK_OPTIONS', json.dumps({'operation': 'quota', 'trusted_root': '/'}))
    monkeypatch.setattr(entrypoint, 'readback_owner_kaggle', lambda **_: (_ for _ in ()).throw(AssertionError()))
    entrypoint.main()
    assert json.loads(capsys.readouterr().out) == {'state': 'error', 'reason': 'PROVIDER_READBACK_FAILED'}
    monkeypatch.setenv('GPU_CONTROL_READBACK_OPTIONS', json.dumps({'operation': 'quota'}))
    def fail(**_):
        raise ValueError('sensitive provider error')
    monkeypatch.setattr(entrypoint, 'readback_owner_kaggle', fail)
    entrypoint.main()
    assert 'sensitive' not in capsys.readouterr().out
