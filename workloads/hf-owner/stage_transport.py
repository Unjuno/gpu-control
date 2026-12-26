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
from contextvars import ContextVar
from functools import wraps

from owner_hf_plan_binding import validate_owner_hf_plan_binding
from owner_source_bundle import check_deadline

from owner_hf_sender import (_MAX_HEADER, _MAX_BODY, _mac, _read, _size, _body, _PATH, _RECEIPT,
                             stage_upload, send_once)

_RELEASES = ContextVar('owner_space_release_codes', default=None)


def observe_provider_release(client_type, version):
    """Observe the pinned SDK's actual release response, without logging requests.

    A successful decorated return alone is ambiguous. The SDK accepts an
    unused allocation (204) and a missing allocation (404) with a warning.
    Keep all arguments, responses and exceptions on their original path.
    """
    if version != '0.52.1':
        raise RuntimeError('unsupported_release_observer')
    original = client_type.release
    if getattr(original, '_owner_observer', False):
        return

    @wraps(original)
    def observed(*args, **kwargs):
        response = original(*args, **kwargs)
        events = _RELEASES.get()
        if events is not None:
            events.append(response)
        return response

    observed._owner_observer = True
    client_type.release = observed


def _after_release(packet, events, context):
    """Called after the Space scratch context exits. No claim from the child."""
    if events != [200]:
        return {}
    try:
        context['work_root'].lstat()
    except FileNotFoundError:
        pass
    except OSError:
        return {}
    else:
        return {}
    receipt = json.loads(packet[32:])
    observation = receipt.get('tensor_observation')
    if not observation or receipt['result']['state'] != 'completed_gpu_unverified':
        return {}
    message = '\n'.join(('gpu-control/hf-released/v1', receipt['owner'], receipt['run_id'],
        receipt['plan_fingerprint'], observation['space_revision'], receipt['report_sha256'],
        str(observation['commands']), str(observation['synchronized_cuda_matmuls']))).encode('ascii')
    signature = hmac.digest(context['claim_key'], message, 'sha256').hex()
    return {'X-GPU-Control-Release': signature}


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


def _deliver_receipt(data, key):
    """Mirror into owner D1 before replying, independent of the adapter socket."""
    import http.client
    issued = int(time.time())
    message = b'gpu-control/hf-eval-receipt/v1\n' + str(issued).encode() + b'\n' + data
    payload = json.dumps(dict(issued_at=issued, receipt_json=data.decode(),
                              signature=hmac.digest(key, message, 'sha256').hex()),
                         ensure_ascii=False, separators=(',', ':')).encode()
    conn = http.client.HTTPSConnection('gpu-control-sites.unjuno.chatgpt.site', timeout=5)
    try:
        conn.request('POST', '/internal/hf/evaluation-receipt', payload,
                     {'Content-Type':'application/json'})
        response = conn.getresponse()
        return response.status == 200 and response.read(65) == b'{"accepted":true}'
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def signed_response(stream, length, **host_context):
    """Private host only. No caller-supplied overrides for host_context."""
    receipt = receive_upload(stream, length, **host_context)
    if 'result' not in receipt:
        raise ValueError('hf_receipt_unavailable')
    data = json.dumps(receipt, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(',', ':')).encode()
    # Delivery can fail independently. Preserve the existing signed adapter
    # response and recovery journal in that case. Never retry an evaluation.
    _deliver_receipt(data, host_context['claim_key'])
    return hmac.digest(host_context['transport_key'], _RECEIPT + data, 'sha256') + data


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
            events = []
            token = _RELEASES.set(events)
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
                headers.update(_after_release(packet, events, context))
                return Response(packet, media_type='application/octet-stream', headers=headers)
            except Exception:
                # Never return provider text, request bytes, credentials or paths.
                return Response(status_code=503, headers=headers)
            finally:
                _RELEASES.reset(token)
