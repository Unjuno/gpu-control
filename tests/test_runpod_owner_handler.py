"""Offline owner-source handler tests; no provider job or GPU is started."""

import asyncio
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
import zipfile

import pytest


_ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(_ROOT / "sites/gpu-control-sites/modal"))
sys.path.insert(0, str(_ROOT / "workloads/runpod-owner"))
_SPEC = importlib.util.spec_from_file_location(
    "runpod_owner_handler", _ROOT / "workloads/runpod-owner/serverless_handler.py")
handler = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(handler)
IMAGE = "sha256:" + "a" * 64


async def allow_claim(*_args):
    return True


async def store_output(_run, _owner, path, stream, size, checksum):
    data = stream.read()
    assert len(data) == size and hashlib.sha256(data).hexdigest() == checksum
    return {"artifact_id":hashlib.sha256(path.encode()).hexdigest(), "size_bytes":size,
            "sha256":checksum, "durable":True}


def archive(files, compression=zipfile.ZIP_STORED):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=compression) as bundle:
        for name, content in files.items():
            bundle.writestr(name, content)
    return stream.getvalue()


def fingerprint(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


@pytest.fixture
def job_request(monkeypatch):
    monkeypatch.setenv("GPU_CONTROL_IMAGE_DIGEST", IMAGE)
    monkeypatch.setattr(handler, "_assigned_gpu_matches", lambda _profile: True)
    manifest = {"schema_version":1,"task":"train","entrypoint":"train.py","arguments":["--steps","2"],
                "dependencies_lock":"requirements.lock","gpu_profiles":["T4"],"python_version":"3.12",
                "outputs":["metrics.json","checkpoint/model.bin"]}
    manifest_bytes = json.dumps(manifest, separators=(",", ":")).encode()
    lock = ("example==1.0 --hash=sha256:" + "d" * 64 + "\n").encode()
    source = archive({".gpu-control/experiment.json":manifest_bytes,"requirements.lock":lock,"train.py":b"pass\n"})
    wheel = b"offline-test-wheel"
    wheels = archive({"example-1.0-py3-none-any.whl":wheel})
    plan = {"schema_version":1,"run_id":"b"*32,"owner_binding_sha256":"c"*64,"repository":"Unjuno/model",
            "commit":"d"*40,"source_sha256":hashlib.sha256(source).hexdigest(),
            "manifest_sha256":hashlib.sha256(manifest_bytes).hexdigest(),"dependencies_lock":"requirements.lock",
            "lock_sha256":hashlib.sha256(lock).hexdigest(),
            "wheelhouse_sha256":hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode()).hexdigest(),
            "entrypoint":"train.py","arguments":["--steps","2"],"outputs":manifest["outputs"],"gpu":"T4",
            "runtime_seconds":60,"max_cost_microusd":100000,"image_digest":IMAGE,"expires_at":int(time.time())+300}
    return {"input":{"plan":plan,"plan_fingerprint":fingerprint(plan),
                     "source_base64":base64.b64encode(source).decode(),"wheelhouse_base64":base64.b64encode(wheels).decode()}}


@pytest.mark.parametrize("sample", [None, "descendant_sm_sample"])
def test_pinned_job_returns_only_bounded_outputs_and_never_claims_gpu_or_provider_cleanup(job_request, monkeypatch, sample):
    async def run(_source, output, _wheels, *_args):
        (output / "metrics.json").write_text('{"loss": 1.0}')
        (output / "checkpoint").mkdir()
        (output / "checkpoint/model.bin").write_bytes(b"checkpoint")
        return {"state":"succeeded", "exit_code":0, "gpu_used":None, "output":"fixture log","worker_gpu_observation":sample, "output_truncated":False}
    monkeypatch.setattr(handler, "run_isolated_cancellable", run)
    worker = handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output)
    result = asyncio.run(worker.handler(job_request))
    assert result["state"] == "completed_gpu_unverified"
    assert result["gpu_used"] is None and result["cleanup"] == "unknown"
    assert result.get("worker_gpu_observation") == sample
    assert result["artifact_transport"] == "owner_store"
    assert result["run_id"] == job_request["input"]["plan"]["run_id"]
    assert [item["path"] for item in result["artifacts"]] == ["metrics.json", "checkpoint/model.bin"]
    assert result["artifacts"][1]["sha256"] == hashlib.sha256(b"checkpoint").hexdigest()
    assert result["metrics"] == {"loss": 1.0}
    assert asyncio.run(worker.handler(job_request))["reason"] == "WORKER_ALREADY_USED"


def test_failed_isolated_process_returns_a_storable_failure_without_process_output(job_request, monkeypatch, capsys):
    async def bad_exit(*_args, **_kwargs):
        return {"state": "failed", "exit_code": 1, "gpu_used": None,
                "output": "private-workload-output", "output_truncated": False}

    monkeypatch.setattr(handler, "run_isolated_cancellable", bad_exit)
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))
    assert result == {"state": "failed", "reason": "OWNER_RUNPOD_EXECUTION_FAILED",
                      "gpu_used": None, "cleanup": "unknown"}
    assert capsys.readouterr().out.strip() == "owner_worker_failure_phase=isolated_process_exit"


def test_assigned_gpu_mismatch_stops_before_repository_execution(job_request, monkeypatch):
    monkeypatch.setattr(handler, '_assigned_gpu_matches', lambda _profile: False)
    async def forbidden(*_args, **_kwargs):
        raise AssertionError('repository code must not run')
    monkeypatch.setattr(handler, 'run_isolated_cancellable', forbidden)
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))
    assert result == {'state':'failed','reason':'RUNPOD_GPU_IDENTITY_UNVERIFIED','gpu_used':None,'cleanup':'unknown'}


def test_assigned_gpu_probe_rejects_missing_wrong_and_multiple_devices(monkeypatch):
    from types import SimpleNamespace
    for output, expected in [(b'NVIDIA L4\n', True), (b'NVIDIA T4\n', False),
                             (b'NVIDIA L4\nNVIDIA L4\n', False), (b'\xff', False)]:
        monkeypatch.setattr(handler.subprocess, 'run', lambda *_a, **_k: SimpleNamespace(stdout=output))
        assert handler._assigned_gpu_matches('L4') is expected
    def missing(*_args, **_kwargs):
        raise FileNotFoundError()
    monkeypatch.setattr(handler.subprocess, 'run', missing)
    assert handler._assigned_gpu_matches('L4') is False


def test_worker_uses_the_bound_claim_transport_before_running_repository(job_request, monkeypatch):
    from claim_transport import OwnerClaimTransport
    sent = []
    claim = OwnerClaimTransport(bytes([7]) * 32)
    def send(body):
        sent.append(body)
        return True
    monkeypatch.setattr(OwnerClaimTransport, '_send_once', staticmethod(send))
    async def run(_source, output, _wheels, *_args):
        assert len(sent) == 1
        (output / 'metrics.json').write_text('{"loss":1}')
        (output / 'checkpoint').mkdir()
        (output / 'checkpoint/model.bin').write_bytes(b'checkpoint')
        return {'state':'succeeded','exit_code':0,'gpu_used':None,'output':'','output_truncated':False}
    monkeypatch.setattr(handler, 'run_isolated_cancellable', run)
    result = asyncio.run(handler.OwnerWorker(execution_claim=claim, artifact_store=store_output).handler(job_request))
    assert result['state'] == 'completed_gpu_unverified'
    assert sent[0]['run_id'] == job_request['input']['plan']['run_id']
    assert sent[0]['worker_fingerprint'] == job_request['input']['plan_fingerprint']
    assert sent[0]['owner_binding_sha256'] == job_request['input']['plan']['owner_binding_sha256']
    assert claim._key == bytes(32)


def test_configured_worker_connects_one_run_callbacks_without_exposing_key(job_request, monkeypatch):
    monkeypatch.setenv('GPU_CONTROL_OWNER_CALLBACKS_ENABLED','true')
    key=bytes([7])*32
    job_request['input']['callback_key_b64']=base64.b64encode(key).decode()
    seen=[]
    class Claim:
        def __init__(self,value): assert value==key
        async def __call__(self,*args): seen.append(('claim',args)); return True
        def close(self): seen.append(('claim_closed',))
    class Store:
        def __init__(self,fingerprint,value):
            assert fingerprint==job_request['input']['plan_fingerprint'] and value==key
        async def __call__(self,*args): return await store_output(*args)
        def close(self): seen.append(('closed',))
    monkeypatch.setattr(handler,'OwnerClaimTransport',Claim)
    monkeypatch.setattr(handler,'OwnerArtifactTransport',Store)
    class Control:
        def __init__(self,*_args): pass
        async def __call__(self,*_args): return False
        def close(self): pass
    monkeypatch.setattr(handler,'OwnerControlTransport',Control)
    async def run(_source,output,_wheels,*_args):
        assert 'callback_key_b64' not in job_request['input']
        (output/'metrics.json').write_text('{"loss":1}')
        (output/'checkpoint').mkdir()
        (output/'checkpoint/model.bin').write_bytes(b'checkpoint')
        return {'state':'succeeded','exit_code':0,'gpu_used':None,'output':'','output_truncated':False}
    monkeypatch.setattr(handler,'run_isolated_cancellable',run)
    result=asyncio.run(handler.OwnerWorker().handler(job_request))
    assert result['state']=='completed_gpu_unverified' and seen[-1]==('closed',)
    assert seen[0][1] == (job_request['input']['plan']['run_id'],job_request['input']['plan_fingerprint'],
                          job_request['input']['plan']['owner_binding_sha256'])
    assert base64.b64encode(key).decode() not in json.dumps(result)


def test_worker_never_enables_callbacks_from_payload_without_worker_opt_in(job_request, monkeypatch):
    monkeypatch.delenv('GPU_CONTROL_OWNER_CALLBACKS_ENABLED',raising=False)
    job_request['input']['callback_key_b64']=base64.b64encode(bytes(32)).decode()
    result=asyncio.run(handler.OwnerWorker().handler(job_request))
    assert result['state']=='failed' and 'callback_key_b64' not in job_request['input']


def test_modified_plan_or_source_is_rejected_before_execution(job_request, monkeypatch):
    async def forbidden(*_args):
        raise AssertionError("must not run")
    monkeypatch.setattr(handler, "run_isolated_cancellable", forbidden)
    job_request["input"]["plan"]["runtime_seconds"] = 3000
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))
    assert result["state"] == "failed"
    job_request["input"]["plan_fingerprint"] = fingerprint(job_request["input"]["plan"])
    job_request["input"]["source_base64"] = base64.b64encode(b"not the signed source").decode()
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))
    assert result["state"] == "failed"
    assert "signed source" not in json.dumps(result)


def test_wheelhouse_rejects_compression_and_path_traversal(job_request, monkeypatch):
    async def forbidden(*_args):
        raise AssertionError("must not run")
    monkeypatch.setattr(handler, "run_isolated_cancellable", forbidden)
    for data in (archive({"../escape.whl":b"evil"}), archive({"x.whl":b"x"}, zipfile.ZIP_DEFLATED)):
        job_request["input"]["wheelhouse_base64"] = base64.b64encode(data).decode()
        assert asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))["state"] == "failed"


def test_file_wheelhouse_supports_large_wheel_without_changing_inline_limit(tmp_path):
    wheel = b'x' * (handler._MAX_INPUT + 1)
    payload = archive({'example-1.0-py3-none-any.whl': wheel})
    expected = hashlib.sha256(hashlib.sha256(wheel).hexdigest().encode()).hexdigest()
    with pytest.raises(ValueError, match='invalid_wheelhouse'):
        handler._unpack_wheels(payload, expected, tmp_path / 'inline')
    with (tmp_path / 'staged.zip').open('w+b') as staged:
        staged.write(payload)
        handler._unpack_wheels(staged, expected, tmp_path / 'staged')
    assert (tmp_path / 'staged/example-1.0-py3-none-any.whl').read_bytes() == wheel


def test_file_wheelhouse_rejects_mismatched_digest(tmp_path):
    with (tmp_path / 'staged.zip').open('w+b') as staged:
        staged.write(archive({'example-1.0-py3-none-any.whl': b'wheel'}))
        with pytest.raises(ValueError, match='invalid_wheelhouse'):
            handler._unpack_wheels(staged, '0' * 64, tmp_path / 'staged')


def test_wheelhouse_extraction_obeys_shared_deadline(tmp_path):
    data=archive({'example-1.0-py3-none-any.whl':b'wheel'})
    expected=hashlib.sha256(hashlib.sha256(b'wheel').hexdigest().encode()).hexdigest()
    with pytest.raises(TimeoutError,match='input_deadline_expired'):
        handler._unpack_wheels(data,expected,tmp_path/'staged',deadline=time.monotonic()-1)


def test_staged_inputs_claim_before_fetch_and_verify_before_execution(job_request, monkeypatch):
    payload=job_request['input']
    source=base64.b64decode(payload.pop('source_base64'))
    wheels=base64.b64decode(payload.pop('wheelhouse_base64'))
    payload['staged_inputs']=True
    events=[]
    async def claim(*_args):
        events.append('claim'); return True
    async def fetch(_run,_owner,kind,destination,*,deadline):
        assert deadline>time.monotonic()
        events.append(kind)
        destination.write(source if kind=='source' else wheels)
        return True
    async def run(_source,output,_wheels,*_args):
        events.append('execute')
        (output/'metrics.json').write_text('{"loss":1}')
        (output/'checkpoint').mkdir()
        (output/'checkpoint/model.bin').write_bytes(b'checkpoint')
        return {'state':'succeeded','exit_code':0,'gpu_used':None,'output':'','output_truncated':False}
    monkeypatch.setattr(handler,'run_isolated_cancellable',run)
    result=asyncio.run(handler.OwnerWorker(execution_claim=claim,artifact_store=store_output,input_transport=fetch).handler(job_request))
    assert result['state']=='completed_gpu_unverified'
    assert events==['claim','source','wheelhouse','execute']


def test_staged_inputs_do_not_fetch_or_execute_after_failed_claim(job_request, monkeypatch):
    payload=job_request['input']
    payload.pop('source_base64');payload.pop('wheelhouse_base64');payload['staged_inputs']=True
    async def reject(*_args): return False
    async def forbidden(*_args): raise AssertionError('must not fetch or execute')
    monkeypatch.setattr(handler,'run_isolated_cancellable',forbidden)
    result=asyncio.run(handler.OwnerWorker(execution_claim=reject,artifact_store=store_output,input_transport=forbidden).handler(job_request))
    assert result=={'state':'blocked','reason':'RUNPOD_EXECUTION_NOT_CLAIMED'}


@pytest.mark.parametrize('control_state,expected',[(True,'cancelled'),(None,'cleanup_unknown')])
def test_control_stops_before_start_on_cancel_or_unknown(control_state,expected):
    async def control(*_args): return control_state
    def start(): raise AssertionError('must not start')
    result=asyncio.run(handler._execute_with_control(start,control,'a'*32,'b'*64))
    assert result=={'state':expected,'gpu_used':None}


def test_control_cancels_running_workload():
    events=[]
    async def control(*_args):
        events.append('poll')
        return len(events)>1
    async def execute():
        try: await asyncio.Event().wait()
        finally: events.append('stopped')
    result=asyncio.run(handler._execute_with_control(execute,control,'a'*32,'b'*64))
    assert result=={'state':'cancelled','gpu_used':None}
    assert events==['poll','poll','stopped']


def test_completed_workload_is_not_misreported_when_cancel_reply_races():
    async def scenario():
        ready=asyncio.Event();calls=0
        async def control(*_args):
            nonlocal calls
            calls+=1
            if calls==1: return False
            ready.set()
            await asyncio.sleep(0.01)
            return True
        async def execute():
            await ready.wait()
            return {'state':'succeeded','exit_code':0}
        return await handler._execute_with_control(execute,control,'a'*32,'b'*64)
    assert asyncio.run(scenario())=={'state':'succeeded','exit_code':0}


def test_changed_dependency_lock_is_rejected_before_the_durable_claim(job_request):
    original = base64.b64decode(job_request["input"]["source_base64"])
    with zipfile.ZipFile(io.BytesIO(original)) as bundle:
        files = {name:bundle.read(name) for name in bundle.namelist()}
    files["requirements.lock"] = b"changed"
    source = archive(files)
    plan = job_request["input"]["plan"]
    plan["source_sha256"] = hashlib.sha256(source).hexdigest()
    job_request["input"]["source_base64"] = base64.b64encode(source).decode()
    job_request["input"]["plan_fingerprint"] = fingerprint(plan)
    claims = []
    async def claim(*_args):
        claims.append(True)
        return True
    result = asyncio.run(handler.OwnerWorker(execution_claim=claim, artifact_store=store_output).handler(job_request))
    assert result["state"] == "failed" and not claims


@pytest.mark.parametrize("profiles", [[], ["T4", "T4"], ["T4", "H100"], ["T4", {"name": "L4"}]])
def test_invalid_gpu_profiles_are_rejected_before_claim(job_request, profiles):
    original = base64.b64decode(job_request["input"]["source_base64"])
    with zipfile.ZipFile(io.BytesIO(original)) as bundle:
        files = {name: bundle.read(name) for name in bundle.namelist()}
    manifest = json.loads(files[".gpu-control/experiment.json"])
    manifest["gpu_profiles"] = profiles
    manifest_bytes = json.dumps(manifest, separators=(",", ":")).encode()
    files[".gpu-control/experiment.json"] = manifest_bytes
    source = archive(files)
    plan = job_request["input"]["plan"]
    plan["manifest_sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    plan["source_sha256"] = hashlib.sha256(source).hexdigest()
    job_request["input"]["source_base64"] = base64.b64encode(source).decode()
    job_request["input"]["plan_fingerprint"] = fingerprint(plan)
    claims = []

    async def claim(*_args):
        claims.append(True)
        return True

    result = asyncio.run(handler.OwnerWorker(execution_claim=claim, artifact_store=store_output).handler(job_request))
    assert result["state"] == "failed" and not claims


def test_large_outputs_stream_to_store_and_symlinks_are_rejected(job_request, monkeypatch, tmp_path):
    async def large(_source, output, _wheels, *_args):
        (output / "metrics.json").write_bytes(b'{"loss": 1}')
        (output / "checkpoint").mkdir()
        (output / "checkpoint/model.bin").write_bytes(b"x" * (2 * 1024 * 1024))
        return {"state":"succeeded", "exit_code":0, "gpu_used":None, "output":"fixture log", "output_truncated":False}
    monkeypatch.setattr(handler, "run_isolated_cancellable", large)
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))
    assert result["state"] == "completed_gpu_unverified"
    assert result["artifacts"][1]["size_bytes"] == 2 * 1024 * 1024
    secret = tmp_path / "secret"
    secret.write_text("must-not-appear")
    async def symlink(_source, output, _wheels, *_args):
        (output / "metrics.json").symlink_to(secret)
        return {"state":"succeeded", "exit_code":0, "gpu_used":None, "output":"fixture log", "output_truncated":False}
    monkeypatch.setattr(handler, "run_isolated_cancellable", symlink)
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))
    assert result["state"] == "failed" and "must-not-appear" not in json.dumps(result)


def test_output_replaced_between_inspection_and_open_is_rejected(monkeypatch, tmp_path):
    output = tmp_path / 'metrics.json'
    output.write_bytes(b'{"loss": 1}')
    replacement = tmp_path / 'replacement'
    replacement.write_bytes(b'{"loss": 2}')
    original_open = handler.os.open
    def swap_then_open(path, flags, *args, **kwargs):
        replacement.replace(output)
        return original_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(handler.os, 'open', swap_then_open)
    with pytest.raises(ValueError, match='invalid_output'):
        asyncio.run(handler._store_outputs(tmp_path, ['metrics.json'],
            {'run_id': 'a' * 32, 'owner_binding_sha256': 'b' * 64}, store_output))


def test_cancellation_propagates_instead_of_claiming_success(job_request, monkeypatch):
    async def cancelled(*_args):
        raise asyncio.CancelledError()
    monkeypatch.setattr(handler, "run_isolated_cancellable", cancelled)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=store_output).handler(job_request))


def test_unconfirmed_artifact_receipt_never_reports_completion(job_request, monkeypatch):
    async def run(_source, output, _wheels, *_args):
        (output / "metrics.json").write_text('{"loss": 1}')
        (output / "checkpoint").mkdir()
        (output / "checkpoint/model.bin").write_bytes(b"checkpoint")
        return {"state":"succeeded", "exit_code":0, "gpu_used":None, "output":"fixture log", "output_truncated":False}

    async def unconfirmed(*_args):
        return {"artifact_id":"a" * 64, "size_bytes":1, "sha256":"b" * 64, "durable":True}

    monkeypatch.setattr(handler, "run_isolated_cancellable", run)
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim, artifact_store=unconfirmed).handler(job_request))
    assert result["state"] == "failed" and result["cleanup"] == "unknown"


def test_a_durable_shared_claim_is_required_before_launch(job_request, monkeypatch):
    async def forbidden(*_args):
        raise AssertionError("must not run without an atomic claim")
    monkeypatch.setattr(handler, "run_isolated_cancellable", forbidden)
    result = asyncio.run(handler.OwnerWorker().handler(job_request))
    assert result == {"state":"blocked", "reason":"RUNPOD_EXECUTION_CLAIM_UNAVAILABLE"}
    result = asyncio.run(handler.OwnerWorker(execution_claim=allow_claim).handler(job_request))
    assert result == {"state":"blocked", "reason":"RUNPOD_ARTIFACT_STORE_UNAVAILABLE"}

    async def already_claimed(*_args):
        return False
    result = asyncio.run(handler.OwnerWorker(execution_claim=already_claimed, artifact_store=store_output).handler(job_request))
    assert result == {"state":"blocked", "reason":"RUNPOD_EXECUTION_NOT_CLAIMED"}

    async def claim_failed(*_args):
        raise RuntimeError("untrusted detail")
    result = asyncio.run(handler.OwnerWorker(execution_claim=claim_failed, artifact_store=store_output).handler(job_request))
    assert result["state"] == "failed" and "untrusted detail" not in json.dumps(result)


def test_two_worker_attempts_share_one_claim(job_request, monkeypatch):
    claims, starts = set(), []

    async def claim(run_id, fingerprint_value, owner):
        assert fingerprint_value and owner
        if run_id in claims:
            return False
        claims.add(run_id)
        return True

    async def run(_source, output, _wheels, *_args):
        starts.append(True)
        await asyncio.sleep(0.01)
        (output / "metrics.json").write_text('{"loss": 1}')
        (output / "checkpoint").mkdir()
        (output / "checkpoint/model.bin").write_bytes(b"x")
        return {"state":"succeeded", "exit_code":0, "gpu_used":None, "output":"fixture log", "output_truncated":False}

    monkeypatch.setattr(handler, "run_isolated_cancellable", run)

    async def both():
        return await asyncio.gather(handler.OwnerWorker(execution_claim=claim, artifact_store=store_output).handler(job_request),
                                    handler.OwnerWorker(execution_claim=claim, artifact_store=store_output).handler(job_request))

    results = asyncio.run(both())
    assert len(starts) == 1
    assert {result["state"] for result in results} == {"completed_gpu_unverified", "blocked"}


def test_declared_checkpoint_directory_expands_only_regular_files(tmp_path):
    (tmp_path/'metrics.json').write_text('{"loss":1}')
    (tmp_path/'checkpoints').mkdir()
    (tmp_path/'checkpoints'/'epoch.pt').write_bytes(b'checkpoint')
    artifacts, metrics=asyncio.run(handler._store_outputs(tmp_path,['metrics.json','checkpoints'],
        {'run_id':'a'*32,'owner_binding_sha256':'b'*64},store_output))
    assert [item['path'] for item in artifacts]==['metrics.json','checkpoints/epoch.pt']
    assert metrics=={'loss':1}
    (tmp_path/'checkpoints'/'link').symlink_to(tmp_path/'metrics.json')
    with pytest.raises(ValueError,match='invalid_output'):
        asyncio.run(handler._store_outputs(tmp_path,['metrics.json','checkpoints'],
            {'run_id':'a'*32,'owner_binding_sha256':'b'*64},store_output))


def test_owner_manifest_passes_bound_pythonpath_and_module_to_sandbox(job_request,monkeypatch):
    original=base64.b64decode(job_request['input']['source_base64'])
    with zipfile.ZipFile(io.BytesIO(original)) as bundle:
        files={name:bundle.read(name) for name in bundle.namelist()}
    manifest=json.loads(files['.gpu-control/experiment.json'])
    manifest.update(entrypoint='src/model/train.py',pythonpath=['src'],entrypoint_module='model.train')
    files.pop('train.py'); files['src/model/train.py']=b'pass\n'; files['src/model/__init__.py']=b''
    manifest_bytes=json.dumps(manifest,separators=(',',':')).encode()
    files['.gpu-control/experiment.json']=manifest_bytes
    source=archive(files); plan=job_request['input']['plan']
    plan['entrypoint']='src/model/train.py'
    plan['manifest_sha256']=hashlib.sha256(manifest_bytes).hexdigest()
    plan['source_sha256']=hashlib.sha256(source).hexdigest()
    job_request['input']['source_base64']=base64.b64encode(source).decode()
    job_request['input']['plan_fingerprint']=fingerprint(plan)
    async def run(_source,output,_wheels,*_args,**kwargs):
        assert kwargs['profile']=={'pythonpath':['src'],'entrypoint_module':'model.train'}
        (output/'metrics.json').write_text('{"loss":1}')
        (output/'checkpoint').mkdir(); (output/'checkpoint/model.bin').write_bytes(b'x')
        return {'state':'succeeded','exit_code':0,'gpu_used':None,'output':'','output_truncated':False}
    monkeypatch.setattr(handler,'run_isolated_cancellable',run)
    result=asyncio.run(handler.OwnerWorker(execution_claim=allow_claim,artifact_store=store_output).handler(job_request))
    assert result['state']=='completed_gpu_unverified'


@pytest.mark.parametrize("row,expected", [
    (b"0 123 C 21 0 python", True), (b"0 124 C 80 0 python", False),
    (b"0 123 C 0 99 python", False), (b"0 123 C - 2 python", False),
    (b"0 123 G 80 0 unrelated", False), (b"1 123 C 80 0 python", False),
    (b"0 123 C 101 0 python", False),
])
def test_observation_requires_descendant_compute_sample(monkeypatch, row, expected):
    import isolated_runner as runner
    def proc(path):
        assert path.parent.name in ("123", "124")
        parent = b"42" if path.parent.name == "123" else b"1"
        return b"123 (abc) def) S " + parent + b" 0" * 17 + b" 100"
    monkeypatch.setattr(Path, "read_bytes", proc)
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: runner.subprocess.CompletedProcess([], 0, row))
    assert runner._sample_owner_sm(42) is expected


_EXACT_DEVICES = {
    "RTX 3090": b"NVIDIA GeForce RTX 3090", "RTX A5000": b"NVIDIA RTX A5000",
    "RTX A4000": b"NVIDIA RTX A4000", "A40": b"NVIDIA A40",
    "RTX A6000": b"NVIDIA RTX A6000", "RTX 4090": b"NVIDIA GeForce RTX 4090",
}


@pytest.mark.parametrize("change", ["valid", *_EXACT_DEVICES, "mixed", "mismatch", "modified_lock", "extra_wheel", "trailing_data", "wrong_profile", "train",
                                    "tensor", "tensor_missing", "tensor_zero", "tensor_mixed"])
def test_standalone_owner_driver_script_checks_the_entire_empty_bundle(job_request, monkeypatch, change):
    body = job_request["input"]
    plan = body["plan"]
    name = "score_tensor.py" if change.startswith("tensor") else "score.py"
    manifest = {"schema_version": 1, "task": "train" if change == "train" else "evaluate",
                "entrypoint": name, "dependencies_lock": handler.GENERATED_LOCK,
                "gpu_profiles": ["T4"] if change == "wrong_profile" else ["T4", "L4"], "python_version": "3.12",
                "outputs": ["metrics.json"]}
    if change in _EXACT_DEVICES or change in ("mixed", "mismatch"):
        plan["gpu"] = change if change in _EXACT_DEVICES else "RTX A5000"
        manifest["gpu_profiles"] = ["RTX 3090"] if change == "mismatch" else [plan["gpu"]]
        if change == "mixed":
            manifest["gpu_profiles"].append("L4")
    raw = json.dumps(manifest, separators=(",", ":")).encode()
    lock = handler.NO_WHEELS + (b"\n" if change == "modified_lock" else b"")
    source = archive({".gpu-control/experiment.json": raw, handler.GENERATED_LOCK: lock, name: b"pass\n"})
    wheels = archive({"other.whl": b"x"} if change == "extra_wheel" else {})
    if change == "trailing_data":
        wheels += b"x"
    plan.update(source_sha256=hashlib.sha256(source).hexdigest(), manifest_sha256=hashlib.sha256(raw).hexdigest(),
                dependencies_lock=handler.GENERATED_LOCK, lock_sha256=hashlib.sha256(lock).hexdigest(),
                entrypoint=name, arguments=[], outputs=manifest["outputs"], wheelhouse_sha256=hashlib.sha256(b"").hexdigest())
    body.update(plan_fingerprint=fingerprint(plan), source_base64=base64.b64encode(source).decode(),
                wheelhouse_base64=base64.b64encode(wheels).decode())
    calls = []

    async def claim(*args):
        calls.append("claim")
        return True

    async def run(_source, output, wheelhouse, entrypoint, *_args):
        assert entrypoint == name and not list(wheelhouse.iterdir())
        calls.append("run")
        (output / "metrics.json").write_text('{"score":45}')
        receipt = {"state":"succeeded","exit_code":0,"gpu_used":None,"output":"","output_truncated":False}
        if change in ("tensor", "tensor_zero", "tensor_mixed"):
            receipt["synchronized_cuda_matmuls"] = 0 if change == "tensor_zero" else 2
        if change == "tensor_mixed":
            receipt["worker_gpu_observation"] = "descendant_sm_sample"
        return receipt

    monkeypatch.setattr(handler, "run_isolated_cancellable", run)
    worker = handler.OwnerWorker(execution_claim=claim, artifact_store=store_output)
    result = asyncio.run(worker.handler(job_request))
    if change.startswith("tensor_"):
        assert calls == ["claim", "run"] and result["state"] == "failed"
    elif change in ("valid", "tensor") or change in _EXACT_DEVICES:
        assert calls == ["claim", "run"]
        if change == "tensor":
            assert result["synchronized_cuda_matmuls"] == 2
        assert result["state"] == "completed_gpu_unverified" and result["gpu_used"] is None
        assert [a["path"] for a in result["artifacts"]] == ["metrics.json"]
    else:
        assert calls == [] and result["state"] == "failed"


@pytest.mark.parametrize("profile,name", _EXACT_DEVICES.items())
def test_single_exact_device_name_required_before_execution(monkeypatch, profile, name):
    from types import SimpleNamespace
    for shown, ok in [(name, True), (name+b" Ti", False), (b"NVIDIA L4", False), (name+b"\n"+name, False)]:
        monkeypatch.setattr(handler.subprocess, "run", lambda *_a, **_k: SimpleNamespace(stdout=shown+b"\n"))
        assert handler._assigned_gpu_matches(profile) is ok
        assert handler._assigned_gpu_matches("RTX A5000" if profile == "RTX 3090" else "RTX 3090") is False


def test_worker_reports_fixed_phase_only(job_request,capsys):
    payload=job_request['input']
    payload.pop('source_base64')
    payload.pop('wheelhouse_base64')
    payload['staged_inputs']=True
    async def broken(*args,**kwargs):
        raise RuntimeError('private exception data')
    worker=handler.OwnerWorker(execution_claim=allow_claim,artifact_store=store_output,input_transport=broken)
    result=asyncio.run(worker.handler(job_request))
    assert result['reason']=='OWNER_RUNPOD_EXECUTION_FAILED'
    assert capsys.readouterr().out.strip()=='owner_worker_failure_phase=source_download'
    assert 'private' not in str(result)
