import pytest

from owner_kaggle_stage import stage_owner_kaggle_to_mounts
from owner_kaggle_stage_backend import OwnerKaggleStageBackend, read_verified_kaggle_stage
from test_owner_kaggle_stage import fixture


ACCOUNT = 'example'
ACCELERATOR = 'NvidiaTeslaT4'
TOKEN = 'fixture-token-' + 'x' * 32


def prepare(tmp_path):
    plan, source, checkpoints, stage = fixture(tmp_path)
    binding = stage_owner_kaggle_to_mounts(plan, account=ACCOUNT, accelerator=ACCELERATOR,
        source_token=TOKEN, source_root=source, checkpoint_root=checkpoints, stage=stage)
    return plan, source, binding


class Stage:
    def __init__(self, code):
        self.code, self.terminated = code, 0
    def poll(self):
        return self.code
    def terminate(self, *, wait):
        assert wait is True
        self.terminated += 1


def backend(source, lookup, create=lambda *a, **k: None):
    reloads = []
    value = OwnerKaggleStageBackend(app=None, image=None, source_volume=None, checkpoint_volume=None,
        create=create, lookup=lookup, reload_source=lambda: reloads.append('source'),
        reload_output=lambda: reloads.append('output'), source_root=str(source))
    return value, reloads


def test_stage_recovered_after_completion_and_bound_to_plan(tmp_path):
    plan, source, binding = prepare(tmp_path)
    stage = Stage(0)
    value, reloads = backend(source, lambda name: stage if name == 'owner-kaggle-stage-' + plan['run_id'] else None)
    result = value.inspect(plan, ACCOUNT, ACCELERATOR)
    assert result == {'state': 'ready', 'binding': binding, 'cleanup': 'pending'}
    assert stage.terminated == 0 and reloads == ['source', 'output']
    with pytest.raises(ValueError, match='invalid_kaggle_stage_binding'):
        read_verified_kaggle_stage(source, {**plan, 'manifest_sha256': 'f' * 64}, ACCOUNT, ACCELERATOR)
    with pytest.raises(ValueError, match='invalid_kaggle_stage'):
        read_verified_kaggle_stage(source, {**plan, 'runtime_seconds': True}, ACCOUNT, ACCELERATOR)


def test_stage_stop_evidence_requires_exact_tags_id_and_terminal_poll(tmp_path):
    plan, source, _ = prepare(tmp_path)
    class TaggedStage(Stage):
        object_id = 'sb-abcdefgh1234'
        def get_tags(self):
            return {'gpu-control-run':plan['run_id'],'gpu-control-operation':'kaggle_source_stage',
                    'gpu-control-commit':plan['commit']}
    stage = TaggedStage(0)
    value, _ = backend(source, lambda _:stage)
    result=value.inspect(plan, ACCOUNT, ACCELERATOR)
    assert result['stage_stop'] == {'sandbox_id':stage.object_id,'commit':plan['commit'],'exit_code':0}
    assert stage.terminated == 1
    stage.get_tags=lambda:{'gpu-control-run':'wrong'}
    assert 'stage_stop' not in value.inspect(plan,ACCOUNT,ACCELERATOR)
    assert stage.terminated == 1  # An unrelated or legacy resource is never terminated.


@pytest.mark.parametrize('path', ['dataset/source.zip', 'kernel/runner.py', 'kernel/kernel-metadata.json'])
def test_changed_prepared_content_is_never_accepted(tmp_path, path):
    plan, source, _ = prepare(tmp_path)
    (source / (plan['run_id'] + '-kaggle') / path).write_bytes(b'changed')
    value, _ = backend(source, lambda _: Stage(0))
    assert value.inspect(plan, ACCOUNT, ACCELERATOR) == {'state': 'uncertain', 'cleanup': 'unknown'}


def test_no_resubmit_after_ambiguous_create(tmp_path):
    plan, source, _, _ = fixture(tmp_path)
    calls = []
    def create(*args, **kwargs):
        calls.append('create')
        raise TimeoutError()
    value, _ = backend(source, lambda _: None, create)
    claims = iter([True, False])
    assert value.start(plan, ACCOUNT, ACCELERATOR, TOKEN, lambda: next(claims)) == {'state': 'uncertain'}
    assert value.start(plan, ACCOUNT, ACCELERATOR, TOKEN, lambda: next(claims)) == {'state': 'uncertain'}
    assert calls == ['create']
    assert value.inspect(plan, ACCOUNT, ACCELERATOR) == {'state': 'uncertain', 'cleanup': 'unknown'}


def test_running_and_failed_stages_do_not_claim_cleanup(tmp_path):
    plan, source, _, _ = fixture(tmp_path)
    stage = Stage(None)
    value, reloads = backend(source, lambda _: stage)
    assert value.inspect(plan, ACCOUNT, ACCELERATOR) == {'state': 'staging'}
    assert reloads == [] and stage.terminated == 0
    stage.code = 1
    assert value.inspect(plan, ACCOUNT, ACCELERATOR) == {'state': 'failed', 'cleanup': 'pending'}
    assert reloads == ['source', 'output']


def test_symlinked_stage_file_and_directory_are_rejected(tmp_path):
    plan, source, _ = prepare(tmp_path)
    target = source / (plan['run_id'] + '-kaggle')
    marker = target / '.gpu-control-kaggle-stage.json'
    original = marker.read_bytes()
    marker.unlink()
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.write_bytes(original)
    marker.symlink_to(elsewhere)
    value, _ = backend(source, lambda _: Stage(0))
    assert value.inspect(plan, ACCOUNT, ACCELERATOR) == {'state': 'uncertain', 'cleanup': 'unknown'}
    marker.unlink()
    marker.write_bytes(original)
    kernel = target / 'kernel'
    kernel.rename(target / 'real-kernel')
    kernel.symlink_to(target / 'real-kernel', target_is_directory=True)
    assert value.inspect(plan, ACCOUNT, ACCELERATOR) == {'state': 'uncertain', 'cleanup': 'unknown'}


def test_wrong_account_and_accelerator_cannot_reuse_stage(tmp_path):
    plan, source, _ = prepare(tmp_path)
    value, _ = backend(source, lambda _: Stage(0))
    assert value.inspect(plan, 'other', ACCELERATOR)['state'] == 'uncertain'
    assert value.inspect(plan, ACCOUNT, 'NvidiaL4')['state'] == 'uncertain'
