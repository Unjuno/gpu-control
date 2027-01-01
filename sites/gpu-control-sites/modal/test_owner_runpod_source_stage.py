import hashlib
import json

import pytest

from custom_training_sandbox import create_owner_runpod_source_sandbox
from owner_runpod_source_stage import stage
from test_owner_runpod_stage_bridge import fixture


def request(args):
    return {name: args[name] for name in ('owner', 'plan_fingerprint', 'saved_plan_json', 'plan')}


def test_source_stage_binds_exact_owner_commit_and_stage_marker(tmp_path):
    args = fixture(tmp_path)
    calls = []
    def stage_fn(*a, **kw):
        calls.append((a, kw))
        return args['stage_binding']
    assert stage(request(args), source_token='x' * 30, stage_fn=stage_fn) == {
        'state': 'source_ready', 'binding': args['stage_binding']}
    assert calls[0][0] == (args['plan']['repository'], args['plan']['commit'], args['plan']['run_id'])
    assert calls[0][1]['source_token'] == 'x' * 30
    with pytest.raises(ValueError):
        stage({**request(args), 'owner':'other'}, stage_fn=stage_fn)
    with pytest.raises(ValueError):
        stage(request(args), stage_fn=lambda *a, **k:{**args['stage_binding'], 'commit':'0'*40})


def test_source_stage_passes_bound_inline_manifest_without_changing_repo(tmp_path):
    args = fixture(tmp_path)
    plan = args['plan']
    manifest = {**plan['manifest'], 'dependencies_lock':'.gpu-control/generated-requirements.lock'}
    manifest_json = json.dumps(manifest, separators=(',', ':'))
    lock = 'example==1.0 --hash=sha256:' + 'a'*64 + '\n'
    plan.update(manifest=manifest, dependencies_lock=manifest['dependencies_lock'],
        manifest_sha256=hashlib.sha256(manifest_json.encode()).hexdigest(),
        lock_sha256=hashlib.sha256(lock.encode()).hexdigest(),
        experiment_overlay={'manifest_json':manifest_json, 'lock_text':lock})
    args['saved_plan_json'] = json.dumps({k:v for k,v in plan.items() if k!='run_id'}, ensure_ascii=False, separators=(',', ':'))
    args['plan_fingerprint'] = hashlib.sha256(json.dumps([args['owner'],args['saved_plan_json']], ensure_ascii=False,
        separators=(',', ':')).encode()).hexdigest()
    binding = {**args['stage_binding'], 'manifest_sha256':plan['manifest_sha256'],
        'lock_sha256':plan['lock_sha256'], 'dependencies_lock':plan['dependencies_lock']}
    calls = []
    def stage_fn(*a, **kw):
        calls.append(kw)
        return binding
    assert stage(request(args), stage_fn=stage_fn)['state'] == 'source_ready'
    assert calls[0]['experiment_overlay'] == plan['experiment_overlay']


def test_sandbox_limits_network_and_binds_run_tags(tmp_path):
    args = fixture(tmp_path)
    def create(*a, **kw):
        return a, kw
    params = dict(app=None, image=object(), source_volume=object(), checkpoint_volume=object(), create=create)
    _, options = create_owner_runpod_source_sandbox(request(args), source_token='x'*30, **params)
    assert options['tags']['gpu-control-plan'] == args['plan_fingerprint']
    assert options['tags']['gpu-control-commit'] == args['plan']['commit']
    assert options['outbound_domain_allowlist'] == ['github.com','pypi.org','files.pythonhosted.org']
    assert options['env']['GPU_CONTROL_SOURCE_TOKEN'] == 'x'*30
    with pytest.raises(ValueError):
        create_owner_runpod_source_sandbox({**request(args),'owner':'other'}, **params)


@pytest.mark.parametrize('sizes', [(1024**3+1,), (1024**3-1, 1024**3, 2)])
def test_runpod_rejects_oversized_locked_set_before_download(tmp_path, sizes):
    from test_custom_training_dependencies import wheel, lock_for, fake_opener
    args = fixture(tmp_path)
    lock = tmp_path / 'synthetic.lock'
    packages = {f'demo{n}':b'x' for n in range(len(sizes))}
    lock_for(lock, packages)
    items = [wheel(name, b'x', size=size) for name, size in zip(packages, sizes)]
    calls = []

    def run_stage(*_args, download, **_kwargs):
        return download(lock, tmp_path / 'download', python_version='3.12',
                        open_url=fake_opener(items, {}, calls))

    with pytest.raises(ValueError, match='training_wheelhouse_too_large'):
        stage(request(args), stage_fn=run_stage)
    assert len(calls) == len(items) and all(url.startswith('https://pypi.org/') for url in calls)
    assert not (tmp_path / 'download').exists()


def test_runpod_capacity_is_bound_to_approved_image_and_never_exceeds_global_limit(tmp_path):
    from custom_training_backend import CustomTrainingBackend
    from custom_training_dependencies import runpod_wheel_limit
    args = fixture(tmp_path)
    plan = args['plan']
    oversize = {**args['stage_binding'], 'wheelhouse_packages':29,'wheelhouse_bytes':4_145_157_860}
    image = 'sha256:' + 'b'*64
    grant = {'wheelhouse_limit_bytes':4*1024**3, 'large_input_worker_digest':image}
    extended = {**plan, 'image_digest':image, 'provider_charge_hard_capped':True,
                'release_bound':True, 'funding':grant}
    for alternate in (plan, {**extended,'release_bound':False}, {**extended,'provider_charge_hard_capped':False},
                      {**extended,'image_digest':'sha256:'+'c'*64},
                      {**extended,'funding':{**grant,'wheelhouse_limit_bytes':4*1024**3+1}}):
        assert runpod_wheel_limit(alternate) == 2*1024**3
        assert not CustomTrainingBackend.valid_runpod_stage_binding(oversize, alternate)
    assert runpod_wheel_limit(extended) == 4*1024**3
    assert CustomTrainingBackend.valid_runpod_stage_binding(oversize, extended)
    assert not CustomTrainingBackend.valid_runpod_stage_binding({**oversize,'wheelhouse_bytes':4*1024**3+1},extended)


def test_stager_only_reports_fixed_size_failure_and_never_converts_a_cleanup_fault(monkeypatch,capsys):
    import owner_runpod_source_stage as module
    def run(reason):
        def fail(*a,**kw):
            raise ValueError(reason)
        monkeypatch.setattr(module,'stage',fail)
        monkeypatch.setenv('GPU_CONTROL_RUNPOD_SOURCE_REQUEST','{}')
        module.main()
    run('training_wheelhouse_too_large')
    assert json.loads(capsys.readouterr().out)=={'state':'blocked','reason':'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'}
    for reason in ('stage_cleanup_unconfirmed','training_wheel_hash_mismatch','unexpected raw data'):
        with pytest.raises(ValueError):
            run(reason)
        assert not capsys.readouterr().out
