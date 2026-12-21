"""Private adapter -> Space transfer. TLS is mandatory, never log the body.

An authenticated header bounds the upload before scratch allocation. The
private host checks the complete body before asking Sites for its single-use
grant. The transport key is separate from the Sites claim key.
"""
import hashlib
import hmac
import json
import tempfile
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


def _fresh(issued):
    if type(issued) is not int or not -5 <= int(time.time()) - issued <= 120:
        raise ValueError('expired_stage')


def receive_upload(stream, length, *, transport_key, claim_key, store, observed_revision,
                   work_root, deadline):
    """Host-only. Stream must be a bounded HTTP body with a read timeout."""
    if (type(length) is not int or not 37 < length <= 36 + _MAX_HEADER + _MAX_BODY or
            not isinstance(claim_key, bytes) or len(claim_key) != 32 or
            hmac.compare_digest(transport_key, claim_key)):
        raise ValueError('invalid_stage_envelope')
    n = int.from_bytes(_read(stream, 4, deadline), 'big')
    if not 1 <= n <= _MAX_HEADER or n + 36 >= length:
        raise ValueError('invalid_stage_length')
    tag = _read(stream, 32, deadline)
    header = _read(stream, n, deadline)
    if not hmac.compare_digest(tag, _mac(transport_key, header)):
        raise ValueError('invalid_stage_authentication')
    meta = json.loads(header)
    _fresh(meta['issued'])
    size = _size(meta['descriptor'])
    if length != n + 36 + size:
        raise ValueError('invalid_stage_length')
    plan = dict(json.loads(meta['saved']), run_id=meta['run_id'])
    validate_owner_hf_plan_binding(meta['owner'], meta['fingerprint'], meta['saved'], plan)
    if plan.get('expected_space_revision') != observed_revision:
        raise ValueError('invalid_tensor_target')
    request = dict(approved_plan=plan, run_id=meta['run_id'], saved_plan_json=meta['saved'],
                   plan_fingerprint=meta['fingerprint'], owner_hf_result_request={})
    with tempfile.TemporaryFile(dir=work_root) as staged:
        digest = hashlib.sha256()
        for data in _body(stream, size, deadline):
            digest.update(data)
            staged.write(data)
        if not hmac.compare_digest(digest.hexdigest(), meta['sha256']):
            raise ValueError('invalid_stage_digest')
        staged.seek(0)
        _fresh(meta['issued'])
        check_deadline(deadline)
        from space_parent import receive_staged
        return receive_staged(store, meta['owner'], request, claim_key=claim_key,
                              observed_revision=observed_revision, stream=staged,
                              descriptor=meta['descriptor'], work_root=work_root,
                              output_dir=work_root / 'output')


_RECEIPT = b'gpu-control/owner-hf-receipt/v1\0'
_HOST = 'unjuno-gpu-control-owner-eval.hf.space'
_PATH = '/internal/owner-evaluation/v1'


def signed_response(stream, length, **host_context):
    """Private host only. No caller-supplied overrides for host_context."""
    receipt = receive_upload(stream, length, **host_context)
    if 'result' not in receipt:
        raise ValueError('hf_receipt_unavailable')
    data = json.dumps(receipt, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(',', ':')).encode()
    return hmac.digest(host_context['transport_key'], _RECEIPT + data, 'sha256') + data


def send_once(store, owner, request, descriptor, stream, *, transport_key, hf_token, deadline):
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
    return read_owner_hf_receipt(store, owner, request)


def install_private_route(app, *, host_context):
    """Mount on a private FastAPI host only. No launch or public sharing.

    host_context is a trusted zero-argument context manager. It must enforce
    admission, quota, isolation and a hard worker timeout, supply fresh private
    scratch and an independent Space revision, and clean up on every exit.
    """
    import asyncio
    from fastapi import Request, Response

    busy = asyncio.Lock()

    @app.post(_PATH, include_in_schema=False)
    async def evaluate_upload(request: Request):
        headers = {'Cache-Control': 'no-store'}
        if (request.headers.get('content-type') != 'application/octet-stream' or
                'content-encoding' in request.headers or 'transfer-encoding' in request.headers or
                len(request.headers.getlist('content-length')) != 1):
            return Response(status_code=400, headers=headers)
        value = request.headers['content-length']
        if not value.isascii() or not value.isdigit() or len(value) > 9 or not 37 < int(value) <= 36 + _MAX_HEADER + _MAX_BODY:
            return Response(status_code=413, headers=headers)
        if busy.locked():
            return Response(status_code=429, headers=headers)
        async with busy:
            try:
                with host_context() as context:
                    with tempfile.TemporaryFile(dir=context['work_root']) as body:
                        received = 0
                        async with asyncio.timeout(30):
                            async for chunk in request.stream():
                                received += len(chunk)
                                if received > int(value):
                                    raise ValueError('invalid_stage_length')
                                body.write(chunk)
                        if received != int(value):
                            raise ValueError('invalid_stage_length')
                        body.seek(0)
                        # Wait for the thread before releasing scratch, including
                        # when the client disconnects during GPU execution.
                        task = asyncio.create_task(asyncio.to_thread(
                            signed_response, body, received, **context))
                        try:
                            packet = await asyncio.shield(task)
                        except asyncio.CancelledError:
                            await task
                            raise
                return Response(packet, media_type='application/octet-stream', headers=headers)
            except Exception:
                # Never return provider text, request bytes, credentials or paths.
                return Response(status_code=503, headers=headers)
