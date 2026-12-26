"""Single-attempt uploads from trusted staging to the fixed Sites endpoint.

The run key never enters repository code or provider output. An ambiguous
response is not retried: the owner-bound storage reservation may have succeeded.
"""
import base64
import hashlib
import hmac
import json
import re
import ssl
import time
import urllib.error
import urllib.request

from canonical_json import canonical_json_bytes
from custom_training_dependencies import MAX_WHEELHOUSE_BYTES, RUNPOD_LEGACY_WHEELHOUSE

_STAGE_URL='https://gpu-control-sites.unjuno.chatgpt.site/internal/runpod/owner-stage'
_MULTIPART_URL='https://gpu-control-sites.unjuno.chatgpt.site/internal/runpod/owner-stage-multipart'
_PART_BYTES=8*1024*1024
_MULTIPART_THRESHOLD=32*1024*1024
_HEX32=re.compile(r'^[a-f0-9]{32}$')
_HEX64=re.compile(r'^[a-f0-9]{64}$')

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class OwnerRunpodStageTransport:
    def __init__(self,key,worker_plan,worker_fingerprint,*,large_inputs=False):
        if (not isinstance(key,bytes) or len(key)!=32 or not isinstance(worker_plan,dict) or
                not isinstance(worker_fingerprint,str) or _HEX64.fullmatch(worker_fingerprint) is None or
                hashlib.sha256(canonical_json_bytes(worker_plan)).hexdigest()!=worker_fingerprint or
                not isinstance(worker_plan.get('run_id'),str) or _HEX32.fullmatch(worker_plan['run_id']) is None or
                not isinstance(worker_plan.get('owner_binding_sha256'),str) or
                _HEX64.fullmatch(worker_plan['owner_binding_sha256']) is None):
            raise ValueError('invalid_owner_stage_binding')
        self._wheel_limit=MAX_WHEELHOUSE_BYTES if large_inputs is True else RUNPOD_LEGACY_WHEELHOUSE
        self._key=bytearray(key)
        self._plan=worker_plan.copy()
        self._fingerprint=worker_fingerprint
        self._attempted=set()

    def close(self):
        self._key[:]=bytes(len(self._key))

    def upload(self,kind,stream,size_bytes,sha256,*,now=None):
        limit=68*1024*1024 if kind=='source' else self._wheel_limit+1024*1024
        issued=int(time.time()) if now is None else now
        if (kind not in {'source','wheelhouse'} or kind in self._attempted or not callable(getattr(stream,'read',None)) or
                type(size_bytes) is not int or not 1<=size_bytes<=limit or not isinstance(sha256,str) or
                _HEX64.fullmatch(sha256) is None or type(issued) is not int or issued<0 or
                kind=='source' and self._plan.get('source_sha256')!=sha256):
            raise ValueError('invalid_owner_stage_input')
        self._attempted.add(kind)
        if size_bytes>_MULTIPART_THRESHOLD:
            return self._upload_multipart(kind,stream,size_bytes,sha256,fixed_now=now)
        run_id=self._plan['run_id']; owner_binding=self._plan['owner_binding_sha256']
        message='\n'.join(('gpu-control/runpod-owner-stage/v1',run_id,self._fingerprint,owner_binding,
                           kind,str(size_bytes),sha256,str(issued))).encode('ascii')
        body={'run_id':run_id,'worker_fingerprint':self._fingerprint,'owner_binding_sha256':owner_binding,
              'worker_plan':self._plan,'kind':kind,'size_bytes':size_bytes,'sha256':sha256,'issued_at':issued,
              'signature':hmac.new(bytes(self._key),message,hashlib.sha256).hexdigest()}
        encoded=base64.urlsafe_b64encode(canonical_json_bytes(body)).decode('ascii').rstrip('=')
        if len(encoded)>32768:
            raise ValueError('invalid_owner_stage_input')
        request=urllib.request.Request(_STAGE_URL,data=stream,method='POST',headers={
            'Content-Type':'application/octet-stream','Content-Length':str(size_bytes),
            'Accept':'application/json','X-GPU-Control-Stage':encoded})
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect(),
                                           urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        try:
            with opener.open(request,timeout=30) as response:
                if response.status!=200: return False
                raw=response.read(1025)
                if len(raw)>1024: return False
                value=json.loads(raw)
                return (isinstance(value,dict) and set(value)=={'accepted','kind','sha256','size_bytes'} and
                        value['accepted'] is True and value['kind']==kind and value['sha256']==sha256 and
                        type(value['size_bytes']) is int and value['size_bytes']==size_bytes)
        except (OSError,ValueError,urllib.error.URLError):
            return False

    def _upload_multipart(self,kind,stream,size_bytes,sha256,*,fixed_now=None):
        """Send bounded, signed parts once each; never recreate on ambiguity."""
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect(),
                                           urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        run_id=self._plan['run_id'];owner_binding=self._plan['owner_binding_sha256']
        def send(action,number=0,part=b''):
            issued=int(time.time()) if fixed_now is None else fixed_now
            part_hash=hashlib.sha256(part).hexdigest() if part else ''
            message='\n'.join(('gpu-control/runpod-owner-multipart/v1',action,run_id,self._fingerprint,
                owner_binding,kind,str(size_bytes),sha256,str(number),str(len(part)),part_hash,str(issued))).encode('ascii')
            metadata={'action':action,'run_id':run_id,'worker_fingerprint':self._fingerprint,
                'owner_binding_sha256':owner_binding,'worker_plan':self._plan,'kind':kind,'size_bytes':size_bytes,
                'sha256':sha256,'part_number':number,'part_size':len(part),'part_sha256':part_hash,'issued_at':issued,
                'signature':hmac.new(bytes(self._key),message,hashlib.sha256).hexdigest()}
            encoded=base64.urlsafe_b64encode(canonical_json_bytes(metadata)).decode('ascii').rstrip('=')
            if len(encoded)>32768: return None
            request=urllib.request.Request(_MULTIPART_URL,data=part,method='POST',headers={
                'Content-Type':'application/octet-stream','Content-Length':str(len(part)),
                'Accept':'application/json','X-GPU-Control-Stage':encoded})
            with opener.open(request,timeout=30) as response:
                if response.status!=200: return None
                raw=response.read(1025)
                if len(raw)>1024: return None
                return json.loads(raw)
        try:
            count=(size_bytes+_PART_BYTES-1)//_PART_BYTES
            if send('begin')!={'accepted':True,'state':'uploading','part_count':count}: return False
            digest=hashlib.sha256();remaining=size_bytes
            for number in range(1,count+1):
                expected=min(_PART_BYTES,remaining);part=stream.read(expected)
                if not isinstance(part,bytes) or len(part)!=expected: return False
                digest.update(part);remaining-=len(part)
                if send('part',number,part)!={'accepted':True,'state':'ready','part_number':number}: return False
            if remaining or digest.hexdigest()!=sha256: return False
            return send('complete')=={'accepted':True,'state':'ready','kind':kind,'sha256':sha256,'size_bytes':size_bytes}
        except (OSError,ValueError,TypeError,urllib.error.URLError):
            return False
