"""Fetch staged inputs from the fixed owner-bound control endpoint.

No user-supplied URL, redirects, proxies or automatic retry. The trusted
worker claims the exact run before invoking this transport.
"""
import asyncio
import hashlib
import hmac
import re
import time

_HOST='gpu-control-sites.unjuno.chatgpt.site'
_PATH='/internal/runpod/owner-input'
_H32=re.compile(r'[a-f0-9]{32}\Z')
_H64=re.compile(r'[a-f0-9]{64}\Z')
MAX_WHEELHOUSE_BYTES=4*1024**3
_LIMITS={'source':68*1024*1024,'wheelhouse':MAX_WHEELHOUSE_BYTES+1024*1024}


def input_envelope(run_id,worker_fingerprint,owner_binding,kind,issued_at,key):
    if (not isinstance(run_id,str) or not _H32.fullmatch(run_id) or
            not isinstance(worker_fingerprint,str) or not _H64.fullmatch(worker_fingerprint) or
            not isinstance(owner_binding,str) or not _H64.fullmatch(owner_binding) or kind not in _LIMITS or
            type(issued_at) is not int or issued_at<0 or not isinstance(key,bytes) or len(key)!=32):
        raise ValueError('invalid_input_binding')
    message='\n'.join(('gpu-control/runpod-owner-input/v1',run_id,worker_fingerprint,owner_binding,kind,str(issued_at)))
    return {'run_id':run_id,'worker_fingerprint':worker_fingerprint,'owner_binding_sha256':owner_binding,
            'kind':kind,'issued_at':issued_at,'signature':hmac.new(key,message.encode('ascii'),hashlib.sha256).hexdigest()}


class OwnerInputTransport:
    def __init__(self,worker_fingerprint,key):
        if not isinstance(worker_fingerprint,str) or not _H64.fullmatch(worker_fingerprint) or not isinstance(key,bytes) or len(key)!=32:
            raise ValueError('invalid_input_credential')
        self._fingerprint,self._key,self._attempted=worker_fingerprint,bytearray(key),set()

    def close(self):
        self._key[:]=bytes(len(self._key))

    async def __call__(self,run_id,owner_binding,kind,destination,*,deadline):
        if not isinstance(deadline,(int,float)) or isinstance(deadline,bool) or deadline<=time.monotonic():
            return False
        if kind in self._attempted:
            return False
        envelope=input_envelope(run_id,self._fingerprint,owner_binding,kind,int(time.time()),bytes(self._key))
        self._attempted.add(kind)
        return await self._receive_once(envelope,destination,deadline)

    @staticmethod
    async def _receive_once(envelope,destination,deadline):
        remaining_time=deadline-time.monotonic()
        if remaining_time<=0: return False
        try:
            import aiohttp
            # Bound DNS, connect, response headers and streaming together;
            # cancellation closes sockets instead of leaving a blocked thread.
            async with asyncio.timeout(remaining_time):
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=remaining_time),trust_env=False) as session:
                    async with session.post('https://'+_HOST+_PATH,json=envelope,allow_redirects=False) as response:
                        # A streaming proxy can omit Content-Length. Bound the actual
                        # stream even then, and verify the digest before extraction.
                        raw_size=response.headers.get('Content-Length')
                        checksum=response.headers.get('X-Gpu-Control-Sha256','')
                        limit=_LIMITS[envelope['kind']]
                        if response.status!=200 or not _H64.fullmatch(checksum):
                            return False
                        if raw_size is not None:
                            if (not raw_size.isascii() or not raw_size.isdigit() or
                                    not 1<=int(raw_size)<=limit):
                                return False
                            limit=int(raw_size)
                        received=0
                        digest=hashlib.sha256()
                        while True:
                            if time.monotonic()>=deadline: return False
                            chunk=await response.content.read(min(1024*1024,limit-received+1))
                            if not chunk: break
                            received+=len(chunk)
                            if received>limit: return False
                            digest.update(chunk)
                            destination.write(chunk)
                        return (received>0 and (raw_size is None or received==limit) and
                                time.monotonic()<deadline and digest.hexdigest()==checksum)
        except Exception:
            return False
