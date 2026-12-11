import base64
import hashlib
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from owner_kaggle_chunk_readback import read_owner_kaggle_chunk

RUN, DIGEST = 'a' * 32, 'b' * 64


class Response:
    def __init__(self, body, content_range, status=206):
        self.status_code = status
        self.headers = {'Content-Range': content_range, 'Content-Length': str(len(body))}
        self.body = body

    def iter_content(self, chunk_size):
        yield self.body

    def close(self):
        pass


def api_for(path):
    def listing(request):
        assert request.user_name == 'example' and request.kernel_slug == 'gc-run-' + RUN
        assert request.version_label == 'v1'
        return SimpleNamespace(next_page_token='', files=[SimpleNamespace(file_name=path,
            url='https://storage.googleapis.com/example/output?signature=private')])
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=SimpleNamespace(
        list_kernel_session_output=listing)))
    return SimpleNamespace(build_kaggle_client=lambda: nullcontext(client))


def observation(owner, run_id, version):
    return {'kernel_id': f'{owner}/gc-run-{run_id}', 'private': True,
            'versionNumber': version, 'status': 'complete'}


def test_reads_exact_bounded_checkpoint_range():
    calls = []
    def fetch(_url, **kwargs):
        calls.append(kwargs)
        return Response(b'def', 'bytes 3-5/9')
    result = read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), owner='example', run_id=RUN,
        version=1, artifact_paths=[], descriptor={'filename': 'checkpoint.pt', 'size_bytes': 9, 'sha256': DIGEST},
        offset=3, max_bytes=3, observe_exact=observation, fetch=fetch)
    assert base64.b64decode(result['data']) == b'def'
    assert result['offset'] == 3 and result['next_offset'] == 6 and not result['eof']
    assert result['sha256'] == DIGEST and result['integrity'] == 'unverified_until_full_file_sha256_matches'
    assert calls[0]['headers'] == {'Range': 'bytes=3-5', 'Accept-Encoding': 'identity'}
    assert calls[0]['allow_redirects'] is False


def test_internal_page_read_can_fetch_one_bounded_page_without_changing_public_limit():
    data = b'x' * (960 * 1024)
    options = dict(owner='example', run_id=RUN, version=1, artifact_paths=[],
        descriptor={'filename': 'checkpoint.pt', 'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()},
        offset=0, max_bytes=len(data), observe_exact=observation,
        fetch=lambda *_args, **_kw: Response(data, f'bytes 0-{len(data)-1}/{len(data)}'))
    with pytest.raises(ValueError):
        read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), **options)
    result = read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), **options, internal_page=True)
    assert base64.b64decode(result['data']) == data and result['eof'] is True
    for change in ({'offset': 1, 'max_bytes': len(data) - 1}, {'max_bytes': len(data) + 1}, {'max_bytes': 1}):
        with pytest.raises(ValueError):
            read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), **{**options, **change}, internal_page=True)


def test_reads_only_declared_artifact_with_matching_id():
    path = 'artifacts/report.txt'
    descriptor = {'path': path, 'artifact_id': hashlib.sha256(path.encode()).hexdigest(),
                  'size_bytes': 3, 'sha256': DIGEST}
    result = read_owner_kaggle_chunk(api_for('checkpoint/' + path), owner='example', run_id=RUN,
        version=1, artifact_paths=[path], descriptor=descriptor, offset=0, max_bytes=10,
        observe_exact=observation, fetch=lambda *_args, **_kw: Response(b'abc', 'bytes 0-2/3'))
    assert result['artifact_id'] == descriptor['artifact_id'] and result['eof'] is True
    with pytest.raises(ValueError):
        read_owner_kaggle_chunk(api_for('checkpoint/' + path), owner='example', run_id=RUN,
            version=1, artifact_paths=[], descriptor=descriptor, offset=0, max_bytes=10,
            observe_exact=observation, fetch=lambda *_args, **_kw: pytest.fail('must not fetch'))


def test_multiple_chunks_assemble_to_saved_digest():
    data = b'checkpoint-data'
    digest = hashlib.sha256(data).hexdigest()
    descriptor = {'filename': 'checkpoint.pt', 'size_bytes': len(data), 'sha256': digest}
    def fetch(_url, **kwargs):
        start, end = map(int, kwargs['headers']['Range'].removeprefix('bytes=').split('-'))
        return Response(data[start:end + 1], f'bytes {start}-{end}/{len(data)}')
    pieces, offset = [], 0
    while offset < len(data):
        chunk = read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), owner='example', run_id=RUN,
            version=1, artifact_paths=[], descriptor=descriptor, offset=offset, max_bytes=4,
            observe_exact=observation, fetch=fetch)
        pieces.append(base64.b64decode(chunk['data']))
        offset = chunk['next_offset']
    assert hashlib.sha256(b''.join(pieces)).hexdigest() == digest


def test_status_change_prevents_returning_chunk():
    statuses = iter(['complete', 'error'])
    def observe(owner, run_id, version):
        return {**observation(owner, run_id, version), 'status': next(statuses)}
    with pytest.raises(ValueError, match='output_identity_unverified'):
        read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), owner='example', run_id=RUN,
            version=1, artifact_paths=[], descriptor={'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': DIGEST},
            offset=0, max_bytes=3, observe_exact=observe,
            fetch=lambda *_args, **_kw: Response(b'abc', 'bytes 0-2/3'))


@pytest.mark.parametrize('status,content_range,body', [(200, 'bytes 0-2/3', b'abc'),
    (206, 'bytes 0-2/4', b'abc'), (206, 'bytes 0-1/3', b'abc'), (206, 'bytes 0-2/3', b'ab')])
def test_rejects_incorrect_range_response(status, content_range, body):
    with pytest.raises(ValueError):
        read_owner_kaggle_chunk(api_for('checkpoint/checkpoint.pt'), owner='example', run_id=RUN,
            version=1, artifact_paths=[], descriptor={'filename': 'checkpoint.pt', 'size_bytes': 3, 'sha256': DIGEST},
            offset=0, max_bytes=3, observe_exact=observation,
            fetch=lambda *_args, **_kw: Response(body, content_range, status=status))
