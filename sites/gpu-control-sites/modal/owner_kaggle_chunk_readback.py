"""Read bounded byte ranges from a previously verified private Kaggle output.

The trusted caller must authenticate the owner, bind the exact plan, verify
the kernel/runner and obtain the descriptor from an immutable approved result.
Provider cleanup can remain unconfirmed; the caller must report that separately.
A chunk is untrusted until the full assembled file's
size and SHA-256 match that saved descriptor. No URL comes from the MCP client.
"""
import base64
import hashlib
import re

from custom_training_plan import validate_output_paths
from owner_kaggle_metadata import make_owner_kaggle_metadata
from owner_kaggle_output_readback import _list_allowed_urls, _terminal_status


PAGE_BYTES = 960 * 1024


def validate_chunk_binding(*, owner, run_id, version, artifact_paths, descriptor, offset, max_bytes, internal_page=False):
    ref = make_owner_kaggle_metadata(owner, run_id, 'NvidiaTeslaT4')['id']
    if (type(version) is not int or version != 1 or not isinstance(artifact_paths, list) or
            any(not isinstance(path, str) for path in artifact_paths) or not isinstance(descriptor, dict)):
        raise ValueError('invalid_artifact_binding')
    validate_output_paths(['metrics.json', 'checkpoint/checkpoint.pt', *artifact_paths])
    sha = descriptor.get('sha256')
    size = descriptor.get('size_bytes')
    if (not isinstance(sha, str) or re.fullmatch(r'[a-f0-9]{64}', sha) is None or
            type(size) is not int or type(offset) is not int or type(max_bytes) is not int or
            type(internal_page) is not bool or not 0 <= offset < size or
            (internal_page and (offset % PAGE_BYTES != 0 or max_bytes != min(PAGE_BYTES, size - offset))) or
            (not internal_page and not 1 <= max_bytes <= 24576)):
        raise ValueError('invalid_artifact_binding')
    extra = {}
    if set(descriptor) == {'filename', 'size_bytes', 'sha256'} and descriptor['filename'] == 'checkpoint.pt':
        if size > 1024**3:
            raise ValueError('invalid_artifact_binding')
        name = 'checkpoint/checkpoint.pt'
    elif set(descriptor) == {'artifact_id', 'path', 'size_bytes', 'sha256'}:
        path = descriptor['path']
        if (not isinstance(path, str) or path not in artifact_paths or size > 256 * 1024**2 or
                descriptor['artifact_id'] != hashlib.sha256(path.encode('utf-8')).hexdigest()):
            raise ValueError('invalid_artifact_binding')
        name = 'checkpoint/' + path
        extra = {'artifact_id': descriptor['artifact_id'], 'path': path}
    else:
        raise ValueError('invalid_artifact_binding')
    return ref, name, size, sha, extra


def read_owner_kaggle_chunk(api, *, owner, run_id, version, artifact_paths, descriptor,
                            offset, max_bytes, observe_exact, fetch=None, internal_page=False):
    ref, name, size, sha, extra = validate_chunk_binding(owner=owner, run_id=run_id, version=version,
        artifact_paths=artifact_paths, descriptor=descriptor, offset=offset, max_bytes=max_bytes, internal_page=internal_page)
    status = _terminal_status(observe_exact, owner, run_id, version, ref)
    entries = _list_allowed_urls(api, ref, version, {name})
    if name not in entries:
        raise ValueError('artifact_not_available')
    end = min(size, offset + max_bytes) - 1
    session = None
    if fetch is None:
        import requests
        session = requests.Session()
        session.trust_env = False
        fetch = session.get
    try:
        try:
            response = fetch(entries[name], stream=True, timeout=(5, 30), allow_redirects=False,
                headers={'Range': f'bytes={offset}-{end}', 'Accept-Encoding': 'identity'})
        except Exception:
            raise ValueError('artifact_download_failed') from None
        try:
            expected = end - offset + 1
            length = response.headers.get('Content-Length')
            encoding = response.headers.get('Content-Encoding', 'identity')
            if (response.status_code != 206 or response.headers.get('Content-Range') != f'bytes {offset}-{end}/{size}' or
                    not isinstance(encoding, str) or encoding.lower() != 'identity' or
                    length is not None and (not isinstance(length, str) or not length.isascii() or
                        not length.isdecimal() or int(length) != expected)):
                raise ValueError('artifact_download_failed')
            data = bytearray()
            for chunk in response.iter_content(chunk_size=24576):
                if not isinstance(chunk, bytes) or len(data) + len(chunk) > expected:
                    raise ValueError('artifact_download_failed')
                data.extend(chunk)
            if len(data) != expected:
                raise ValueError('artifact_download_failed')
        except Exception:
            raise ValueError('artifact_download_failed') from None
        finally:
            try:
                response.close()
            except Exception:
                pass
        if _terminal_status(observe_exact, owner, run_id, version, ref) != status:
            raise ValueError('output_identity_unverified')
        return {**extra, 'offset': offset, 'data': base64.b64encode(data).decode('ascii'),
                'next_offset': end + 1, 'eof': end + 1 == size, 'size_bytes': size, 'sha256': sha,
                'integrity': 'unverified_until_full_file_sha256_matches'}
    finally:
        if session is not None:
            session.close()
