"""Check the receipt channel for the pinned private Space without a run."""
import hmac
import http.client
import os
import re
import time

from owner_hf_recovery import HOST, PATH, _LOOKUP, _REPLY, _tag, receiver_tag


def observe_receipt_channel(expected, revision, metadata, *, receiver_digest=None):
    # No user-supplied identifier or payload enters the probe. Even for the
    # right account never forward a credential to a different/sleeping build.
    if (expected.lower() != 'unjuno' or metadata.get('space_access') != 'verified' or
            metadata.get('space_revision') != revision or not isinstance(revision, str) or
            not re.fullmatch('[a-f0-9]{40}', revision) or metadata.get('space_stage') != 'RUNNING' or
            metadata.get('zero_gpu_configured') is not True):
        return 'not_checked'
    token = os.environ.get('HF_TOKEN', '')
    secret = os.environ.get('OWNER_HF_TRANSPORT_KEY', '')
    if (os.environ.get('OWNER_HF_SEPARATE_SECRET_ENABLED') != 'true' or
            os.environ.get('OWNER_HF_RECOVERY_ENABLED') != 'true' or
            not re.fullmatch('hf_[a-zA-Z0-9]{1,256}', token) or not re.fullmatch('[a-f0-9]{64}', secret)):
        return 'not_configured'
    # A genuine empty lookup is bound to this random identity and nonce.
    # Never claim a send, touch an existing receipt, or import the GPU runtime.
    key = bytes.fromhex(secret)
    body = ':'.join((os.urandom(16).hex(), os.urandom(32).hex(), str(int(time.time())),
                     os.urandom(16).hex())).encode('ascii')
    tag = _tag(key, _LOOKUP + body)
    conn = http.client.HTTPSConnection(HOST, timeout=5)
    try:
        conn.request('POST', PATH, body=tag + body, headers={
            'Authorization': 'Bearer ' + token, 'Content-Type': 'application/octet-stream',
            'Cache-Control': 'no-store'})
        reply = conn.getresponse()
        if reply.status in (401, 403):
            return 'access_denied'
        if reply.status == 404:
            return 'route_unavailable'
        if reply.status != 200:
            return 'unavailable'
        if not hmac.compare_digest(reply.read(33), _tag(key, _REPLY + tag)):
            return 'unverified_reply'
        if receiver_digest is None:
            return 'verified_empty_lookup'
        value=reply.getheader('X-GPU-Control-Receiver')
        if (not isinstance(value,str) or not re.fullmatch('[a-f0-9]{64}',value) or
                not hmac.compare_digest(value,receiver_tag(key,tag,revision,receiver_digest))):
            return 'receiver_unverified'
        return 'receiver_verified'
    except TimeoutError:
        return 'timeout'
    except (OSError, http.client.HTTPException):
        return 'unavailable'
    finally:
        conn.close()
