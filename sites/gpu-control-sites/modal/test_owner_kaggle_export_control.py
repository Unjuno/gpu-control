import pytest

from owner_kaggle_export_control import begin_export_once
from test_owner_kaggle_export_entrypoint import request


class Store:
    def __init__(self): self.items = {}
    def put(self, key, value, *, skip_if_exists):
        assert skip_if_exists is True
        if key in self.items: return False
        self.items[key] = value
        return True


def test_same_export_is_never_launched_twice_after_response_loss():
    store, attempts = Store(), []
    def launch():
        attempts.append('sent')
        raise OSError('private provider error')
    kwargs = dict(owner='owner', arguments=request(), account='UnjunoOrg',
                  artifact_repo='example/private', store=store, launch=launch)
    first = begin_export_once(**kwargs)
    second = begin_export_once(**kwargs)
    assert first['state'] == second['state'] == 'uncertain'
    assert attempts == ['sent'] and 'private' not in str(first)


def test_valid_sender_is_bound_and_invalid_owner_never_claims():
    store = Store()
    args = request()
    kwargs = dict(arguments=args, account='UnjunoOrg', artifact_repo='example/private',
                  store=store, launch=lambda: {'state':'running','sandbox_id':'sb-12345678'})
    with pytest.raises(ValueError):
        begin_export_once(owner='other', **kwargs)
    assert store.items == {}
    result = begin_export_once(owner='owner', **kwargs)
    assert result['state'] == 'running' and result['sandbox_id'] == 'sb-12345678'
    assert result['binding_sha256'] == args['export_binding']


def test_malformed_handle_is_uncertain():
    result = begin_export_once(owner='owner', arguments=request(), account='UnjunoOrg',
        artifact_repo='example/private', store=Store(), launch=lambda: {'state':'running','sandbox_id':'bad'})
    assert result['state'] == 'uncertain' and 'sandbox_id' not in result
