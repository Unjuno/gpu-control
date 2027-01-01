import io
import json

from owner_runpod_input_backend import OwnerRunpodInputBackend
from owner_runpod_stage_bridge import describe_owner_runpod_bundle
from test_owner_runpod_stage_bridge import fixture
from test_owner_runpod_stage_entrypoint import Volume, request


class Sandbox:
    def __init__(self, tags, result, code=0):
        self.tags, self.stdout, self.code = tags, io.StringIO(json.dumps(result)), code
        self.object_id = 'sb-12345678'

    def get_tags(self):
        return self.tags

    def poll(self):
        return self.code

    def terminate(self, wait=False):
        assert wait is True


def test_start_uses_one_shot_claim_and_ambiguous_create_is_not_retried(tmp_path):
    args = fixture(tmp_path)
    calls, claims = [], []
    def create(*a, **kw):
        calls.append((a, kw))
        raise TimeoutError()
    def claim():
        claims.append(1)
        return len(claims) == 1
    backend = OwnerRunpodInputBackend(app=None, image=object(), source_volume=Volume(), create=create, lookup=lambda _: None)
    assert backend.start(request(args), claim=claim) == {'state': 'uncertain'}
    assert backend.start(request(args), claim=claim) == {'state': 'uncertain'}
    assert len(calls) == 1
    assert backend.inspect(request(args)) == {'state': 'uncertain', 'cleanup': 'unknown'}


def test_inspect_validates_run_and_plan_before_exposing_metadata(tmp_path):
    args = fixture(tmp_path)
    req = request(args)
    metadata = describe_owner_runpod_bundle(**{k:args[k] for k in (
        'objects','wheelhouse','plan','stage_binding','owner','plan_fingerprint','saved_plan_json')})
    tags = {'gpu-control-run':args['plan']['run_id'], 'gpu-control-operation':'runpod_input_describe',
            'gpu-control-plan':args['plan_fingerprint']}
    stage = Sandbox(tags, {'state':'described', 'metadata':metadata})
    backend = OwnerRunpodInputBackend(app=None, image=None, source_volume=None, create=None, lookup=lambda _:stage)
    assert backend.inspect(req) == {'state':'described', 'metadata':metadata, 'cleanup':'unknown',
        'stage_stop':{'sandbox_id':'sb-12345678','commit':args['plan']['commit'],'exit_code':0}}
    stage.tags = {**tags, 'gpu-control-plan':'0' * 64}
    assert backend.inspect(req) == {'state':'uncertain', 'cleanup':'unknown'}
    stage.tags = tags
    stage.stdout = io.StringIO(json.dumps({'state':'described', 'metadata':{**metadata, 'commit':'0'*40}}))
    assert backend.inspect(req) == {'state':'uncertain', 'cleanup':'unknown'}
    stage.code = None
    assert backend.inspect(req) == {'state':'preparing'}


def test_upload_result_rejects_extra_data_and_mismatched_source(tmp_path):
    args = fixture(tmp_path)
    req = request(args, 'upload')
    tags = {'gpu-control-run':args['plan']['run_id'], 'gpu-control-operation':'runpod_input_upload',
            'gpu-control-plan':args['plan_fingerprint'], 'gpu-control-worker':args['worker_fingerprint']}
    result = {'state':'staged', 'source_sha256':args['worker_plan']['source_sha256'], 'wheelhouse_sha256':'e'*64}
    stage = Sandbox(tags, result)
    backend = OwnerRunpodInputBackend(app=None, image=None, source_volume=None, create=None, lookup=lambda _:stage)
    assert backend.inspect(req) == {**result, 'cleanup':'unknown',
        'stage_stop':{'sandbox_id':'sb-12345678','commit':args['plan']['commit'],'exit_code':0}}
    stage.stdout = io.StringIO(json.dumps({**result, 'unexpected':'not returned'}))
    assert backend.inspect(req) == {'state':'uncertain', 'cleanup':'unknown'}


def test_source_stage_is_claimed_once_and_recovered_only_for_exact_plan(tmp_path):
    args = fixture(tmp_path)
    req = {key:args[key] for key in ('owner','plan_fingerprint','saved_plan_json','plan')}
    calls, claims = [], []
    def create(*a, **kw):
        calls.append(kw)
        raise TimeoutError()
    def claim():
        claims.append(1)
        return len(claims) == 1
    tags = {'gpu-control-run':args['plan']['run_id'], 'gpu-control-operation':'runpod_source',
            'gpu-control-plan':args['plan_fingerprint'], 'gpu-control-commit':args['plan']['commit']}
    source = Sandbox(tags, {'state':'source_ready','binding':args['stage_binding']})
    backend = OwnerRunpodInputBackend(app=None,image=object(),source_volume=Volume(),checkpoint_volume=Volume(),
                                      create=create,lookup=lambda _:source,reload_source=lambda:None,reload_output=lambda:None)
    assert backend.start_source(req,claim=claim) == {'state':'uncertain'}
    assert backend.start_source(req,claim=claim) == {'state':'uncertain'}
    assert len(calls) == 1
    assert backend.inspect_source(req) == {'state':'source_ready','binding':args['stage_binding'],'cleanup':'unknown',
        'stage_stop':{'sandbox_id':'sb-12345678','commit':args['plan']['commit'],'exit_code':0}}
    source.tags = {**tags, 'gpu-control-commit':'0'*40}
    assert backend.inspect_source(req) == {'state':'uncertain','cleanup':'unknown'}


def test_capacity_failure_requires_both_volumes_absent_and_an_exact_stopped_sender(tmp_path,monkeypatch):
    from owner_runpod_input_backend import _run_directories_absent
    result={'state':'blocked', 'reason':'RUNPOD_DEPENDENCY_SIZE_EXCEEDED'}
    args=fixture(tmp_path)
    req={key:args[key] for key in ('owner','plan_fingerprint','saved_plan_json','plan')}
    run=args['plan']['run_id']
    tags={'gpu-control-run':run, 'gpu-control-operation':'runpod_source',
          'gpu-control-plan':args['plan_fingerprint'], 'gpu-control-commit':args['plan']['commit']}
    roots=(tmp_path/'source', tmp_path/'checkpoint')
    assert not _run_directories_absent(run,roots)
    for path in roots:
        path.mkdir()
    assert not _run_directories_absent('../invalid',roots)
    assert _run_directories_absent(run,roots)
    monkeypatch.setattr('owner_runpod_input_backend._run_directories_absent',
                        lambda key:_run_directories_absent(key,roots))
    def inspect(sender):
        events=[]
        backend=OwnerRunpodInputBackend(app=None,image=None,source_volume=None,create=None,lookup=lambda _:sender,
            reload_source=lambda:events.append('source'),reload_output=lambda:events.append('output'))
        return backend.inspect_source(req),events

    unknown={'state':'uncertain','cleanup':'unknown'}
    assert inspect(Sandbox(tags,result))==(result,['source','output'])
    assert inspect(Sandbox(tags,result,code=1))[0]==unknown
    assert inspect(Sandbox({**tags,'gpu-control-commit':'0'*40},result))[0]==unknown
    assert inspect(Sandbox(tags,{**result,'unexpected':'text'}))[0]==unknown
    (roots[0]/run).symlink_to(tmp_path/'missing')
    assert inspect(Sandbox(tags,result))[0]==unknown
    (roots[0]/run).unlink()
    (roots[1]/run).mkdir()
    assert inspect(Sandbox(tags,result))[0]==unknown
