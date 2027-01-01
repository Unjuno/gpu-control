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


def test_checkpoint_is_bound_to_exact_bytes_and_verified_before_exposure(tmp_path):
    repo, wheels, plan, binding = fixture(tmp_path)
    checkpoint = b'checkpoint content'
    expected = {'size_bytes':len(checkpoint), 'sha256':hashlib.sha256(checkpoint).hexdigest()}
    stream, descriptor = assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan,
        stage_binding=binding, checkpoint_stream=io.BytesIO(checkpoint), checkpoint_descriptor=expected)
    try:
        assert descriptor['checkpoint'] == expected
        with verified_owner_hf_input(stream, descriptor, temporary_parent=tmp_path) as root:
            assert (root / 'checkpoint.pt').read_bytes() == checkpoint
        assert not root.exists()
        with pytest.raises(ValueError, match='hf_checkpoint_digest_mismatch'):
            with verified_owner_hf_input(stream, {**descriptor, 'checkpoint':{**expected, 'sha256':'0'*64}}, temporary_parent=tmp_path):
                pytest.fail('unverified checkpoint must not be exposed')
        with zipfile.ZipFile(stream) as original:
            forged = io.BytesIO()
            with zipfile.ZipFile(forged, 'w', compression=zipfile.ZIP_STORED) as target:
                for name in original.namelist():
                    target.writestr(name, b'X' * len(checkpoint) if name == 'checkpoint.pt' else original.read(name))
        with pytest.raises(ValueError, match='hf_checkpoint_digest_mismatch'):
            with verified_owner_hf_input(forged, {**descriptor, 'input_size_bytes':len(forged.getvalue())}, temporary_parent=tmp_path):
                pytest.fail('modified checkpoint must not be exposed')
        assert not list(tmp_path.glob('gpu-control-hf-input-*'))
    finally:
        stream.close()
    with pytest.raises(ValueError, match='hf_checkpoint_digest_mismatch'):
        assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan, stage_binding=binding,
            checkpoint_stream=io.BytesIO(b'X' * len(checkpoint)), checkpoint_descriptor=expected)
    with pytest.raises(ValueError, match='invalid_hf_checkpoint_descriptor'):
        assemble_owner_hf_inputs(objects=repo, wheelhouse=wheels, plan=plan, stage_binding=binding,
            checkpoint_stream=io.BytesIO(checkpoint))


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
