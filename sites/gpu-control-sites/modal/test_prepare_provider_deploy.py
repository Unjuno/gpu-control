from pathlib import Path
import subprocess

import pytest
import prepare_provider_deploy as deploy
from provider_image_manifest import PROVIDER_IMAGE_FILES


def test_snapshot_contains_only_committed_regular_allowlisted_files(tmp_path, monkeypatch):
    repo = tmp_path / 'repo'
    root = repo / 'sites/gpu-control-sites/modal'
    root.mkdir(parents=True)
    for name in PROVIDER_IMAGE_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('reviewed content\n')
    for name in ('prepare_provider_deploy.py', 'provider_image_manifest.py'):
        (root / name).write_bytes((Path(deploy.__file__).parent / name).read_bytes())
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                    'commit', '-qm', 'fixture'], check=True)
    commit = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    monkeypatch.setattr(deploy, 'ROOT', root)
    monkeypatch.setattr(deploy, '__file__', str(root / 'prepare_provider_deploy.py'))
    (root / '.env').write_text('untracked secret')
    (root / 'provider_adapter.py').unlink()
    (root / 'provider_adapter.py').symlink_to(root / '.env')
    snapshot, digests = deploy.prepare_provider_snapshot(commit, tmp_path / 'snapshot')
    assert (snapshot / 'provider_adapter.py').read_text() == 'reviewed content\n'
    assert not (snapshot / 'provider_adapter.py').is_symlink()
    assert not (snapshot / '.env').exists()
    assert set(digests) == PROVIDER_IMAGE_FILES
    (root / 'provider_image_manifest.py').write_text('modified')
    with pytest.raises(ValueError, match='deploy_preflight_has_uncommitted_changes'):
        deploy.prepare_provider_snapshot(commit, tmp_path / 'second')


def test_preserve_only_function_local_config():
    bindings = {f'_run_owner_kaggle_{name}_worker': [] for name in ('read_only', 'quota', 'kernel_scope')}
    auth = ('auth', 'gpu-control-provider-adapter-auth', [])
    bindings['provider_adapter_api'] = [('worker', 'gpu-control-worker', []), auth,
        ('hf', 'gpu-control-hf-owner-eval', []), ('api-config', '', deploy.TRAINING_KEYS)]
    worker = bindings['custom_training_worker'] = [auth, ('worker-config', '', deploy.TRAINING_KEYS)]
    assert deploy.preserved_environment(bindings) == {
        'GPU_CONTROL_REUSE_PROVIDER_ADAPTER_API': 'api-config',
        'GPU_CONTROL_REUSE_CUSTOM_TRAINING_WORKER': 'worker-config'}
    worker.append(('previous', '', [deploy.SANDBOX_FLAG]))
    assert deploy.preserved_environment(bindings)['GPU_CONTROL_REUSE_CUSTOM_TRAINING_WORKER'] == 'worker-config'
    worker.append(('unexpected', '', ['OTHER']))
    with pytest.raises(ValueError):
        deploy.preserved_environment(bindings)
    worker[:] = bindings['provider_adapter_api']
    with pytest.raises(ValueError):
        deploy.preserved_environment(bindings)


def test_price_overlay_excludes_budget_and_admission(monkeypatch):
    import provider_adapter as adapter
    monkeypatch.setattr(adapter, '_preserve_main', True)
    monkeypatch.setenv('GPU_CONTROL_REUSE_REFRESH_QUOTE', 'true')
    for key in deploy.TRAINING_KEYS:
        monkeypatch.setenv(key, '123')
    assert adapter._training_environment() == {deploy.SANDBOX_FLAG:'true', 'GPU_CONTROL_BOUND_CONFIG':'true', **dict.fromkeys(deploy.PRICE_KEYS,'123')}
    monkeypatch.delenv('OWNER_TRAINING_QUOTE_EXPIRES_AT')
    with pytest.raises(KeyError):
        adapter._training_environment()


def test_runtime_mirrors_preserved_secret_slot(monkeypatch):
    import provider_adapter as adapter
    monkeypatch.setattr(adapter, '_preserve_main', False)
    monkeypatch.setenv('GPU_CONTROL_BOUND_CONFIG', 'true')
    monkeypatch.setattr(adapter.modal, 'is_local', lambda: False)
    for tag in ('provider_adapter_api', 'custom_training_worker'):
        assert len(adapter._existing_config(tag)) == 1
    monkeypatch.delenv('GPU_CONTROL_BOUND_CONFIG')
    assert adapter._existing_config('provider_adapter_api') == []


def test_runpod_switch_is_explicit_and_only_reaches_training_worker(monkeypatch):
    import provider_adapter as adapter
    flag=deploy.RUNPOD_FLAG
    monkeypatch.setenv(flag,'true')
    monkeypatch.setattr(adapter,'_preserve_main',False)
    assert flag not in adapter._training_environment()
    assert adapter._training_environment(training_worker=True)[flag]=='true'
    monkeypatch.setattr(adapter,'_preserve_main',True)
    monkeypatch.delenv('GPU_CONTROL_REUSE_RUNPOD_STAGE',raising=False)
    assert flag not in adapter._training_environment(training_worker=True)
    bindings={f'_run_owner_kaggle_{name}_worker':[] for name in ('read_only','quota','kernel_scope')}
    auth=('auth','gpu-control-provider-adapter-auth',[])
    overlay=('overlay','',[deploy.SANDBOX_FLAG,'GPU_CONTROL_BOUND_CONFIG',flag])
    bindings['provider_adapter_api']=[('worker','gpu-control-worker',[]),auth,
        ('hf','gpu-control-hf-owner-eval',[]),('api-config','',deploy.TRAINING_KEYS)]
    bindings['custom_training_worker']=[auth,('worker-config','',deploy.TRAINING_KEYS),overlay]
    env=deploy.preserved_environment(bindings)
    with pytest.raises(ValueError,match='explicit_runpod_stage_selection_required'):
        deploy.select_runpod_stage(env,None)
    for choice,value in [('enabled','true'),('disabled','false')]:
        deploy.select_runpod_stage(env,choice)
        monkeypatch.setenv('GPU_CONTROL_REUSE_RUNPOD_STAGE',env['GPU_CONTROL_REUSE_RUNPOD_STAGE'])
        assert adapter._training_environment(training_worker=True)=={**adapter._training_environment(),flag:value}
        assert flag not in adapter._training_environment()
    bindings['provider_adapter_api'].append(overlay)
    with pytest.raises(ValueError,match='unexpected_training_environment'):
        deploy.preserved_environment(bindings)


@pytest.mark.parametrize('bound,source,admit',[(None,'operator_configured_maximum',False),
    (True,'catalog_estimate',False),(False,'catalog_estimate',False),(True,'operator_configured_maximum',True)])
def test_worker_does_not_upgrade_catalog_draft(monkeypatch,bound,source,admit):
    import provider_adapter as adapter
    import owner_runpod_source_lifecycle as lifecycle
    monkeypatch.setenv(deploy.RUNPOD_FLAG,'true')
    monkeypatch.setattr(adapter,'submission_store',{})
    monkeypatch.setattr(adapter,'_owner_runpod_input_backend',lambda:None)
    monkeypatch.setattr(lifecycle,'dispatch_owner_runpod_source',lambda *a,**kw:kw['admission_enabled'])
    plan={'provider':'runpod_gpu','release_bound':bound,'price_source':source}
    assert adapter._dispatch_custom_training('owner','training_submit',{'plan':plan},holder_id=None) is admit
    monkeypatch.delenv(deploy.RUNPOD_FLAG)
    assert adapter._dispatch_custom_training('owner','training_submit',{'plan':plan},holder_id=None) is False


def test_deployed_build_pins_require_matching_api_and_training_images():
    image = 'im-verifiedstage123'
    assert deploy.sites_build_pins('a'*40, image, image) == {
        'OWNER_RUNPOD_STAGE_IMAGE_ID': image, 'OWNER_KAGGLE_STAGE_IMAGE_ID': image,
        'OWNER_HF_ADAPTER_COMMIT': 'a'*40}
    for wrong in [None, '', image+'\nBAD_PIN=1', image+'different']:
        with pytest.raises(ValueError, match='not_aligned'):
            deploy.sites_build_pins('a'*40, image, wrong)
        with pytest.raises(ValueError, match='not_aligned'):
            deploy.sites_build_pins('a'*40, wrong, image)
    with pytest.raises(ValueError, match='not_aligned'):
        deploy.sites_build_pins('HEAD', image, image)
