import pytest

from owner_kaggle_metadata import make_owner_kaggle_metadata, make_owner_dataset_metadata


def test_kernel_is_private_offline_and_bound_to_run_dataset():
    run_id = 'a' * 32
    value = make_owner_kaggle_metadata('example-user', run_id, 'NvidiaTeslaT4')
    assert value['id'] == 'example-user/gc-run-' + run_id
    assert value['dataset_sources'] == ['example-user/gc-source-' + run_id]
    assert value['is_private'] is True
    assert value['enable_internet'] is False
    assert value['enable_gpu'] is True
    assert value['code_file'] == 'runner.py'
    assert value['competition_sources'] == [] and value['kernel_sources'] == []
    dataset = make_owner_dataset_metadata('example-user', run_id)
    assert dataset['id'] == value['dataset_sources'][0]
    assert dataset['licenses'] == [{'name': 'unknown'}]
    assert 'source.zip' not in str(dataset)


@pytest.mark.parametrize('owner, run_id, gpu', [
    ('other/owner', 'a' * 32, 'NvidiaTeslaT4'),
    ('example', '../escape', 'NvidiaTeslaT4'),
    ('example', 'a' * 32, 'TpuV6E8'),
])
def test_kernel_rejects_unsafe_identity_and_unreviewed_accelerator(owner, run_id, gpu):
    with pytest.raises(ValueError):
        make_owner_kaggle_metadata(owner, run_id, gpu)
