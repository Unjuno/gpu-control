from types import SimpleNamespace
import pytest
import modal
import provider_adapter as adapter


def test_holder_terminal_requires_matching_worker_result_or_provider_timeout():
    holder = 'fc-12345678'
    def lookup(value):
        assert value == holder
        return SimpleNamespace(get=lambda *, timeout: {'kind': 'owner-training-worker-v1', 'holder_id': holder})
    assert adapter._custom_holder_terminal(holder, lookup=lookup) is True
    assert adapter._custom_holder_terminal(holder, lookup=lambda _: SimpleNamespace(
        get=lambda *, timeout: {'kind': 'owner-training-worker-v1', 'holder_id': 'fc-other'})) is False
    def raising(error):
        def fail(*, timeout):
            raise error
        return lambda _: SimpleNamespace(get=fail)
    assert adapter._custom_holder_terminal(holder, lookup=raising(modal.exception.FunctionTimeoutError())) is True
    assert adapter._custom_holder_terminal(holder, lookup=raising(TimeoutError())) is False
    assert adapter._custom_holder_terminal(holder, lookup=raising(modal.exception.NotFoundError())) is False
    # The pinned SDK emits this only when no unfinished inputs remain.
    assert adapter._custom_holder_terminal(holder, lookup=raising(modal.exception.OutputExpiredError())) is True


def test_worker_error_is_sanitized_and_result_bound_to_holder(monkeypatch):
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: 'fc-12345678')
    monkeypatch.setattr(adapter, '_open_custom_worker', lambda _: ('owner', 'training_status', {}))
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *_, **__: (_ for _ in ()).throw(ValueError('private token')))
    response = adapter._run_custom_training_worker({})
    assert response == {'kind': 'owner-training-worker-v1', 'holder_id': 'fc-12345678', 'error': 'invalid_delegation'}
    assert 'private token' not in repr(response)


def test_worker_rejects_missing_call_identity_before_dispatch(monkeypatch):
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: None)
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *_: pytest.fail('must not act without durable identity'))
    with pytest.raises(RuntimeError, match='holder'):
        adapter._run_custom_training_worker({})


def test_timeout_returns_uncertain_without_spawning_twice(monkeypatch):
    spawned = []
    def timeout(*, timeout):
        raise TimeoutError()
    def spawn(*args):
        spawned.append(args)
        return SimpleNamespace(object_id='fc-12345678', get=timeout)
    monkeypatch.setattr(adapter, 'custom_training_worker', SimpleNamespace(spawn=spawn))
    monkeypatch.setattr(adapter, '_seal_custom_worker', lambda *_: {})
    assert adapter._call_custom_training_worker('owner', 'training_submit', {'run_id': 'a' * 32}) == {'state': 'uncertain'}
    assert len(spawned) == 1


def test_worker_response_must_match_spawn_call(monkeypatch):
    def spawn(*_):
        return SimpleNamespace(object_id='fc-12345678', get=lambda *, timeout: {
            'kind': 'owner-training-worker-v1', 'holder_id': 'fc-87654321', 'result': {'state': 'running'}})
    monkeypatch.setattr(adapter, 'custom_training_worker', SimpleNamespace(spawn=spawn))
    monkeypatch.setattr(adapter, '_seal_custom_worker', lambda *_: {})
    with pytest.raises(RuntimeError, match='response_invalid'):
        adapter._call_custom_training_worker('owner', 'training_status', {})


def test_worker_payload_is_confidential_bound_and_expires(monkeypatch):
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    monkeypatch.setattr(adapter.time, 'time', lambda: 1000)
    args = {'run_id': 'a' * 32, 'source_token': 'github-token-is-private'}
    envelope = adapter._seal_custom_worker('owner', 'training_submit', args)
    assert 'github-token-is-private' not in repr(envelope)
    assert adapter._open_custom_worker(envelope) == ('owner', 'training_submit', args)
    altered = dict(envelope, ciphertext=envelope['ciphertext'][:-4] + 'AAAA')
    with pytest.raises(ValueError, match='invalid_worker_envelope'):
        adapter._open_custom_worker(altered)
    monkeypatch.setattr(adapter.time, 'time', lambda: 1121)
    with pytest.raises(ValueError, match='invalid_worker_envelope'):
        adapter._open_custom_worker(envelope)


def test_large_exact_training_plan_is_bounded_and_still_encrypted(monkeypatch):
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('test-key', b'x' * 32))
    monkeypatch.setattr(adapter.time, 'time', lambda: 1000)
    args={'run_id':'a'*32,'saved_plan_json':'x'*70000}
    sealed=adapter._seal_custom_worker('owner','training_status',args)
    assert 'x'*100 not in repr(sealed)
    assert adapter._open_custom_worker(sealed)==('owner','training_status',args)
    with pytest.raises(ValueError, match='invalid_worker_envelope'):
        adapter._seal_custom_worker('owner','training_cancel',args)
    with pytest.raises(ValueError, match='invalid_worker_envelope'):
        adapter._seal_custom_worker('owner','training_status',{'data':'x'*(160*1024)})


def test_worker_result_does_not_persist_private_training_output(monkeypatch):
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: 'fc-12345678')
    monkeypatch.setattr(adapter, '_open_custom_worker', lambda _: ('owner', 'training_status', {}))
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *_, **__: {
        'state': 'succeeded', 'output': 'private log', 'metrics': {'loss': 0.4}})
    value = adapter._run_custom_training_worker({})
    assert value['result'] == {'state': 'succeeded'}
    assert 'private log' not in repr(value)


def test_terminal_result_is_hydrated_only_for_owner_and_fingerprint(monkeypatch):
    run, fingerprint = 'a' * 32, 'b' * 64
    terminal = {'state': 'succeeded', 'output': 'private log'}
    monkeypatch.setattr(adapter, 'submission_store', {f'custom-training:{run}': {
        'owner': 'owner', 'fingerprint': fingerprint, 'terminal': terminal}})
    monkeypatch.setattr(adapter, '_seal_custom_worker', lambda *_: {})
    monkeypatch.setattr(adapter, 'custom_training_worker', SimpleNamespace(spawn=lambda *_: SimpleNamespace(
        object_id='fc-12345678', get=lambda **_: {'kind': 'owner-training-worker-v1',
        'holder_id': 'fc-12345678', 'result': {'state': 'succeeded'}})))
    assert adapter._call_custom_training_worker('owner', 'training_status',
        {'run_id': run, 'plan_fingerprint': fingerprint}) == terminal
    with pytest.raises(ValueError):
        adapter._call_custom_training_worker('other', 'training_status',
            {'run_id': run, 'plan_fingerprint': fingerprint})


def test_worker_value_error_logs_only_safe_fixed_trace(monkeypatch, capsys):
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: 'fc-12345678')
    monkeypatch.setattr(adapter, '_open_custom_worker', lambda _: ('owner', 'training_submit', {}))
    def reject(*args, **kwargs):
        raise ValueError('secret-token-DO-NOT-LOG')
    monkeypatch.setattr(adapter, '_dispatch_custom_training', reject)
    result = adapter._run_custom_training_worker({})
    output = capsys.readouterr().out
    assert result['error'] == 'invalid_delegation'
    assert 'owner_training_invalid_input' in output
    assert 'secret-token-DO-NOT-LOG' not in output
    assert 'owner' not in output.replace('owner_training_invalid_input', '')


def test_worker_retains_only_bounded_cancelled_stage_proof(monkeypatch):
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: 'fc-12345678')
    monkeypatch.setattr(adapter, '_open_custom_worker', lambda _: ('owner', 'training_cancel', {}))
    proof = {'kind': 'cancelled_stage_no_gpu_v1', 'run_id': 'a' * 32,
             'plan_fingerprint': 'b' * 64, 'observed_at': 123}
    monkeypatch.setattr(adapter, '_dispatch_custom_training',
        lambda *a, **kw: {'state': 'cancel_requested', 'cancelled_stage_proof': proof,
                         'source_token': 'must-not-be-retained'})
    response = adapter._run_custom_training_worker({})
    assert response['result'] == {'state': 'cancel_requested', 'cancelled_stage_proof': proof}
    assert 'must-not-be-retained' not in repr(response)


def test_worker_preserves_only_boolean_readiness_bound_to_sealed_source_stage(monkeypatch):
    monkeypatch.setattr(adapter.modal, 'current_function_call_id', lambda: 'fc-12345678')
    monkeypatch.setattr(adapter, '_open_custom_worker', lambda _: ('owner', 'training_status', {}))
    monkeypatch.setattr(adapter, '_seal_stage_binding', lambda *_: {'sealed': True})
    result = {'state': 'staging', 'phase': 'source_ready', 'stage_binding': {'private': 'secret'},
              'dataset_upload_ready': True, 'source_token': 'secret'}
    monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *_, **__: dict(result))
    response = adapter._run_custom_training_worker({})
    assert response['result'] == {'state': 'staging', 'phase': 'source_ready',
                                  'sealed_stage_binding': {'sealed': True}, 'dataset_upload_ready': True}
    assert 'secret' not in repr(response)
    for bad in ({**result, 'dataset_upload_ready': 'true'},
                {**result, 'phase': 'running'},
                {key: value for key, value in result.items() if key != 'stage_binding'}):
        monkeypatch.setattr(adapter, '_dispatch_custom_training', lambda *_, value=bad, **__: dict(value))
        assert adapter._run_custom_training_worker({})['error'] == 'invalid_delegation'


def test_cancelled_stage_attestation_uses_cross_language_signature_vector(monkeypatch):
    monkeypatch.setattr(adapter, '_auth_key', lambda: ('key1', bytes([7]) * 32))
    payload = {'kind': 'cancelled_stage_no_gpu_v1', 'owner': 'owner',
      'run_id': 'a99f535884854069b39b332e32290c0b',
      'plan_fingerprint': '4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4',
      'observed_at': 1796909000, 'legacy_adapter_sha': 'cdfb08a5307449335a77a40ab79f6e1a11946cbe'}
    assert adapter._sign_cancelled_stage_attestation(payload)['signature'] == \
        '0daca5d7960757f934365f18b74f796e00f11f5701c84273fcfa26fc2e4ecf6f'


def test_legacy_evidence_requires_exact_worker_result_and_binding(monkeypatch):
    run = 'a99f535884854069b39b332e32290c0b'
    fp = '4bdf46d267e062c8020da4dccb048de9b0c30fc98a1d864ea9f4a63beeca10a4'
    call_id = 'fc-01M9G0T8NHMMQHWFZS40F6WWBN'
    response = {'kind': 'owner-training-worker-v1', 'holder_id': call_id, 'error': 'invalid_delegation'}
    monkeypatch.setattr(adapter.modal.FunctionCall, 'from_id', lambda value: SimpleNamespace(
        get=lambda *, timeout: response if value == call_id and timeout == 0 else None))
    assert adapter._reviewed_legacy_worker_failed_before_result(run, fp) is True
    assert adapter._reviewed_legacy_worker_failed_before_result('a' * 32, fp) is False
    assert adapter._reviewed_legacy_worker_failed_before_result(run, 'b' * 64) is False
    response['error'] = 'provider_operation_failed'
    assert adapter._reviewed_legacy_worker_failed_before_result(run, fp) is False
