"""Short-lived credentials are shared only inside the trusted control process."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

import owner_kaggle_token_cache as module


def test_concurrent_calls_share_one_verified_token(monkeypatch):
    clock = SimpleNamespace(time=lambda: 1000, monotonic=lambda: 2000)
    monkeypatch.setattr(module, 'time', clock)
    cache = module.EphemeralControlTokenCache()
    calls = []

    def mint(root, owner, ttl, **options):
        calls.append((root, owner, ttl, options))
        return 'child', 1900

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: cache.get('root', 'owner', 180, mint), range(16)))
    assert results == ['child'] * 16
    assert calls == [('root', 'owner', 900, {'include_expiration': True})]


def test_cache_checks_actual_expiry_root_rotation_and_mint_failure(monkeypatch):
    clock = SimpleNamespace(wall=1000, mono=2000)
    monkeypatch.setattr(module, 'time', SimpleNamespace(time=lambda: clock.wall, monotonic=lambda: clock.mono))
    cache = module.EphemeralControlTokenCache()
    calls = []

    def mint(root, owner, ttl, **_):
        calls.append(root)
        return 'child-' + root, clock.wall + 250

    assert cache.get('a', 'owner', 180, mint) == 'child-a'
    assert cache.get('a', 'owner', 180, mint) == 'child-a'
    clock.wall += 61
    clock.mono += 61
    assert cache.get('a', 'owner', 180, mint) == 'child-a'
    assert calls == ['a', 'a']
    assert cache.get('b', 'owner', 180, mint) == 'child-b'
    assert calls == ['a', 'a', 'b']

    def fail(*args, **kwargs):
        raise RuntimeError('sensitive provider response')

    with pytest.raises(ValueError, match='^kaggle_ephemeral_token_unavailable$'):
        cache.get('different-root', 'owner', 180, fail)
    assert cache._entry is None


def test_shorter_actual_expiration_is_never_cached(monkeypatch):
    monkeypatch.setattr(module, 'time', SimpleNamespace(time=lambda: 1000, monotonic=lambda: 2000))
    cache = module.EphemeralControlTokenCache()
    with pytest.raises(ValueError, match='^kaggle_ephemeral_token_unavailable$'):
        cache.get('root', 'owner', 180, lambda *args, **kwargs: ('child', 1100))
    assert cache._entry is None


def test_rate_limit_coalesces_concurrent_calls_and_keeps_the_same_owner_backoff(monkeypatch):
    clock = SimpleNamespace(wall=1000, mono=2000)
    monkeypatch.setattr(module, 'time', SimpleNamespace(time=lambda: clock.wall, monotonic=lambda: clock.mono))
    cache = module.EphemeralControlTokenCache()
    calls = []
    def limited(*args, **kwargs):
        calls.append('mint')
        raise module.KaggleTokenRateLimited(120, 'introspect')
    def request(_):
        try:
            cache.get('root', 'owner', 180, limited)
        except module.KaggleTokenRateLimited as error:
            return error.retry_after_seconds
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(request, range(16))) == [120] * 16
    assert calls == ['mint'] and cache._entry is None
    with pytest.raises(module.KaggleTokenRateLimited):
        cache.get('rotated-root', 'owner', 180, limited)
    with pytest.raises(module.KaggleTokenRateLimited) as error:
        cache.get('root', 'owner', 180, limited)
    assert error.value.operation == 'introspect'
    assert calls == ['mint']
    clock.wall += 120
    clock.mono += 120
    assert cache.get('root', 'owner', 180, lambda *a, **k: ('child', clock.wall + 900)) == 'child'
