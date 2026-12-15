import hashlib
import json

import pytest

from canonical_json import canonical_json_bytes
from owner_runpod_source import assemble_owner_runpod_inputs
from owner_runpod_stage_bridge import describe_owner_runpod_bundle, stage_owner_runpod_bundle
from test_owner_runpod_source import fixture as source_fixture


def fixture(tmp_path):
    repo,wheels,plan,binding=source_fixture(tmp_path)
    owner='owner';plan['image_digest']='sha256:'+'d'*64
    saved=json.dumps({k:v for k,v in plan.items() if k!='run_id'},ensure_ascii=False,separators=(',',':'))
    fingerprint=hashlib.sha256(json.dumps([owner,saved],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    source,packaged,metadata=assemble_owner_runpod_inputs(objects=repo,wheelhouse=wheels,plan=plan,stage_binding=binding)
    source.close();packaged.close();manifest=plan['manifest']
    worker={'schema_version':1,'run_id':plan['run_id'],'owner_binding_sha256':hashlib.sha256(owner.encode()).hexdigest(),
      'repository':plan['repository'],'commit':plan['commit'],'source_sha256':metadata['source']['sha256'],
      'manifest_sha256':plan['manifest_sha256'],'dependencies_lock':plan['dependencies_lock'],
      'lock_sha256':plan['lock_sha256'],'wheelhouse_sha256':metadata['wheelhouse_digest'],
      'entrypoint':manifest['entrypoint'],'arguments':manifest.get('arguments',[]),'outputs':manifest['outputs'],
      'gpu':plan['gpu_profile'],'runtime_seconds':plan['runtime_seconds'],'max_cost_microusd':plan['max_cost_microusd'],
      'image_digest':plan['image_digest'],'expires_at':2000000000}
    worker_fp=hashlib.sha256(canonical_json_bytes(worker)).hexdigest()
    return {'objects':repo,'wheelhouse':wheels,'plan':plan,'stage_binding':binding,'owner':owner,
      'plan_fingerprint':fingerprint,'saved_plan_json':saved,'worker_plan':worker,'worker_fingerprint':worker_fp,
      'key':b'k'*32}


def test_verified_snapshot_and_wheels_are_uploaded_in_order(tmp_path):
    args=fixture(tmp_path);calls=[]
    class Transport:
        def __init__(self,key,plan,fingerprint):
            assert key==args['key'] and plan==args['worker_plan'] and fingerprint==args['worker_fingerprint']
        def upload(self,kind,stream,size,sha256):
            data=stream.read();assert len(data)==size and hashlib.sha256(data).hexdigest()==sha256
            calls.append(kind);return True
        def close(self): calls.append('closed')
    result=stage_owner_runpod_bundle(**args,transport_factory=Transport)
    assert result['state']=='staged' and calls==['source','wheelhouse','closed']


def test_ambiguous_first_upload_stops_without_uploading_wheels(tmp_path):
    args=fixture(tmp_path);calls=[]
    class Transport:
        def __init__(self,*_args): pass
        def upload(self,kind,*_args): calls.append(kind);return False
        def close(self): calls.append('closed')
    assert stage_owner_runpod_bundle(**args,transport_factory=Transport)=={'state':'uncertain','stage':'source'}
    assert calls==['source','closed']


def test_mismatched_plan_or_worker_cannot_upload(tmp_path):
    args=fixture(tmp_path);calls=[]
    class Transport:
        def __init__(self,*_args): calls.append('created')
    with pytest.raises(ValueError):
        stage_owner_runpod_bundle(**{**args,'worker_plan':{**args['worker_plan'],'commit':'0'*40}},transport_factory=Transport)
    with pytest.raises(ValueError):
        stage_owner_runpod_bundle(**{**args,'plan_fingerprint':'0'*64},transport_factory=Transport)
    assert calls==[]


def test_preflight_rebuilds_identical_inputs_and_requires_owner_binding(tmp_path):
    args=fixture(tmp_path)
    names=('objects','wheelhouse','plan','stage_binding','owner','plan_fingerprint','saved_plan_json')
    preflight={name:args[name] for name in names}
    first=describe_owner_runpod_bundle(**preflight)
    second=describe_owner_runpod_bundle(**preflight)
    assert first==second
    assert first['source']['sha256']==args['worker_plan']['source_sha256']
    assert first['wheelhouse_digest']==args['worker_plan']['wheelhouse_sha256']
    with pytest.raises(ValueError):
        describe_owner_runpod_bundle(**{**preflight,'owner':'another owner'})
