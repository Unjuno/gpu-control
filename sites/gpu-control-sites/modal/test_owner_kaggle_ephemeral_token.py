"""Tests for the Kaggle control-plane-only temporary credential boundary."""
from types import SimpleNamespace

import pytest
import requests

from owner_kaggle_token_guard import (
    DATASET_WRITE_SCOPES,
    KaggleTokenRateLimited,
    _guard_issuer_session,
    is_trusted_ephemeral_admin,
    mint_trusted_ephemeral_admin,
    require_owner_kaggle_write_token,
)


NOW = 1000
OWNER = 'example'
ROOT = 'root-fixture'
CHILD = 'child-fixture'


class Client:
    def __init__(self, *, parent=None, child=None, issued=None):
        self.parent = parent or SimpleNamespace(active=True, username=OWNER, scope='resources.admin:*', exp=2000)
        self.child = child or SimpleNamespace(active=True, username=OWNER, scope='resources.admin:*', exp=1060)
        self.issued = issued or SimpleNamespace(token=CHILD, expires_in=60)
        self._session = requests.Session()
        self._http = SimpleNamespace(_session=self._session, _init_session=lambda: None)
        self.security = SimpleNamespace(oauth_client=SimpleNamespace(introspect_token=self.inspect))
        self.users = SimpleNamespace(account_client=SimpleNamespace(generate_access_token=self.generate))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._session.close()

    def http_client(self):
        return self._http

    def inspect(self, request):
        return self.parent if request.token == ROOT else self.child

    def generate(self, request):
        assert request.expiration_duration.total_seconds() == 60
        assert len(request.authorization_scopes) == 1
        assert request.authorization_scopes[0].role.name == 'resources.admin'
        assert request.authorization_scopes[0].resource_id == -1
        return self.issued


def mint(client):
    return mint_trusted_ephemeral_admin(ROOT, OWNER, 60, client_factory=lambda _: client, clock=lambda: NOW)


def test_mints_and_introspects_a_short_lived_personal_role():
    assert mint(Client()) == CHILD
    assert mint_trusted_ephemeral_admin(ROOT, OWNER, 60, client_factory=lambda _: Client(),
        clock=lambda: NOW, include_expiration=True) == (CHILD, 1060)


@pytest.mark.parametrize('change', [
    {'parent': SimpleNamespace(active=True, username='other', scope='resources.admin:*', exp=2000)},
    {'parent': SimpleNamespace(active=True, username=OWNER, scope='resources.admin:123', exp=2000)},
    {'child': SimpleNamespace(active=True, username='other', scope='resources.admin:*', exp=1060)},
    {'child': SimpleNamespace(active=True, username=OWNER, scope='resources.admin:123', exp=1060)},
    {'child': SimpleNamespace(active=True, username=OWNER, scope='resources.admin:*', exp=1000)},
    {'child': SimpleNamespace(active=True, username=OWNER, scope='resources.admin:*', exp=1100)},
    {'child': SimpleNamespace(active=True, username=OWNER, scope='resources.admin:*', exp=None)},
    {'issued': SimpleNamespace(token=ROOT, expires_in=60)},
    {'issued': SimpleNamespace(token=CHILD, expires_in=61)},
])
def test_rejects_wrong_identity_scope_or_lifetime_without_returning_credentials(change):
    with pytest.raises(ValueError, match='^kaggle_ephemeral_token_unavailable$'):
        mint(Client(**change))


def test_issuer_network_is_bounded_and_fixed_to_kaggle():
    client = Client()
    calls = []
    client._session.send = lambda request, **kwargs: calls.append((request.url, kwargs)) or SimpleNamespace(status_code=200)
    _guard_issuer_session(client)
    allowed = requests.Request('POST', 'https://api.kaggle.com/v1/users.AccountService/GenerateAccessToken').prepare()
    client._session.send(allowed, timeout=100, allow_redirects=True)
    assert calls[0][1] == {'timeout': (5, 5), 'allow_redirects': False, 'proxies': {}}
    for url in ('https://example.com/v1/users.AccountService/GenerateAccessToken',
                'https://api.kaggle.com/v1/users.AccountService/GenerateAccessToken?redirect=1'):
        with pytest.raises(ValueError, match='kaggle_token_target_invalid'):
            client._session.send(requests.Request('POST', url).prepare())


def test_rate_limit_is_a_sanitized_bounded_signal():
    client = Client()
    closed = []
    client._session.send = lambda request, **kwargs: SimpleNamespace(
        status_code=429, headers={'retry-after': '45'}, close=lambda: closed.append(True))
    _guard_issuer_session(client)
    request = requests.Request('POST', 'https://api.kaggle.com/v1/users.AccountService/GenerateAccessToken').prepare()
    with pytest.raises(KaggleTokenRateLimited, match='^kaggle_token_rate_limited$') as error:
        client._session.send(request)
    assert error.value.retry_after_seconds == 45 and closed == [True]
    assert error.value.operation == 'generate'
    request = requests.Request('POST', 'https://api.kaggle.com/v1/security.OAuthService/IntrospectToken').prepare()
    with pytest.raises(KaggleTokenRateLimited) as error:
        client._session.send(request)
    assert error.value.operation == 'introspect'
    assert KaggleTokenRateLimited(999999).retry_after_seconds == 120


def test_rate_limit_survives_the_issuer_without_provider_details():
    client = Client()
    def limited(_request):
        raise KaggleTokenRateLimited(45, 'generate')
    client.users.account_client.generate_access_token = limited
    with pytest.raises(KaggleTokenRateLimited, match='^kaggle_token_rate_limited$') as error:
        mint(client)
    assert error.value.retry_after_seconds == 45
    assert error.value.operation == 'generate'


def test_broad_role_is_accepted_only_for_opted_in_isolated_worker():
    client = Client()
    with pytest.raises(ValueError, match='kaggle_write_identity_unverified'):
        require_owner_kaggle_write_token(client, OWNER, CHILD, required_scopes=DATASET_WRITE_SCOPES, now=NOW)
    require_owner_kaggle_write_token(client, OWNER, CHILD, required_scopes=DATASET_WRITE_SCOPES,
                                     now=NOW, allow_trusted_ephemeral_admin=True)
    assert not is_trusted_ephemeral_admin(client.child, OWNER, now=1060)
    assert not is_trusted_ephemeral_admin(SimpleNamespace(active=True, username=OWNER,
        scope='resources.admin:*', exp=NOW + 906), OWNER, now=NOW)
