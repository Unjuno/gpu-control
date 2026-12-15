import json
import pytest

from owner_kaggle_export_sender import export_sender_identity, inspect_export_sender, reconcile_export_sender


OWNER='owner'; RUN='a'*32; FINGERPRINT='b'*64; BINDING='c'*64


class Sandbox:
    def __init__(self, state=None):
        self.object_id='sb-Abcdefgh1234'
        self.tags=export_sender_identity(OWNER,RUN,FINGERPRINT,BINDING)['tags']
        self.state=state
    def get_tags(self): return self.tags.copy()
    def poll(self): return self.state
    def terminate(self,**_kwargs): pytest.fail('inspection never stops a resource')


def inspect(lookup, **changes):
    return inspect_export_sender(owner=OWNER,run_id=RUN,fingerprint=FINGERPRINT,
        binding=BINDING,lookup=lookup,**changes)


def test_named_sender_recovers_same_running_or_stopped_sandbox():
    sandbox=Sandbox()
    def lookup(name):
        assert name==f'owner-kaggle-export-{RUN}' and len(name)<64
        return sandbox
    assert inspect(lookup)=={'state':'running','sandbox_id':sandbox.object_id,'cleanup':'unknown'}
    sandbox.state=0
    assert inspect(lookup,expected_sandbox_id=sandbox.object_id)=={
        'state':'stopped','sandbox_id':sandbox.object_id,'exit_code':0,'cleanup':'unknown'}
    sandbox.state=1
    assert inspect(lookup)['state']=='stopped'  # no claim of successful upload


def test_missing_or_untrusted_sender_never_proves_stop():
    uncertain={'state':'uncertain','cleanup':'unknown'}
    assert inspect(lambda _name:None)==uncertain
    def unavailable(_name): raise TimeoutError('private provider details')
    assert inspect(unavailable)==uncertain
    sandbox=Sandbox(state=0)
    assert inspect(lambda _name:sandbox,expected_sandbox_id='sb-Other12345678')==uncertain
    for key in sandbox.tags:
        original=sandbox.tags[key]; sandbox.tags[key]='incorrect'
        assert inspect(lambda _name:sandbox)==uncertain
        sandbox.tags[key]=original
    sandbox.state=True
    assert inspect(lambda _name:sandbox)==uncertain


def test_changed_tags_between_inspections_do_not_prove_stop():
    class Changed(Sandbox):
        def __init__(self): super().__init__(state=0); self.calls=0
        def get_tags(self):
            self.calls+=1
            result=super().get_tags()
            if self.calls>1: result['gpu-control-binding']='d'*64
            return result
    assert inspect(lambda _name:Changed())=={'state':'uncertain','cleanup':'unknown'}


def test_reconcile_requires_matching_stopped_sender_and_exact_private_receipt():
    sandbox=Sandbox(state=0)
    receipt={'service':'huggingface_hub','repo_id':'example/private','repo_type':'model',
        'path_in_repo':f'runs/{RUN}/checkpoint.pt','revision':'d'*40,'sha256':'e'*64,
        'size_bytes':123,'run_id':RUN,'source_sha':'f'*40,'private':True}
    sandbox.stdout=[json.dumps({'state':'exported','receipt':receipt})]
    kwargs=dict(owner=OWNER,run_id=RUN,fingerprint=FINGERPRINT,binding=BINDING,
        lookup=lambda _:sandbox,artifact_repo='example/private',source_sha='f'*40,
        descriptor={'filename':'checkpoint.pt','size_bytes':123,'sha256':'e'*64},
        expected_sandbox_id=sandbox.object_id)
    result=reconcile_export_sender(**kwargs)
    assert result['state']=='verified' and result['receipt']==receipt and result['cleanup']=='unknown'
    for change in ({'repo_id':'example/other'},{'private':False},{'sha256':'0'*64},
                   {'revision':'main'},{'run_id':'b'*32},{'size_bytes':124}):
        sandbox.stdout=[json.dumps({'state':'exported','receipt':{**receipt,**change}})]
        assert reconcile_export_sender(**kwargs)['state']=='uncertain'
    sandbox.stdout=['x'*4097]
    assert reconcile_export_sender(**kwargs)['state']=='uncertain'
    sandbox.stdout=[json.dumps({'state':'exported','receipt':receipt})]
    sandbox.state=1
    assert reconcile_export_sender(**kwargs)['state']=='uncertain'


@pytest.mark.parametrize('change',[{'owner':''},{'run_id':'../x'}, {'fingerprint':'x'}, {'binding':'x'}])
def test_sender_identity_rejects_unbound_values(change):
    values=dict(owner=OWNER,run_id=RUN,fingerprint=FINGERPRINT,binding=BINDING)
    with pytest.raises(ValueError,match='invalid_export_sender_identity'):
        export_sender_identity(**{**values,**change})
