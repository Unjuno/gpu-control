"""Read-only Space receipt recovery. Never dispatch, renew or release a run."""
import hashlib
import hmac
import http.client
import json
import os
import re
import time

from owner_hf_plan_binding import read_owner_hf_receipt, save_verified_hf_receipt

HOST = 'unjuno-gpu-control-owner-eval.hf.space'
PATH = '/internal/owner-evaluation/v1/receipt'
_LOOKUP = b'gpu-control/owner-hf-lookup/v1\0'
_REPLY = b'gpu-control/owner-hf-lookup-result/v1\0'
_READY = b'gpu-control/owner-hf-receiver/v1\0'
_LIMIT = 65536
_PACKET_SIZE = 32 + 32 + 64 + 10 + 32 + 3  # MAC, run, fingerprint, timestamp, nonce and delimiters


def _tag(key, data):
    if type(key) is not bytes or len(key) != 32:
        raise ValueError('invalid_stage_key')
    return hmac.digest(key, data, 'sha256')


def lookup_packet(store, packet, key):
    """Space journal lookup. No scratch, claims, quota probes or GPU imports."""
    tag, body = packet[:32], packet[32:]
    if not hmac.compare_digest(tag, _tag(key, _LOOKUP + body)):
        raise ValueError('invalid_hf_lookup')
    match = re.fullmatch(rb'([a-f0-9]{32}):([a-f0-9]{64}):([0-9]{10}):[a-f0-9]{32}', body)
    if not match or abs(int(time.time()) - int(match[3])) > 60:
        raise ValueError('invalid_hf_lookup')
    receipt = store.get('hf-eval-v1:' + match[1].decode() + ':' + match[2].decode())
    if receipt is None:
        receipt = b''
    if type(receipt) is not bytes or len(receipt) > _LIMIT:
        raise ValueError('invalid_hf_receipt')
    return _tag(key, _REPLY + tag + receipt) + receipt


def receiver_tag(key, lookup_tag, revision, digest):
    """Bind the trusted host's boot checks to the current empty lookup."""
    if (len(lookup_tag)!=32 or not re.fullmatch('[a-f0-9]{40}',revision) or
            not re.fullmatch('hf-python-sha256:[a-f0-9]{64}',digest)):
        raise ValueError('invalid_hf_host')
    return _tag(key,_READY+lookup_tag+revision.encode('ascii')+digest.encode('ascii')).hex()


def install_receipt_route(app, *, store, transport_key, receiver=None):
    from fastapi import Request, Response

    @app.post(PATH, include_in_schema=False)
    async def lookup(request: Request):
        import asyncio
        headers = {'Cache-Control': 'no-store'}
        if (request.headers.getlist('content-length') != [str(_PACKET_SIZE)] or
                'transfer-encoding' in request.headers or 'content-encoding' in request.headers or
                request.headers.get('content-type') != 'application/octet-stream'):
            return Response(status_code=400, headers=headers)
        try:
            packet = bytearray()
            async with asyncio.timeout(5):
                async for chunk in request.stream():
                    if len(packet) + len(chunk) > _PACKET_SIZE:
                        raise ValueError()
                    packet.extend(chunk)
            data = await asyncio.to_thread(lookup_packet, store, bytes(packet), transport_key)
            if len(data)==32 and receiver is not None:
                identity=receiver()
                if identity is not None:
                    headers['X-GPU-Control-Receiver']=receiver_tag(transport_key,bytes(packet[:32]),*identity)
            return Response(data, media_type='application/octet-stream', headers=headers)
        except Exception:
            return Response(status_code=503, headers=headers)


def recover_receipt(store, owner, request):
    """Authenticated adapter only. Require local proof of an attempted send."""
    existing = read_owner_hf_receipt(store, owner, request)
    if ('result' in existing or os.environ.get('OWNER_HF_RECOVERY_ENABLED') != 'true' or
            os.environ.get('OWNER_HF_SEPARATE_SECRET_ENABLED') != 'true' or
            store.get('hf-send-v1:' + request['run_id']) != request['plan_fingerprint']):
        return existing
    token = os.environ.get('HF_TOKEN', '')
    secret = os.environ.get('OWNER_HF_TRANSPORT_KEY', '')
    if not re.fullmatch('hf_[a-zA-Z0-9]{1,256}', token) or not re.fullmatch('[a-f0-9]{64}', secret):
        raise ValueError('hf_recovery_unavailable')
    key = bytes.fromhex(secret)
    body = ':'.join((request['run_id'], request['plan_fingerprint'], str(int(time.time())),
                     os.urandom(16).hex())).encode()
    tag = _tag(key, _LOOKUP + body)
    conn = http.client.HTTPSConnection(HOST, timeout=5)
    try:
        conn.request('POST', PATH, body=tag + body, headers={
            'Authorization': 'Bearer ' + token, 'Content-Type': 'application/octet-stream',
            'Cache-Control': 'no-store'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('hf_recovery_unavailable')
        packet = response.read(32 + _LIMIT + 1)
    except (OSError, http.client.HTTPException):
        raise ValueError('hf_recovery_unavailable') from None
    finally:
        conn.close()
    data = packet[32:]
    if len(data) > _LIMIT or not hmac.compare_digest(packet[:32], _tag(key, _REPLY + tag + data)):
        raise ValueError('invalid_hf_lookup_reply')
    if not data:
        return existing
    receipt = json.loads(data)
    save_verified_hf_receipt(store, owner, request, receipt)
    return read_owner_hf_receipt(store, owner, request)
