"""Single-attempt HTTPS transport for an owner worker execution claim.

The claim endpoint is fixed by GPU Control, never supplied by repository code
or the provider response. An ambiguous response is failure, not permission to
retry: the remote one-shot claim may already have been consumed.
"""
import asyncio
import json
import ssl
import time
import urllib.error
import urllib.request

from claim_protocol import create_claim_body

_CLAIM_URL = 'https://gpu-control-sites.unjuno.chatgpt.site/internal/runpod/owner-claim'
_MAX_RESPONSE_BYTES = 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class OwnerClaimTransport:
    """One transport instance belongs to exactly one authenticated job."""
    def __init__(self, key):
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError('invalid_claim_key')
        self._key = bytearray(key)
        self._attempted = False

    def close(self):
        self._key[:] = bytes(len(self._key))

    async def __call__(self, run_id, worker_fingerprint, owner_binding_sha256):
        # No await before the flag: concurrent calls on the worker event loop
        # cannot create multiple requests, including after an ambiguous error.
        if self._attempted:
            return False
        self._attempted = True
        try:
            body = create_claim_body(run_id, worker_fingerprint, owner_binding_sha256,
                                     int(time.time()), bytes(self._key))
            return await asyncio.to_thread(self._send_once, body)
        finally:
            self.close()

    @staticmethod
    def _send_once(body):
        encoded = json.dumps(body, sort_keys=True, separators=(',', ':')).encode('ascii')
        request = urllib.request.Request(_CLAIM_URL, data=encoded, method='POST',
            headers={'Content-Type': 'application/json', 'Accept': 'application/json'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect(),
                                             urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        try:
            with opener.open(request, timeout=10) as response:
                if response.status != 200:
                    return False
                content = response.read(_MAX_RESPONSE_BYTES + 1)
                if len(content) > _MAX_RESPONSE_BYTES:
                    return False
                def unique_object(pairs):
                    if len({key for key, _ in pairs}) != len(pairs):
                        raise ValueError('duplicate_response_key')
                    return dict(pairs)
                value = json.loads(content, object_pairs_hook=unique_object)
                return isinstance(value, dict) and set(value) == {'accepted'} and value['accepted'] is True
        except (OSError, ValueError, urllib.error.URLError):
            return False
