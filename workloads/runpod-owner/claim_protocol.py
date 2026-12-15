"""Create the authenticated, single-use owner worker claim payload.

The caller owns credential storage and HTTPS transport. Never make the claim
key or this function available inside the isolated repository process.
"""
import hashlib
import hmac
import re


def create_claim_body(run_id, worker_fingerprint, owner_binding_sha256, issued_at, key):
    if (not isinstance(run_id, str) or re.fullmatch(r'[a-f0-9]{32}', run_id) is None or
            not isinstance(worker_fingerprint, str) or re.fullmatch(r'[a-f0-9]{64}', worker_fingerprint) is None or
            not isinstance(owner_binding_sha256, str) or re.fullmatch(r'[a-f0-9]{64}', owner_binding_sha256) is None or
            type(issued_at) is not int or issued_at < 0 or not isinstance(key, bytes) or len(key) != 32):
        raise ValueError('invalid_claim')
    message = '\n'.join(('gpu-control/runpod-owner-claim/v1', run_id, worker_fingerprint,
                          owner_binding_sha256, str(issued_at))).encode('ascii')
    return {'run_id': run_id, 'worker_fingerprint': worker_fingerprint,
            'owner_binding_sha256': owner_binding_sha256, 'issued_at': issued_at,
            'signature': hmac.new(key, message, hashlib.sha256).hexdigest()}
