import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from custom_training_sandbox import create_owner_kaggle_stage_sandbox
from custom_training_stage import stage_to_mounts
from owner_kaggle_stage import stage_owner_kaggle_to_mounts
from test_custom_training_source import git, make_repo


def fixture(tmp_path, python_version='3.11', runtime_packages=None, runtime_in_lock=False, selection_only=False, arguments=None):
    repo, _ = make_repo(tmp_path)
    (repo / '.gpu-control').mkdir()
    manifest = {'schema_version': 1, 'task': 'train', 'entrypoint': 'train.py', 'python_version': python_version,
                'dependencies_lock': 'requirements.lock', 'gpu_profiles': ['T4'], 'outputs': ['metrics.json', 'checkpoints']}
    if runtime_packages and not selection_only:
        manifest['kaggle_runtime_packages'] = runtime_packages
    if arguments is not None:
        manifest['arguments'] = arguments
    raw = json.dumps(manifest).encode()
    lock = ((f'torch=={runtime_packages["torch"]} --hash=sha256:' + 'c' * 64 + '\n').encode()
            if runtime_packages and runtime_in_lock else b'# provider packages only\n' if runtime_packages else
            ('example==1.0 --hash=sha256:' + 'c' * 64 + '\n').encode())
    (repo / '.gpu-control/experiment.json').write_bytes(raw)
    (repo / 'requirements.lock').write_bytes(lock)
    git(repo, 'add', '.')
    git(repo, 'commit', '-m', 'training contract')
    commit = git(repo, 'rev-parse', 'HEAD')
    plan = {'repository': 'owner/project', 'commit': commit, 'run_id': 'a' * 32,
            'manifest_sha256': hashlib.sha256(raw).hexdigest(), 'lock_sha256': hashlib.sha256(lock).hexdigest(),
            'dependencies_lock': 'requirements.lock', 'command': ['python', 'train.py'], 'runtime_seconds': 60}
    if selection_only:
        plan['kaggle_runtime_package_names'] = sorted(runtime_packages)
        plan['kaggle_runtime_packages'] = runtime_packages
    if arguments is not None:
        plan['manifest'] = manifest
        plan['command'].extend(arguments)
    source, checkpoints = tmp_path / 'source', tmp_path / 'checkpoints'
    source.mkdir()
    checkpoints.mkdir()
    def fetch(_repo, requested, target, *, source_token):
        assert requested == commit and source_token == 'fixture-token-' + 'x' * 32
        subprocess.run(['git', 'clone', '--bare', str(repo), str(target)], check=True, capture_output=True)
    def download(_lock, destination, *, python_version, max_total_bytes=None, allow_empty=False, kaggle_runtime_packages=None):
        assert python_version in {'3.11', '3.13'}
        assert max_total_bytes == 64 * 1024 * 1024
        destination.mkdir()
        if allow_empty:
            assert kaggle_runtime_packages == runtime_packages
            if runtime_in_lock:
                from custom_training_dependencies import split_kaggle_runtime_lock
                assert 'torch==' not in split_kaggle_runtime_lock(_lock, kaggle_runtime_packages)
            return {'packages': 0, 'bytes': 0, 'sha256': hashlib.sha256(b'').hexdigest()}
        wheel = b'locked wheel fixture'
        (destination / 'example-1.0-py3-none-any.whl').write_bytes(wheel)
        wheel_hash = hashlib.sha256(wheel).hexdigest()
        return {'packages': 1, 'bytes': len(wheel), 'sha256': hashlib.sha256(wheel_hash.encode()).hexdigest()}
    def stage(*args, **kwargs):
        return stage_to_mounts(*args, **kwargs, fetch=fetch, download=download)
    return plan, source, checkpoints, stage


def test_source_stage_assembles_private_kaggle_inputs_at_exact_commit(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    result = stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
        source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    target = source / (plan['run_id'] + '-kaggle')
    marker = json.loads((target / '.gpu-control-kaggle-stage.json').read_text())
    assert marker == result and result['commit'] == plan['commit']
    assert result['dataset_id'] == 'example/gc-source-' + plan['run_id']
    kernel = json.loads((target / 'kernel/kernel-metadata.json').read_text())
    assert kernel['is_private'] is True and kernel['enable_internet'] is False
    assert kernel['dataset_sources'] == [result['dataset_id']]
    with zipfile.ZipFile(target / 'dataset/source.zip') as bundle:
        assert bundle.read('train.py') == b'old'
        assert bundle.read('.gpu-control/experiment.json')
    assert 'fixture-token' not in json.dumps(marker)
    assert (checkpoints / plan['run_id']).is_dir()


def test_source_stage_passes_plan_bound_byte_limit_and_rejects_invalid_limit(tmp_path):
    plan, source, checkpoints, _ = fixture(tmp_path)
    observed = []
    def capture(*args, **kwargs):
        observed.append(kwargs['max_dataset_bytes'])
        raise ValueError('stop before stage')
    with pytest.raises(ValueError, match='stop before stage'):
        stage_owner_kaggle_to_mounts({**plan, 'dataset_source_wheel_bytes_limit': 1024**3},
            account='example', accelerator='NvidiaTeslaT4', source_root=source,
            checkpoint_root=checkpoints, stage=capture)
    assert observed == [1024**3]
    with pytest.raises(ValueError, match='invalid_kaggle_stage'):
        stage_owner_kaggle_to_mounts({**plan, 'dataset_source_wheel_bytes_limit': True},
            account='example', accelerator='NvidiaTeslaT4', source_root=source,
            checkpoint_root=checkpoints, stage=capture)
    assert observed == [1024**3]


def test_source_stage_accepts_python_313_manifest(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path, python_version='3.13')
    result = stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
        source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert result['commit'] == plan['commit']


def test_source_stage_accepts_provider_runtime_without_downloaded_wheels(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path, python_version='3.13',
                                               runtime_packages={'torch': '2.11.0+cu130'})
    result = stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
        source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert result['wheelhouse_sha256'] == hashlib.sha256(b'').hexdigest()
    dataset = source / (plan['run_id'] + '-kaggle') / 'dataset'
    assert sorted(p.name for p in dataset.iterdir()) == ['dataset-metadata.json', 'source.zip']


def test_source_stage_keeps_matching_runtime_package_in_pinned_lock(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path, python_version='3.13',
        runtime_packages={'torch':'2.11.0+cu130'}, runtime_in_lock=True)
    result = stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
        source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert result['lock_sha256'] == plan['lock_sha256']
    assert result['wheelhouse_sha256'] == hashlib.sha256(b'').hexdigest()


def test_plan_selection_stages_runtime_without_changing_manifest_or_lock(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path, python_version='3.13',
        runtime_packages={'torch':'2.11.0+cu130'}, runtime_in_lock=True, selection_only=True)
    result = stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
        source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert result['lock_sha256'] == plan['lock_sha256']
    runner = (source / (plan['run_id'] + '-kaggle') / 'kernel' / 'runner.py').read_text()
    assert 'kaggle_runtime_selection' in runner and '2.11.0+cu130' in runner


def test_plan_overlay_stages_from_unmodified_repository_at_exact_commit(tmp_path):
    repo, commit = make_repo(tmp_path)
    manifest={'schema_version':1,'task':'train','entrypoint':'train.py','python_version':'3.12',
        'dependencies_lock':'.gpu-control/generated-requirements.lock','gpu_profiles':['T4'],
        'outputs':['metrics.json','checkpoints']}
    manifest_json=json.dumps(manifest,separators=(',',':'))
    lock='example==1.0 --hash=sha256:' + 'c' * 64 + '\n'
    overlay={'manifest_json':manifest_json,'lock_text':lock}
    plan={'repository':'owner/project','commit':commit,'run_id':'a'*32,'manifest':manifest,
        'manifest_sha256':hashlib.sha256(manifest_json.encode()).hexdigest(),
        'lock_sha256':hashlib.sha256(lock.encode()).hexdigest(),
        'dependencies_lock':manifest['dependencies_lock'],'command':['python','train.py'],
        'runtime_seconds':60,'experiment_overlay':overlay}
    source=tmp_path/'source'; checkpoints=tmp_path/'checkpoints'; source.mkdir(); checkpoints.mkdir()
    def fetch(_repo,requested,target,*,source_token):
        assert requested==commit and source_token=='fixture-token-'+'x'*32
        subprocess.run(['git','clone','--bare',str(repo),str(target)],check=True,capture_output=True)
    def download(lock_path,destination,*,python_version,max_total_bytes):
        assert lock_path.read_text()==lock and python_version=='3.12'
        destination.mkdir(); wheel=b'fixture wheel'; (destination/'example-1.0-py3-none-any.whl').write_bytes(wheel)
        digest=hashlib.sha256(wheel).hexdigest()
        return {'packages':1,'bytes':len(wheel),'sha256':hashlib.sha256(digest.encode()).hexdigest()}
    def stage(*args,**kwargs): return stage_to_mounts(*args,**kwargs,fetch=fetch,download=download)
    result=stage_owner_kaggle_to_mounts(plan,account='example',accelerator='NvidiaTeslaT4',
        source_token='fixture-token-'+'x'*32,source_root=source,checkpoint_root=checkpoints,stage=stage)
    assert result['manifest_sha256']==plan['manifest_sha256'] and result['lock_sha256']==plan['lock_sha256']
    archive=source/(plan['run_id']+'-kaggle')/'dataset'/'source.zip'
    with zipfile.ZipFile(archive) as bundle:
        assert bundle.read('.gpu-control/experiment.json').decode()==manifest_json
        assert bundle.read('.gpu-control/generated-requirements.lock').decode()==lock
        assert bundle.read('train.py')==b'old'
    assert git(repo,'status','--porcelain')=='' and not (repo/'.gpu-control').exists()
    with pytest.raises(ValueError,match='invalid_kaggle_stage'):
        stage_owner_kaggle_to_mounts({**plan,'run_id':'b'*32,'experiment_overlay':{**overlay,'lock_text':lock+'tampered'}},
            account='example',accelerator='NvidiaTeslaT4',source_root=source,checkpoint_root=checkpoints,stage=stage)


def test_stage_sandbox_and_bundle_keep_the_same_bound_arguments(tmp_path):
    arguments=['--output','{output_dir}','--steps','3']
    plan, source, checkpoints, stage=fixture(tmp_path,arguments=arguments)
    _,options=create_owner_kaggle_stage_sandbox(plan,account='example',accelerator='NvidiaTeslaT4',
        app=object(),image=object(),source_volume=object(),checkpoint_volume=object(),
        create=lambda *args,**kwargs:(args,kwargs))
    assert json.loads(options['env']['GPU_CONTROL_ARGUMENTS'])==arguments
    result=stage_owner_kaggle_to_mounts(plan,account='example',accelerator='NvidiaTeslaT4',
        source_token='fixture-token-'+'x'*32,source_root=source,checkpoint_root=checkpoints,stage=stage)
    archive=source/(plan['run_id']+'-kaggle')/'dataset'/'source.zip'
    with zipfile.ZipFile(archive) as bundle:
        assert json.loads(bundle.read('.gpu-control/experiment.json'))['arguments']==arguments
    assert result['manifest_sha256']==plan['manifest_sha256']
    with pytest.raises(ValueError,match='invalid_kaggle_stage'):
        stage_owner_kaggle_to_mounts({**plan,'run_id':'b'*32,'command':['python','train.py','--changed']},
            account='example',accelerator='NvidiaTeslaT4',source_root=source,checkpoint_root=checkpoints,stage=stage)


@pytest.mark.parametrize('dataset_limit', [1024**3, 4 * 1024**3])
def test_stage_entrypoint_reconstructs_exact_argument_vector(tmp_path,monkeypatch,capsys,dataset_limit):
    import owner_kaggle_stage_entrypoint as entrypoint
    arguments=['--output','{output_dir}','--steps','3']
    plan,_,_,_=fixture(tmp_path,arguments=arguments)
    plan['dataset_source_wheel_bytes_limit']=dataset_limit
    _,options=create_owner_kaggle_stage_sandbox(plan,account='example',accelerator='NvidiaTeslaT4',
        app=object(),image=object(),source_volume=object(),checkpoint_volume=object(),
        create=lambda *args,**kwargs:(args,kwargs))
    for name,value in options['env'].items(): monkeypatch.setenv(name,value)
    def invoke(received,**kwargs):
        assert received['command']==['python','train.py',*arguments]
        assert received['manifest']['arguments']==arguments
        assert received['dataset_source_wheel_bytes_limit']==dataset_limit
        return {'state':'fixture'}
    monkeypatch.setattr(entrypoint,'stage_owner_kaggle_to_mounts',invoke)
    entrypoint.main()
    assert json.loads(capsys.readouterr().out)=={'state':'fixture'}


def test_large_kaggle_bundle_uses_bounded_longer_wheel_download(tmp_path):
    plan,source,checkpoints,_=fixture(tmp_path)
    def fetch(_repo, requested, target, *, source_token):
        assert requested==plan['commit']
        subprocess.run(['git','clone','--bare',str(tmp_path/'repo'),str(target)],check=True,capture_output=True)
    def download(_lock,destination,*,python_version,max_total_bytes,timeout):
        assert max_total_bytes==4*1024**3 and timeout==300
        destination.mkdir()
        wheel=b'locked wheel fixture'; (destination/'example-1.0-py3-none-any.whl').write_bytes(wheel)
        return {'packages':1,'bytes':len(wheel),
            'sha256':hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode()).hexdigest()}
    binding=stage_to_mounts(plan['repository'],plan['commit'],plan['run_id'],source_root=source,
        checkpoint_root=checkpoints,source_token='fixture-token-'+'x'*32,fetch=fetch,download=download,
        max_dataset_bytes=4*1024**3)
    assert binding['commit']==plan['commit']


def test_failed_assembly_cleans_only_this_new_stage(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    (source / 'other-owner-data').mkdir()
    with pytest.raises(ValueError, match='training_source_binding_mismatch'):
        stage_owner_kaggle_to_mounts({**plan, 'manifest_sha256': '0' * 64}, account='example',
            accelerator='NvidiaTeslaT4', source_token='fixture-token-' + 'x' * 32,
            source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert (source / 'other-owner-data').is_dir()
    assert not (source / plan['run_id']).exists()
    assert not (checkpoints / plan['run_id']).exists()
    assert not (source / (plan['run_id'] + '-kaggle')).exists()


def test_existing_target_is_never_removed(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    target = source / (plan['run_id'] + '-kaggle')
    target.mkdir()
    (target / 'keep').write_text('existing')
    with pytest.raises(ValueError, match='training_stage_already_exists'):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert (target / 'keep').read_text() == 'existing'
    assert not (source / plan['run_id']).exists()


def test_target_created_by_another_writer_after_preflight_is_not_removed(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    target = source / (plan['run_id'] + '-kaggle')
    def racing_assemble(path, **_kwargs):
        path.mkdir()
        (path / 'keep').write_text('other writer')
        raise FileExistsError('target collision')
    with pytest.raises(FileExistsError):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints,
            stage=stage, assemble=racing_assemble)
    assert (target / 'keep').read_text() == 'other writer'
    assert not (source / plan['run_id']).exists()
    assert not (checkpoints / plan['run_id']).exists()


def test_checkpoint_created_by_another_writer_is_never_deleted(tmp_path):
    plan, source, checkpoints, _ = fixture(tmp_path)
    collision = checkpoints / plan['run_id']
    # The directory appears after the initial check while source fetch runs.
    def racing_stage(*args, **kwargs):
        def fetch(_repo, _commit, target, *, source_token):
            collision.mkdir()
            (collision / 'keep').write_text('other writer')
            subprocess.run(['git', 'clone', '--bare', str(tmp_path / 'repo'), str(target)], check=True, capture_output=True)
        def download(_lock, destination, *, python_version, max_total_bytes=None):
            destination.mkdir()
            wheel = b'locked wheel fixture'
            (destination / 'example-1.0-py3-none-any.whl').write_bytes(wheel)
            return {'packages': 1, 'bytes': len(wheel),
                    'sha256': hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode()).hexdigest()}
        return stage_to_mounts(*args, **kwargs, fetch=fetch, download=download)
    with pytest.raises(FileExistsError):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=racing_stage)
    assert (collision / 'keep').read_text() == 'other writer'
    assert not (source / plan['run_id']).exists()


def test_created_directory_with_unreadable_identity_is_reported_unknown(tmp_path, monkeypatch):
    plan, source, checkpoints, stage = fixture(tmp_path)
    target = source / plan['run_id']
    original = Path.lstat
    def fail_identity(path, *args, **kwargs):
        if path == target and path.exists():
            raise OSError('simulated identity failure')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'lstat', fail_identity)
    with pytest.raises(ValueError, match='stage_cleanup_unconfirmed'):
        stage_owner_kaggle_to_mounts(plan, account='example', accelerator='NvidiaTeslaT4',
            source_token='fixture-token-' + 'x' * 32, source_root=source, checkpoint_root=checkpoints, stage=stage)
    assert target.exists(), 'unknown ownership must not trigger deletion'


def test_stage_sandbox_is_bounded_and_receives_no_provider_credentials(tmp_path):
    plan, _, _, _ = fixture(tmp_path)
    args, options = create_owner_kaggle_stage_sandbox(plan, account='example', accelerator='NvidiaTeslaT4',
        app=object(), image=object(), source_volume=object(), checkpoint_volume=object(),
        source_token='fixture-token-' + 'x' * 32, create=lambda *args, **kwargs: (args, kwargs))
    assert args == ('python', '/root/site-modal/owner_kaggle_stage_entrypoint.py')
    assert options['runtime'] == 'gvisor' and 'gpu' not in options
    assert options['timeout'] == 600 and options['cpu'] == (1, 1) and options['memory'] == (1024, 1024)
    assert options['outbound_domain_allowlist'] == ['github.com', 'pypi.org', 'files.pythonhosted.org']
    assert options['env']['GPU_CONTROL_SOURCE_TOKEN'] == 'fixture-token-' + 'x' * 32
    assert all(not any(name in key for name in ('KAGGLE_API_TOKEN', 'RUNPOD', 'HF_TOKEN', 'HMAC'))
               for key in options['env'])
    selected={**plan,'kaggle_runtime_package_names':['torch'],'kaggle_runtime_packages':{'torch':'2.0.0'}}
    _, selected_options = create_owner_kaggle_stage_sandbox(selected, account='example', accelerator='NvidiaTeslaT4',
        app=object(), image=object(), source_volume=object(), checkpoint_volume=object(),
        create=lambda *args, **kwargs:(args, kwargs))
    assert json.loads(selected_options['env']['GPU_CONTROL_KAGGLE_RUNTIME_SELECTION']) == {
        'names':['torch'],'packages':{'torch':'2.0.0'}}
    manifest={'schema_version':1,'task':'train','entrypoint':'train.py','python_version':'3.11',
        'dependencies_lock':'.gpu-control/generated-requirements.lock','gpu_profiles':['T4'],
        'outputs':['metrics.json','checkpoints']}
    overlay={'manifest_json':json.dumps(manifest,separators=(',',':')),'lock_text':'x==1.0 --hash=sha256:'+'a'*64+'\n'}
    inline={**plan,'manifest':manifest,'dependencies_lock':manifest['dependencies_lock'],
        'manifest_sha256':hashlib.sha256(overlay['manifest_json'].encode()).hexdigest(),
        'lock_sha256':hashlib.sha256(overlay['lock_text'].encode()).hexdigest(),'experiment_overlay':overlay}
    _, inline_options=create_owner_kaggle_stage_sandbox(inline,account='example',accelerator='NvidiaTeslaT4',
        app=object(),image=object(),source_volume=object(),checkpoint_volume=object(),create=lambda *a,**k:(a,k))
    assert json.loads(inline_options['env']['GPU_CONTROL_EXPERIMENT_OVERLAY'])==overlay
    with pytest.raises(ValueError):
        create_owner_kaggle_stage_sandbox({**selected,'kaggle_runtime_packages':{'other':'2.0.0'}},
            account='example',accelerator='NvidiaTeslaT4',app=None,image=None,source_volume=None,checkpoint_volume=None,
            create=lambda *a, **k:pytest.fail('must not create'))
    with pytest.raises(ValueError):
        create_owner_kaggle_stage_sandbox({**plan, 'command': ['bash', '-c', 'bad']}, account='example',
            accelerator='NvidiaTeslaT4', app=None, image=None, source_volume=None, checkpoint_volume=None,
            create=lambda *a, **k: pytest.fail('must not create'))


def test_upload_sandbox_uses_fixed_budget_read_only_input_and_only_dedicated_secret():
    from custom_training_sandbox import create_owner_kaggle_upload_sandbox
    run = 'a' * 32
    plan = {'run_id': run, 'provider': 'kaggle', 'execution_kind': 'owner_selected_python',
        'dataset_upload_runtime_seconds': 60, 'provider_max_cost_microusd': 0,
        'paid_fallback_allowed': False, 'kaggle_owner': 'example'}
    ticket = {'run_id': run, 'source_sha256': 'b' * 64, 'wheelhouse_sha256': 'c' * 64, 'binding_sha256': 'd' * 64}
    class Volume:
        def with_mount_options(self, **kwargs): return kwargs
    calls = []
    create_owner_kaggle_upload_sandbox(plan, ticket, app='app', image='fixed-image', source_volume=Volume(),
        create=lambda *args, **kwargs: calls.append((args, kwargs)), kaggle_secret='dedicated-secret')
    args, opts = calls[0]
    assert args == ('python', '/root/site-modal/owner_kaggle_upload_entrypoint.py')
    assert opts['timeout'] == 60 and opts['cpu'] == (1, 1) and opts['memory'] == (1024, 1024)
    assert opts['volumes']['/dataset'] == {'sub_path': f'/{run}-kaggle/dataset', 'read_only': True}
    assert opts['secrets'] == ['dedicated-secret']
    assert opts['outbound_domain_allowlist'] == ['api.kaggle.com', 'storage.googleapis.com', 'www.googleapis.com']
    assert opts['env']['GPU_CONTROL_DATASET_MAX_BYTES'] == str(64 * 1024**2)
    assert not any('TOKEN' in key for key in opts['env'])
    assert 'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN' not in opts['env']
    create_owner_kaggle_upload_sandbox(plan, ticket, app='app', image='fixed-image', source_volume=Volume(),
        create=lambda *args, **kwargs: calls.append((args, kwargs)), kaggle_secret='temporary-secret',
        ephemeral_admin=True)
    assert calls[-1][1]['secrets'] == ['temporary-secret']
    assert calls[-1][1]['env']['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] == 'true'
    create_owner_kaggle_upload_sandbox({**plan, 'dataset_source_wheel_bytes_limit': 1024**3}, ticket,
        app='app', image='fixed-image', source_volume=Volume(),
        create=lambda *args, **kwargs: calls.append((args, kwargs)), kaggle_secret='dedicated-secret')
    assert calls[-1][1]['env']['GPU_CONTROL_DATASET_MAX_BYTES'] == str(1024**3)
    long_plan={**plan, 'dataset_source_wheel_bytes_limit':4 * 1024**3,
        'dataset_upload_runtime_seconds':300,'dataset_verification_runtime_seconds':300}
    create_owner_kaggle_upload_sandbox(long_plan, ticket, app='app', image='fixed-image', source_volume=Volume(),
        create=lambda *args, **kwargs: calls.append((args, kwargs)), kaggle_secret='dedicated-secret')
    assert calls[-1][1]['timeout'] == 300
    assert calls[-1][1]['env']['GPU_CONTROL_DATASET_MAX_BYTES'] == str(4 * 1024**3)
    assert calls[-1][1]['env']['GPU_CONTROL_UPLOAD_RUNTIME_SECONDS'] == '300'
    with pytest.raises(ValueError):
        create_owner_kaggle_upload_sandbox({**plan, 'dataset_upload_runtime_seconds':300}, ticket,
            app='app', image='fixed-image', source_volume=Volume(), create=lambda *a, **kw: pytest.fail('must not create'),
            kaggle_secret='dedicated-secret')
    with pytest.raises(ValueError):
        create_owner_kaggle_upload_sandbox({**plan, 'dataset_source_wheel_bytes_limit': True}, ticket,
            app='app', image='fixed-image', source_volume=Volume(), create=lambda *a, **kw: pytest.fail('must not create'),
            kaggle_secret='dedicated-secret')
    with pytest.raises(ValueError):
        create_owner_kaggle_upload_sandbox({**plan, 'dataset_upload_runtime_seconds': 61}, ticket,
            app='app', image='fixed-image', source_volume=Volume(), create=lambda *a, **kw: pytest.fail('must not create'),
            kaggle_secret='dedicated-secret')


def test_kernel_sandbox_is_fixed_isolated_and_scoped_to_run():
    from custom_training_sandbox import create_owner_kaggle_kernel_sandbox
    run = 'a' * 32
    plan = {'run_id':run, 'provider':'kaggle', 'execution_kind':'owner_selected_python',
        'kernel_push_runtime_seconds':60, 'provider_max_cost_microusd':0, 'paid_fallback_allowed':False,
        'kaggle_owner':'example', 'accelerator':'NvidiaTeslaT4', 'runtime_seconds':300}
    ticket = {'run_id':run, 'runner_sha256':'b'*64, 'dataset_version':1, 'binding_sha256':'c'*64}
    class Volume:
        object_id = 'vo-123456789'
        def with_mount_options(self, **kwargs): return kwargs
    calls=[]
    create_owner_kaggle_kernel_sandbox(plan,ticket,app='app',image='fixed',source_volume=Volume(),
        create=lambda *args,**kw: calls.append((args,kw)),kaggle_secret='dedicated')
    args, opts=calls[0]
    assert args == ('python','/root/site-modal/owner_kaggle_kernel_entrypoint.py')
    assert opts['timeout']==60 and opts['cpu']==(1,1) and opts['memory']==(1024,1024)
    assert opts['env']['GPU_CONTROL_KERNEL_VOLUME_ID'] == Volume.object_id
    assert opts['volumes']['/kernel']=={'sub_path':f'/{run}-kaggle/kernel','read_only':True}
    assert opts['secrets']==['dedicated'] and opts['outbound_domain_allowlist']==['api.kaggle.com']
    assert not any('TOKEN' in key for key in opts['env'])
    assert 'GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN' not in opts['env']
    create_owner_kaggle_kernel_sandbox(plan,ticket,app='app',image='fixed',source_volume=Volume(),
        create=lambda *args,**kw: calls.append((args,kw)),kaggle_secret='temporary',ephemeral_admin=True)
    assert calls[-1][1]['secrets'] == ['temporary']
    assert calls[-1][1]['env']['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] == 'true'
