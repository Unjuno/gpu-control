"""Fetch staged inputs from the fixed owner-bound control endpoint.

No user-supplied URL, redirects, proxies or automatic retry. The trusted
worker claims the exact run before invoking this transport.
"""
import asyncio
import hashlib
import hmac
import http.client
import json
import re
import ssl
import time

_HOST='gpu-control-sites.unjuno.chatgpt.site'
_PATH='/internal/runpod/owner-input'
_H32=re.compile(r'[a-f0-9]{32}\Z')
_H64=re.compile(r'[a-f0-9]{64}\Z')
_LIMITS={'source':68*1024*1024,'wheelhouse':2*1024**3+1024*1024}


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

    async def __call__(self,run_id,owner_binding,kind,destination):
        if kind in self._attempted:
            return False
        envelope=input_envelope(run_id,self._fingerprint,owner_binding,kind,int(time.time()),bytes(self._key))
        self._attempted.add(kind)
        return await asyncio.to_thread(self._receive_once,envelope,destination)

    @staticmethod
    def _receive_once(envelope,destination):
        connection=http.client.HTTPSConnection(_HOST,timeout=30,context=ssl.create_default_context())
        try:
            body=json.dumps(envelope,sort_keys=True,separators=(',',':')).encode('ascii')
            connection.request('POST',_PATH,body=body,headers={'Content-Type':'application/json'})
            response=connection.getresponse()
            raw_size=response.getheader('Content-Length','')
            checksum=response.getheader('X-Gpu-Control-Sha256','')
            if (response.status!=200 or not raw_size.isascii() or not raw_size.isdigit() or
                    not _H64.fullmatch(checksum) or not 1<=int(raw_size)<=_LIMITS[envelope['kind']]):
                return False
            remaining=int(raw_size);digest=hashlib.sha256()
            while remaining:
                chunk=response.read(min(1024*1024,remaining))
                if not chunk: return False
                remaining-=len(chunk);digest.update(chunk);destination.write(chunk)
            return digest.hexdigest()==checksum
        except (OSError,ValueError,http.client.HTTPException):
            return False
        finally:
            connection.close()
