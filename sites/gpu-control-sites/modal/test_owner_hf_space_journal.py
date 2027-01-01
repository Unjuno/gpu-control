"""Test the Space's status contract without starting Gradio or a GPU."""
import ast
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import threading
from types import SimpleNamespace

import pytest

from provider_adapter_core import ProviderAdapter, dispatch_input, HF_WORKLOAD, HF_RESOURCE, HF_REVISION, SOURCE_SHA
from provider_runtime.huggingface_space_backend import HuggingFaceSpaceBackend
from test_provider_adapter_core import prepared, submission


def load_journal():
    path=Path(__file__).parent/'provider_runtime/workloads/orbitune-zero-gpu-eval/app.py'
    module=ast.parse(path.read_text())
    nodes=[node for node in module.body if isinstance(node,ast.FunctionDef) and node.name in {'status','cancel'}]
    assert len(nodes)==2
    scope={'REQUEST_RE':re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,127}-[0-9a-f]{12}$'),
           '_RESULTS':{},'_LOCK':threading.Lock(),'gr':SimpleNamespace(Error=ValueError)}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),scope)
    return scope


def test_missing_journal_is_unknown_not_failed_or_cancelled():
    space=load_journal(); request='run-1-'+'a'*12
    assert space['status'](request)=={'request_id':request,'state':'unknown'}
    assert space['cancel'](request)=={'request_id':request,'state':'unknown'}
    assert space['_RESULTS']=={}
    space['_RESULTS'][request]={'request_id':request,'state':'running'}
    assert space['cancel'](request)['state']=='running'
    assert space['status'](request)['state']=='running'


def test_adapter_passes_only_a_one_use_proof_and_cpu_rejects_unauthorized_requests(monkeypatch):
    artifact = dict(artifact_repo_id="Unjuno/gpu-control-orbitune-artifacts", artifact_revision="b"*40,
                    artifact_path=f"runs/{'c'*32}/orbitune-output.zip", artifact_sha256="d"*64)
    monkeypatch.setenv("GPU_CONTROL_HF_ARTIFACT_REPO", artifact["artifact_repo_id"])
    args = submission(prepared(HF_WORKLOAD, artifact, 30))
    sent = []

    def predict(request_id, text, sha, *, api_name):
        assert api_name == "/evaluate" and sha == SOURCE_SHA
        sent.append((request_id, text, sha))
        return {"request_id": request_id, "state": "running"}

    settings = SimpleNamespace(enable_huggingface_space=True, hf_space_read_token="test",
        hf_space_allowlist={HF_RESOURCE}, hf_artifact_repositories={artifact["artifact_repo_id"]})
    backend = HuggingFaceSpaceBackend(settings, api=object(),
        client_factory=lambda *_: SimpleNamespace(predict=predict))
    for name in ("verify_space", "verify_contract", "_quota"):
        monkeypatch.setattr(backend, name, lambda *_: None)
    adapter = ProviderAdapter(None, backend, clock=lambda: 1000)
    journal = adapter.validate_submission("owner-1",args)
    with pytest.raises(ValueError,match="approval is unavailable"):
        backend.start(journal)
    assert not sent
    response = adapter.submit_validated(dispatch_input(journal,args))
    req,text,sha = sent[0]
    proof = json.loads(text)
    assert proof["artifact"] == artifact and proof["runtime_seconds"] == 30
    message = "\n".join(("gpu-control/orbitune-claim/v1",args["run_id"],args["plan_fingerprint"],
                         "1100",HF_REVISION))
    expected=hmac.new(bytes.fromhex("a"*32),message.encode(),hashlib.sha256).hexdigest()
    assert proof["proof"] == expected and "a"*32 not in text
    assert expected not in json.dumps([journal,response])

    path=Path(__file__).parent/'provider_runtime/workloads/orbitune-zero-gpu-eval/app.py'
    module=ast.parse(path.read_text())
    nodes=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in {
        "evaluate","_parameters","_duration"} or isinstance(n,ast.Assign) and
        isinstance(n.targets[0],ast.Name) and n.targets[0].id.endswith("_RE")]
    calls=[]
    scope=dict(json=json,os=os,time=SimpleNamespace(time=lambda:1000),re=re,SOURCE_SHA=SOURCE_SHA,
               _LOCK=threading.Lock(),_RESULTS={},gr=SimpleNamespace(Error=ValueError),
               _claim=lambda _:False,_evaluate_gpu=lambda *values:calls.append(values))
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),scope)
    for val in [json.dumps(artifact),text,json.dumps({**proof,"runtime_seconds":61})]:
        with pytest.raises(ValueError):
            scope["evaluate"](req,val,sha)
    assert not calls and not scope["_RESULTS"]
    scope["_claim"]=lambda body:body==proof
    scope["evaluate"](req,text,sha)
    assert calls==[(req,artifact,30)]
    assert scope["_duration"](*calls[0])==30
    with pytest.raises(ValueError):
        scope["_duration"](req,artifact,61)
