"""Test the Space's status contract without starting Gradio or a GPU."""
import ast
from pathlib import Path
import re
import threading
from types import SimpleNamespace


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
