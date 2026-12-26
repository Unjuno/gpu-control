"""Private adapter -> Space transfer. TLS is mandatory, never log the body.

An authenticated header bounds the upload before scratch allocation. The
private host checks the complete body before asking Sites for its single-use
grant. The transport key is separate from the Sites claim key.
"""
import hashlib
import hmac
import json
import re
import time

from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_source_bundle import check_deadline

_DOMAIN = b'gpu-control/owner-hf-stage/v1\0'
_MAX_HEADER = 128 * 1024
_MAX_BODY = 128 * 1024 * 1024
_CHUNK = 256 * 1024


def _mac(key, header):
    if type(key) is not bytes or len(key) != 32:
        raise ValueError('invalid_stage_key')
    return hmac.digest(key, _DOMAIN + header, 'sha256')


def _size(descriptor):
    size = descriptor.get('input_size_bytes') if isinstance(descriptor, dict) else None
    if type(size) is not int or not 1 <= size <= _MAX_BODY:
        raise ValueError('invalid_stage_size')
    return size


def _read(stream, size, deadline):
    data = bytearray()
    while len(data) < size:
        check_deadline(deadline)
        chunk = stream.read(size - len(data))
        if not chunk or len(chunk) > size - len(data):
            raise ValueError('invalid_stage_length')
        data.extend(chunk)
    return bytes(data)


def _body(stream, size, deadline):
    while size:
        chunk = _read(stream, min(_CHUNK, size), deadline)
        size -= len(chunk)
        yield chunk
    check_deadline(deadline)
    if stream.read(1):
        raise ValueError('invalid_stage_length')


def stage_upload(owner, request, descriptor, stream, *, transport_key, deadline):
    """Return exact Content-Length and a one-shot iterator for a private POST."""
    plan = request['approved_plan']
    validate_owner_hf_plan_binding(owner, request['plan_fingerprint'], request['saved_plan_json'], plan)
    if request['run_id'] != plan['run_id'] or descriptor['run_id'] != plan['run_id']:
        raise ValueError('invalid_stage_run')
    size = _size(descriptor)
    digest = hashlib.sha256()
    stream.seek(0)
    for data in _body(stream, size, deadline):
        digest.update(data)
    stream.seek(0)
    header = json.dumps(dict(owner=owner, run_id=plan['run_id'], descriptor=descriptor,
                             saved=request['saved_plan_json'], fingerprint=request['plan_fingerprint'],
                             issued=int(time.time()), sha256=digest.hexdigest()),
                        ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    if len(header) > _MAX_HEADER:
        raise ValueError('invalid_stage_header')
    prefix = len(header).to_bytes(4, 'big') + _mac(transport_key, header) + header

    def chunks():
        yield prefix
        yield from _body(stream, size, deadline)
    return len(prefix) + size, chunks()


_RECEIPT = b'gpu-control/owner-hf-receipt/v1\0'
_HOST = 'unjuno-gpu-control-owner-eval.hf.space'
_PATH = '/internal/owner-evaluation/v1'


def send_once(store, owner, request, descriptor, stream, *, transport_key, hf_token, deadline,
              release_proofs=None):
    """Trusted adapter after live preflight. Never retry, follow redirects or poll by POST."""
    import http.client
    from owner_hf_plan_binding import read_owner_hf_receipt, save_verified_hf_receipt

    existing = read_owner_hf_receipt(store, owner, request)
    if 'result' in existing:
        return existing
    dispatch_key = 'hf-send-v1:' + request['run_id']
    if store.get(dispatch_key) is not None:
        return existing
    if not isinstance(hf_token, str) or not hf_token.isascii() or not (
            hf_token.startswith('hf_') and hf_token[3:].isalnum()):
        raise ValueError('invalid_space_credential')
    length, chunks = stage_upload(owner, request, descriptor, stream,
                                  transport_key=transport_key, deadline=deadline)
    check_deadline(deadline)
    if store.put(dispatch_key, request['plan_fingerprint'], skip_if_exists=True) is not True:
        return read_owner_hf_receipt(store, owner, request)
    conn = http.client.HTTPSConnection(_HOST, timeout=min(90, max(0.1, deadline-time.monotonic())))
    try:
        conn.request('POST', _PATH, body=chunks, headers={
            'Authorization': 'Bearer ' + hf_token, 'Content-Length': str(length),
            'Content-Type': 'application/octet-stream', 'Cache-Control': 'no-store'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('hf_receipt_unavailable')
        packet = response.read(32 + 65536 + 1)
        proof = response.getheader('X-GPU-Control-Release') if release_proofs is not None else None
    except (OSError, http.client.HTTPException):
        raise ValueError('hf_delivery_uncertain') from None
    finally:
        conn.close()
    tag, data = packet[:32], packet[32:]
    if not 1 <= len(data) <= 65536 or not hmac.compare_digest(
            tag, hmac.digest(transport_key, _RECEIPT + data, 'sha256')):
        raise ValueError('invalid_space_response')
    receipt = json.loads(data)
    save_verified_hf_receipt(store, owner, request, receipt)
    if (release_proofs is not None and isinstance(proof, str) and re.fullmatch('[0-9a-f]{64}', proof)
            and receipt.get('tensor_observation') and receipt['result']['state']=='completed_gpu_unverified'):
        # Only Sites can verify the claim-key signature. The adapter forwards
        # it after its own temporary stage directory is gone.
        release_proofs.append(proof)
    return read_owner_hf_receipt(store, owner, request)
