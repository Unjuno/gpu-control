from copy import deepcopy

import pytest

from owner_kaggle_stage_lifecycle import dispatch_owner_kaggle_stage


NOW = 1000
RUN = 'a' * 32
FP = 'b' * 64
OWNER = 'owner'


def inputs():
    plan = {'run_id': RUN, 'provider': 'kaggle', 'execution_kind': 'owner_selected_python',
        'kaggle_owner': 'example', 'accelerator': 'NvidiaTeslaT4',
        'provider_resource_id': 'gpu-control-provider-adapter/owner_kaggle_stage',
        'gpu_count': 1, 'provider_max_cost_microusd': 0, 'paid_fallback_allowed': False,
        'staging_max_cost_microusd': 10000, 'max_cost_microusd': 10000,
        'repository': 'owner/project', 'commit': 'c' * 40, 'control_plane_sha': 'd' * 40,
        'image_digest': 'im-12345678', 'manifest_sha256': 'e' * 64, 'lock_sha256': 'f' * 64,
        'dependencies_lock': 'requirements.lock', 'command': ['python', 'train.py'], 'runtime_seconds': 300}
    auth = {'owner': OWNER, 'run_id': RUN, 'plan_fingerprint': FP, 'authorized_by': OWNER,
        'authorization_source': 'chatgpt_mcp_write_confirmation',
        'decision_record_id': f'training-plan:{RUN}:{FP}', 'authorization_id': '1' * 32,
        'authorization_reference': '2' * 64, 'control_plane_sha': plan['control_plane_sha'],
        'target_repository': plan['repository'], 'target_sha': plan['commit'],
        'image_digest': plan['image_digest'], 'provider': plan['provider'],
        'provider_resource_id': plan['provider_resource_id'], 'gpu_count': 1,
        'runtime_seconds': 300, 'max_cost_microusd': 10000, 'authorized_at': NOW - 1,
        'expires_at': NOW + 300}
    return {'run_id': RUN, 'plan_fingerprint': FP, 'plan': plan, 'authorization': auth,
            'authorization_expires_at': NOW + 300, 'source_token': 'token-' + 'z' * 40}


class Store(dict):
    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = deepcopy(value)
        return True


class Backend:
    def __init__(self):
        self.creates, self.inspections = [], []
        self.result = {'state': 'ready', 'binding': {'private': 'never returned'}, 'cleanup': 'pending'}
    def start(self, plan, account, accelerator, token, claim):
        if not claim():
            return {'state': 'uncertain'}
        self.creates.append((plan, account, accelerator, token))
        return {'state': 'staging'}
    def inspect(self, plan, account, accelerator):
        self.inspections.append((plan, account, accelerator))
        return self.result


def call(store, backend, tool, args, *, owner=OWNER, enabled=True):
    return dispatch_owner_kaggle_stage(store, backend, owner, tool, args,
        account='example', admission_enabled=enabled, now=NOW)


def test_owner_submission_claims_once_and_recovers_without_secret_storage():
    store, backend, args = Store(), Backend(), inputs()
    assert call(store, backend, 'training_submit', args) == {'state': 'staging'}
    assert call(store, backend, 'training_submit', args) == {'state': 'uncertain'}
    assert len(backend.creates) == 1
    assert args['source_token'] not in repr(store) and args['authorization']['authorization_reference'] not in repr(store)
    status = {'run_id': RUN, 'plan_fingerprint': FP, 'approved_plan': args['plan']}
    assert call(store, backend, 'training_status', status) == {'state': 'staging', 'phase': 'source_ready',
        'stage_binding': {'private': 'never returned'}, 'dataset_upload_ready': False}
    assert len(backend.creates) == 1 and len(backend.inspections) == 1


def test_admission_off_or_invalid_auth_never_starts():
    store, backend, args = Store(), Backend(), inputs()
    assert call(store, backend, 'training_submit', args, enabled=False)['reason'] == 'TRAINING_ADMISSION_DISABLED'
    for key, value in [('target_sha', '0' * 40), ('authorized_by', 'other'), ('expires_at', NOW),
                       ('max_cost_microusd', 999), ('provider', 'modal')]:
        altered = deepcopy(args)
        altered['authorization'][key] = value
        assert call(store, backend, 'training_submit', altered)['state'] == 'blocked'
    assert not store and not backend.creates


def test_wrong_owner_or_plan_cannot_inspect_existing_stage():
    store, backend, args = Store(), Backend(), inputs()
    call(store, backend, 'training_submit', args)
    status = {'run_id': RUN, 'plan_fingerprint': FP, 'approved_plan': args['plan']}
    with pytest.raises(ValueError, match='identity_mismatch'):
        call(store, backend, 'training_status', status, owner='other')
    status['approved_plan'] = {**args['plan'], 'commit': '9' * 40}
    with pytest.raises(ValueError, match='identity_mismatch'):
        call(store, backend, 'training_status', status)
    assert not backend.inspections


def test_recovery_without_record_only_inspects_and_failed_stage_is_not_cleanup_success():
    store, backend, args = Store(), Backend(), inputs()
    backend.result = {'state': 'failed', 'cleanup': 'pending'}
    status = {'run_id': RUN, 'plan_fingerprint': FP, 'approved_plan': args['plan']}
    assert call(store, backend, 'training_status', status) == {'state': 'uncertain', 'phase': 'source_failed', 'cleanup': 'pending'}
    assert not backend.creates and len(backend.inspections) == 1


def test_paid_or_changed_cost_cannot_enter_stage():
    store, backend, args = Store(), Backend(), inputs()
    for key, value in [('provider_max_cost_microusd', 1), ('paid_fallback_allowed', True),
                       ('max_cost_microusd', 10001), ('staging_max_cost_microusd', True)]:
        altered = deepcopy(args)
        altered['plan'][key] = value
        with pytest.raises(ValueError, match='invalid_kaggle_stage_identity'):
            call(store, backend, 'training_submit', altered)
    assert not store and not backend.creates


def test_adapter_dispatch_reaches_owner_stage_with_default_admission_closed(monkeypatch):
    import provider_adapter as adapter
    args = inputs()
    store, backend = Store(), Backend()
    monkeypatch.setattr(adapter, 'submission_store', store)
    monkeypatch.setattr(adapter, 'KAGGLE_ACCOUNT', 'example')
    monkeypatch.setattr(adapter, '_owner_kaggle_stage_backend', lambda: backend)
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-12345678')
    monkeypatch.delenv('OWNER_KAGGLE_ADMISSION_ENABLED', raising=False)
    result = adapter._dispatch_custom_training(OWNER, 'training_submit', args, holder_id='fc-12345678')
    assert result == {'state': 'blocked', 'reason': 'TRAINING_ADMISSION_DISABLED'}
    assert not backend.creates and not store
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setattr('owner_kaggle_stage_lifecycle.time.time', lambda: NOW)
    assert adapter._dispatch_custom_training(OWNER, 'training_submit', args,
        holder_id='fc-12345678') == {'state': 'staging'}
    assert len(backend.creates) == 1
    status = {'run_id': RUN, 'plan_fingerprint': FP, 'approved_plan': args['plan']}
    assert adapter._dispatch_custom_training(OWNER, 'training_status', status,
        holder_id='fc-12345678') == {'state': 'staging', 'phase': 'source_ready', 'stage_binding': {'private': 'never returned'}, 'dataset_upload_ready': True}


def test_adapter_fences_unready_pipeline_before_stage_creation_and_recovers_status(monkeypatch):
    import provider_adapter as adapter
    args = inputs()
    store, backend = Store(), Backend()
    monkeypatch.setattr(adapter, 'submission_store', store)
    monkeypatch.setattr(adapter, 'KAGGLE_ACCOUNT', 'example')
    monkeypatch.setattr(adapter, '_owner_kaggle_stage_backend', lambda: backend)
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: False)
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    rejected = adapter._dispatch_custom_training(OWNER, 'training_submit', args, holder_id='fc-12345678')
    assert rejected == {'state':'blocked', 'reason':'OWNER_KAGGLE_PIPELINE_NOT_READY'}
    status_args = {'run_id':RUN, 'plan_fingerprint':FP, 'approved_plan':args['plan']}
    assert adapter._dispatch_custom_training(OWNER, 'training_status', status_args, holder_id='fc-12345678') == rejected
    assert backend.creates == [] and backend.inspections == []


def test_stage_binding_envelope_is_private_and_owner_run_bound(monkeypatch):
    import provider_adapter as adapter
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    args = {'run_id': RUN, 'plan_fingerprint': FP}
    binding = {'repository': 'owner/private', 'source_sha256': 'a' * 64}
    sealed = adapter._seal_stage_binding(OWNER, args, binding)
    assert 'owner/private' not in str(sealed) and 'a' * 64 not in str(sealed)
    assert adapter._open_stage_binding(OWNER, args, sealed) == binding
    with pytest.raises(ValueError, match='invalid_stage_binding'):
        adapter._open_stage_binding('other', args, sealed)
    with pytest.raises(ValueError, match='invalid_stage_binding'):
        adapter._open_stage_binding(OWNER, {**args, 'run_id': 'f' * 32}, sealed)


def test_spawn_result_keeps_stage_binding_encrypted_and_recovers_it(monkeypatch):
    import provider_adapter as adapter
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: 'fc-12345678')
    args = {'run_id': RUN, 'plan_fingerprint': FP}
    binding = {'repository': 'owner/private', 'source_sha256': 'a' * 64}
    monkeypatch.setattr(adapter, '_open_custom_worker', lambda _: (OWNER, 'training_status', args))
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *a, **k:
                        {'state': 'staging', 'phase': 'source_ready', 'stage_binding': binding})
    saved = adapter._run_custom_training_worker({})
    assert 'owner/private' not in str(saved) and 'a' * 64 not in str(saved)
    assert 'sealed_stage_binding' in saved['result'] and 'stage_binding' not in saved['result']
    class Call:
        object_id = 'fc-12345678'
        def get(self, timeout):
            return saved
    monkeypatch.setattr(adapter, '_seal_custom_worker', lambda *a: {})
    monkeypatch.setattr(adapter, 'custom_training_worker', type('Worker', (), {'spawn': lambda *_: Call()})())
    recovered = adapter._call_custom_training_worker(OWNER, 'training_status', args)
    assert recovered['stage_binding'] == binding
    assert 'sealed_stage_binding' not in recovered


def test_stage_rejects_different_runtime_image_before_creating_or_claiming(monkeypatch):
    import provider_adapter as adapter
    args = inputs()
    store, backend = Store(), Backend()
    monkeypatch.setattr(adapter, 'submission_store', store)
    monkeypatch.setattr(adapter, 'KAGGLE_ACCOUNT', 'example')
    monkeypatch.setattr(adapter, '_owner_kaggle_stage_backend', lambda: backend)
    monkeypatch.setattr(adapter, '_owner_kaggle_upload_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, '_owner_kaggle_kernel_worker_ready', lambda: True)
    monkeypatch.setattr(adapter, 'owner_kaggle_readback_worker', object())
    monkeypatch.setenv('OWNER_KAGGLE_OUTPUT_READ_ENABLED', 'true')
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-OtherImage12345')
    assert adapter._dispatch_custom_training(OWNER, 'training_submit', args, holder_id='fc-12345678') == {
        'state': 'blocked', 'reason': 'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'}
    assert not backend.creates
    assert store['owner-kaggle-stage:' + RUN]['stage_rejection'] == 'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'
    status = {'run_id': RUN, 'plan_fingerprint': FP, 'approved_plan': args['plan']}
    assert adapter._dispatch_custom_training(OWNER, 'training_status', status, holder_id='fc-12345678') == {
        'state': 'blocked', 'reason': 'OWNER_KAGGLE_STAGE_IMAGE_MISMATCH'}
    # Once fenced, no later worker may create a Sandbox for this run.
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-12345678')
    monkeypatch.setattr('owner_kaggle_stage_lifecycle.time.time', lambda: NOW)
    with pytest.raises(ValueError, match='identity_mismatch'):
        adapter._dispatch_custom_training(OWNER, 'training_submit', args, holder_id='fc-12345678')
    assert not backend.creates


def test_stage_backend_loads_the_exact_running_modal_image(monkeypatch):
    import provider_adapter as adapter
    image = object()
    called = []
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-Running12345')
    monkeypatch.setattr(adapter.modal.Image, 'from_id', lambda value: called.append(value) or image)
    backend = adapter._owner_kaggle_stage_backend()
    assert called == ['im-Running12345'] and backend.image is image
    monkeypatch.delenv('MODAL_IMAGE_ID')
    assert adapter._owner_kaggle_stage_backend().image is None
    assert called == ['im-Running12345']


def test_image_rejection_cannot_overwrite_an_existing_stage_claim(monkeypatch):
    import provider_adapter as adapter
    args = inputs()
    identity = {'owner': OWNER, 'fingerprint': FP, 'plan': args['plan']}
    store, backend = Store({'owner-kaggle-stage:' + RUN: identity}), Backend()
    monkeypatch.setattr(adapter, 'submission_store', store)
    monkeypatch.setattr(adapter, 'KAGGLE_ACCOUNT', 'example')
    monkeypatch.setattr(adapter, '_owner_kaggle_stage_backend', lambda: backend)
    monkeypatch.setenv('OWNER_KAGGLE_ADMISSION_ENABLED', 'true')
    monkeypatch.setenv('MODAL_IMAGE_ID', 'im-OtherImage12345')
    assert adapter._dispatch_custom_training(OWNER, 'training_submit', args,
        holder_id='fc-12345678') == {'state': 'uncertain'}
    assert store['owner-kaggle-stage:' + RUN] == identity
    assert not backend.creates
