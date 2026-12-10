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


def test_sandbox_backend_uses_initialized_container_app(monkeypatch):
    # Modal rejects the module-level definition if it has not been initialized
    # inside the worker. Passing None resolves the running container's app.
    from modal.app import _App
    from modal.sandbox._common import _resolve_app_id_and_client
    sentinel = object()
    container_app = SimpleNamespace(app_id="ap-test1234", _client=sentinel)
    monkeypatch.setattr(_App, "_get_container_app", staticmethod(lambda: container_app))
    monkeypatch.setattr(adapter.Path, "is_dir", lambda self: True)
    backend = adapter._custom_training_backend()
    assert backend.app is None
    assert _resolve_app_id_and_client(backend.app, None) == ("ap-test1234", sentinel)
    with pytest.raises(ValueError, match="not been initialized"):
        _resolve_app_id_and_client(modal.App("uninitialized"), None)
