"""Authenticated, bounded stop polling for the worker's exact owner run."""
import asyncio
import hashlib
import hmac
import json
import re
import time

_HOST='gpu-control-sites.unjuno.chatgpt.site'
_PATH='/internal/runpod/owner-control'
_H32=re.compile(r'[a-f0-9]{32}\Z')
_H64=re.compile(r'[a-f0-9]{64}\Z')


class OwnerControlTransport:
    def __init__(self,fingerprint,key):
        if not isinstance(fingerprint,str) or not _H64.fullmatch(fingerprint) or not isinstance(key,bytes) or len(key)!=32:
            raise ValueError('invalid_control_credential')
        self._fingerprint,self._key=fingerprint,bytearray(key)

    def close(self): self._key[:]=bytes(len(self._key))

    async def __call__(self,run_id,owner_binding):
        if (not isinstance(run_id,str) or not _H32.fullmatch(run_id) or not isinstance(owner_binding,str) or
                not _H64.fullmatch(owner_binding)):
            return None
        issued=int(time.time())
        message='\n'.join(('gpu-control/runpod-owner-control/v1',run_id,self._fingerprint,owner_binding,str(issued)))
        body={'run_id':run_id,'worker_fingerprint':self._fingerprint,'owner_binding_sha256':owner_binding,
              'issued_at':issued,'signature':hmac.new(bytes(self._key),message.encode('ascii'),hashlib.sha256).hexdigest()}
        return await self._poll(body)

    @staticmethod
    async def _poll(body):
        try:
            import aiohttp
            # Total timeout includes DNS, connection, headers and slow bodies;
            # cancellation closes the request rather than leaving a thread.
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5),trust_env=False) as session:
                async with session.post('https://'+_HOST+_PATH,json=body,allow_redirects=False) as response:
                    if response.status!=200: return None
                    raw=await response.content.read(257)
                    if len(raw)>256: return None
                    value=json.loads(raw)
                    if not isinstance(value,dict) or set(value)!={'stop'} or type(value['stop']) is not bool: return None
                    return value['stop']
        except Exception: return None
