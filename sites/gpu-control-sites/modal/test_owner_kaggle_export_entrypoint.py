import pytest
import io
import json
from types import SimpleNamespace

import owner_kaggle_export_entrypoint as worker


def request():
    run, fingerprint = 'a' * 32, 'b' * 64
    plan = {'run_id': run, 'provider': 'kaggle', 'execution_kind': 'owner_selected_python',
            'kaggle_owner': 'UnjunoOrg', 'accelerator': 'NvidiaTeslaT4', 'commit': 'c' * 40,
            'manifest': {'task': 'train', 'outputs': ['metrics.json', 'checkpoint/checkpoint.pt', 'artifacts/report.txt']},
            'paid_fallback_allowed': False, 'provider_max_cost_microusd': 0}
    receipt = {'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint, 'commit': plan['commit'],
        'account': 'UnjunoOrg', 'version': 1, 'accelerator': plan['accelerator'], 'runner_sha256': 'e' * 64,
        'artifact_paths': ['artifacts/report.txt'], 'descriptor': {'filename': 'checkpoint.pt',
        'size_bytes': 3, 'sha256': 'd' * 64}}
    return {'run_id':run, 'plan_fingerprint':fingerprint, 'approved_plan':plan, 'kaggle_receipt':receipt,
        'artifact_repo':'example/private',
        'export_binding':'de7b5ab9a4c4dc6142c4250302f036bdef95df563583659e2865f21ee55ade02'}


def test_worker_binds_owner_and_confines_kernel_lookup(tmp_path, monkeypatch):
    args = request()
    monkeypatch.setattr(worker, '_read_only_personal_scopes', lambda api, owner: owner == 'UnjunoOrg')
    calls = []
    monkeypatch.setattr(worker, 'observe_private_kernel', lambda api, **kw: calls.append(('observe', kw)) or {})
    monkeypatch.setattr(worker, 'pull_exact_kernel', lambda api, **kw: calls.append(('pull', kw)) or {})

    def export(api, **kw):
        expected = f"UnjunoOrg/gc-run-{args['run_id']}/1"
        kw['observe_exact'](expected)
        kw['pull_exact'](expected)
        with pytest.raises(ValueError):
            kw['observe_exact']('other/not-owned/1')
        return {'verified': True}

    monkeypatch.setattr(worker, 'export_verified_owner_kaggle_checkpoint', export)
    assert worker.export_once(None, sites_owner='owner', signed_args=args, account='UnjunoOrg',
        artifact_repo='example/private', artifact_store=object(), scratch_root=tmp_path,
        runtime_seconds=60, clock=lambda: 100) == {'verified': True}
    assert [name for name, _ in calls] == ['observe', 'pull']
    assert list(tmp_path.iterdir()) == []


def test_worker_rejects_wrong_owner_and_broad_kaggle_token(tmp_path, monkeypatch):
    args = request()
    monkeypatch.setattr(worker, '_read_only_personal_scopes', lambda *_: False)
    for owner in ('owner', 'other'):
        with pytest.raises(ValueError):
            worker.export_once(None, sites_owner=owner, signed_args=args, account='UnjunoOrg',
                artifact_repo='example/private', artifact_store=object(), scratch_root=tmp_path,
                runtime_seconds=60)
    assert list(tmp_path.iterdir()) == []


def test_cli_reports_only_uncertainty_for_bad_request(monkeypatch, capsys):
    monkeypatch.setattr('sys.stdin', SimpleNamespace(buffer=io.BytesIO(b'{"secret":"example"}')))
    assert worker.main() == 1
    assert capsys.readouterr().out.strip() == '{"state":"uncertain"}'


def test_cli_sets_file_limit_before_opening_cache(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr('sys.stdin', SimpleNamespace(buffer=io.BytesIO(
        json.dumps({'owner':'owner', 'arguments':request()}).encode())))
    for key, value in {'GPU_CONTROL_KAGGLE_ACCOUNT':'UnjunoOrg', 'GPU_CONTROL_ARTIFACT_REPO':'example/private',
                       'HF_ARTIFACT_WRITE_TOKEN':'test-only', 'GPU_CONTROL_EXPORT_SCRATCH':str(tmp_path),
                       'GPU_CONTROL_EXPORT_RUNTIME_SECONDS':'60'}.items():
        monkeypatch.setenv(key, value)
    limits = []
    monkeypatch.setattr(worker.resource, 'setrlimit', lambda key, value: limits.append((key, value)))
    monkeypatch.setattr(worker, 'TemporaryDirectory', lambda **_: (_ for _ in ()).throw(OSError('test-only')))
    assert worker.main() == 1
    assert limits == [(worker.resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))]
    assert capsys.readouterr().out.strip() == '{"state":"uncertain"}'
