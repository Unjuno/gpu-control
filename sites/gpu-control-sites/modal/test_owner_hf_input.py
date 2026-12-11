import hashlib
import io
import zipfile

import pytest

from owner_hf_input import verified_owner_hf_input
from owner_hf_source import assemble_owner_hf_inputs
from test_owner_hf_source import fixture


def test_round_trip_validates_and_cleans_private_input(tmp_path):
    repo, wheels, plan, binding = fixture(tmp_path)
    stream, descriptor = assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan, stage_binding=binding)
    try:
        with verified_owner_hf_input(stream, descriptor, temporary_parent=tmp_path) as root:
            assert (root / 'example-1.0-py3-none-any.whl').read_bytes() == b'wheel fixture'
            assert hashlib.sha256((root / 'source.zip').read_bytes()).hexdigest() == descriptor['source_sha256']
        assert not root.exists()
    finally:
        stream.close()


@pytest.mark.parametrize('key', ['source_sha256', 'wheelhouse_sha256'])
def test_wrong_saved_hash_never_yields_input(tmp_path, key):
    repo, wheels, plan, binding = fixture(tmp_path)
    stream, descriptor = assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan, stage_binding=binding)
    try:
        with pytest.raises(ValueError):
            with verified_owner_hf_input(stream, {**descriptor, key:'0'*64}, temporary_parent=tmp_path):
                pytest.fail('unverified content must not be exposed')
        assert not list(tmp_path.glob('gpu-control-hf-input-*'))
    finally:
        stream.close()


@pytest.mark.parametrize('name', ['../escape.whl', 'wheels/../../escape.whl', 'wheels/a/b.whl'])
def test_rejects_unsafe_archive_names(tmp_path, name):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
        archive.writestr('source.zip', b'x')
        archive.writestr(name, b'wheel')
    descriptor = {'source_sha256':hashlib.sha256(b'x').hexdigest(),
                  'wheelhouse_sha256':'0'*64, 'source_size_bytes':1,
                  'wheelhouse_bytes':5, 'wheelhouse_packages':1, 'input_size_bytes':len(stream.getvalue())}
    with pytest.raises(ValueError, match='invalid_hf_input_archive'):
        with verified_owner_hf_input(stream, descriptor, temporary_parent=tmp_path):
            pytest.fail('unsafe path must not be exposed')
    assert not (tmp_path / 'escape.whl').exists()
    assert not list(tmp_path.glob('gpu-control-hf-input-*'))
