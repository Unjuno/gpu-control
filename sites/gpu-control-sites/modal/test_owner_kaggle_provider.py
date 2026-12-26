from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from owner_kaggle_provider import verify_private_dataset


def fake_api(responses, status='ready'):
    observations = iter(responses)
    dataset_api = SimpleNamespace(get_dataset=lambda request: next(observations))
    client = SimpleNamespace(datasets=SimpleNamespace(dataset_api_client=dataset_api))
    return SimpleNamespace(build_kaggle_client=lambda: nullcontext(client), dataset_status=lambda _: status)


def observation(ref, private=True, version=1):
    return SimpleNamespace(ref=ref, is_private=private, current_version_number=version)


def test_verifies_exact_private_dataset_and_stable_version():
    dataset = 'owner/gc-source-' + 'a' * 32
    api = fake_api([observation(dataset), observation(dataset)])
    result = verify_private_dataset(api, 'owner', 'a' * 32, request_factory=SimpleNamespace)
    assert result == {'dataset_id': dataset, 'version': 1, 'private': True, 'status': 'ready'}


@pytest.mark.parametrize('second,status', [
    (observation('other/gc-source-' + 'a' * 32), 'ready'),
    (observation('owner/gc-source-' + 'a' * 32, private=False), 'ready'),
    (observation('owner/gc-source-' + 'a' * 32, version=2), 'ready'),
    (observation('owner/gc-source-' + 'a' * 32), 'pending'),
])
def test_rejects_changed_identity_visibility_version_or_unready(second, status):
    dataset = 'owner/gc-source-' + 'a' * 32
    api = fake_api([observation(dataset), second], status=status)
    with pytest.raises(ValueError, match='dataset_not_verified'):
        verify_private_dataset(api, 'owner', 'a' * 32, request_factory=SimpleNamespace)
