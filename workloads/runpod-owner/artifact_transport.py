"""Stream a bound worker artifact to the fixed GPU Control storage endpoint.

No repository-controlled URL, redirect, proxy, or implicit retry is allowed.
The receiver verifies the signed metadata and R2 verifies the full checksum.
This module does not prove that a remote upload completed after a disconnect.
"""
import asyncio
import base64
import hashlib
import hmac
import http.client
import json
import re
import ssl
import time

_HOST = 'gpu-control-sites.unjuno.chatgpt.site'
_PATH = '/internal/runpod/owner-artifact'
_HEX32 = re.compile(r'[a-f0-9]{32}\Z')
_HEX64 = re.compile(r'[a-f0-9]{64}\Z')
_PART = re.compile(r'[A-Za-z0-9_.-]+\Z')


def _valid_path(path):
    return (isinstance(path, str) and 1 <= len(path) <= 240 and not path.startswith('/') and
            all(p not in ('', '.', '..') and _PART.fullmatch(p) for p in path.split('/')) and
            (path == 'metrics.json' or re.search(r'(^|/)(checkpoint|checkpoints)(/|$)', path, re.I) or
             path.startswith('artifacts/') and len(path.split('/')) >= 2))


def artifact_envelope(run_id, worker_fingerprint, owner_binding, path, size, sha256, issued_at, key):
    if (not isinstance(run_id, str) or not _HEX32.fullmatch(run_id) or
            not isinstance(worker_fingerprint, str) or not _HEX64.fullmatch(worker_fingerprint) or
            not isinstance(owner_binding, str) or not _HEX64.fullmatch(owner_binding) or not _valid_path(path) or
            type(size) is not int or not 1 <= size <= 1024**3 or not isinstance(sha256, str) or
            not _HEX64.fullmatch(sha256) or type(issued_at) is not int or issued_at < 0 or
            not isinstance(key, bytes) or len(key) != 32):
        raise ValueError('invalid_artifact_binding')
    fields = (run_id, worker_fingerprint, owner_binding, path, str(size), sha256, str(issued_at))
    message = '\n'.join(('gpu-control/runpod-owner-artifact/v1', *fields)).encode('ascii')
    return {'run_id': run_id, 'worker_fingerprint': worker_fingerprint, 'owner_binding_sha256': owner_binding,
            'path': path, 'size_bytes': size, 'sha256': sha256, 'issued_at': issued_at,
            'signature': hmac.new(key, message, hashlib.sha256).hexdigest()}


class OwnerArtifactTransport:
    def __init__(self, worker_fingerprint, key):
        if not isinstance(worker_fingerprint, str) or not _HEX64.fullmatch(worker_fingerprint) or not isinstance(key, bytes) or len(key) != 32:
            raise ValueError('invalid_artifact_credential')
        self._worker_fingerprint, self._key = worker_fingerprint, bytearray(key)
        self._attempted, self._total = set(), 0

    def close(self):
        self._key[:] = bytes(len(self._key))

    async def __call__(self, run_id, owner_binding, path, stream, size, sha256):
        if path in self._attempted or len(self._attempted) >= 16 or type(size) is not int or self._total + size > 2 * 1024**3:
            return None
        # Validation is done before marking the exact output as attempted.
        envelope = artifact_envelope(run_id, self._worker_fingerprint, owner_binding, path, size, sha256,
                                     int(time.time()), bytes(self._key))
        self._attempted.add(path)
        self._total += size
        return await asyncio.to_thread(self._send_once, envelope, stream)

    @staticmethod
    def _send_once(envelope, stream):
        encoded = json.dumps(envelope, sort_keys=True, separators=(',', ':')).encode('ascii')
        metadata = base64.urlsafe_b64encode(encoded).rstrip(b'=').decode('ascii')
        connection = http.client.HTTPSConnection(_HOST, timeout=30, context=ssl.create_default_context())
        try:
            connection.putrequest('POST', _PATH)
            connection.putheader('Content-Type', 'application/octet-stream')
            connection.putheader('Content-Length', str(envelope['size_bytes']))
            connection.putheader('X-Gpu-Control-Artifact', metadata)
            connection.endheaders()
            count, digest = 0, hashlib.sha256()
            while chunk := stream.read(min(1024 * 1024, envelope['size_bytes'] - count + 1)):
                count += len(chunk)
                if count > envelope['size_bytes']:
                    return None
                digest.update(chunk)
                connection.send(chunk)
            if count != envelope['size_bytes'] or digest.hexdigest() != envelope['sha256']:
                return None
            response = connection.getresponse()
            if response.status != 200:
                return None
            raw = response.read(1025)
            if len(raw) > 1024:
                return None
            def unique_object(pairs):
                if len({name for name, _ in pairs}) != len(pairs):
                    raise ValueError('duplicate_response_key')
                return dict(pairs)
            value = json.loads(raw, object_pairs_hook=unique_object)
            expected_id = hashlib.sha256(envelope['path'].encode('ascii')).hexdigest()
            if (not isinstance(value, dict) or set(value) != {'artifact_id','size_bytes','sha256','durable'} or
                    value['artifact_id'] != expected_id or type(value['size_bytes']) is not int or
                    value['size_bytes'] != count or value['sha256'] != envelope['sha256'] or value['durable'] is not True):
                return None
            return value
        except (OSError, ValueError, http.client.HTTPException):
            return None
        finally:
            connection.close()
