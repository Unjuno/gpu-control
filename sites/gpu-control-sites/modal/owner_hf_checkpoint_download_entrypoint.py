"""Fixed private Hub checkpoint reader. It never executes repository code."""
import hashlib
import json
import os
import re
import resource
import sys
from urllib.parse import urljoin, urlsplit


def _storage_host(url):
    try:
        parsed=urlsplit(url)
        host=parsed.hostname
        return (parsed.scheme=='https' and isinstance(host,str) and
            (host=='huggingface.co' or host.endswith('.huggingface.co') or host=='hf.co' or host.endswith('.hf.co')) and
            parsed.port in (None,443) and not parsed.username and not parsed.password and not parsed.fragment and
            len(url)<=16384)
    except (ValueError,TypeError):
        return False


def _download_exact(metadata, ref, token):
    """Write only declared bytes; never forward Hub credentials to a CDN."""
    import requests
    if (metadata.commit_hash!=ref['revision'] or type(metadata.size) is not int or metadata.size!=ref['size_bytes'] or
            not isinstance(metadata.location,str) or not _storage_host(metadata.location)):
        raise ValueError('invalid_checkpoint_metadata')
    session=requests.Session()
    session.trust_env=False
    session.auth=None
    session.headers.clear()
    session.cookies.clear()
    url=metadata.location
    headers={'Accept-Encoding':'identity'}
    if urlsplit(url).hostname=='huggingface.co':
        headers['Authorization']='Bearer '+token
    digest=hashlib.sha256(); size=0
    try:
        for _ in range(4):
            response=session.get(url,headers=headers,stream=True,allow_redirects=False,timeout=(5,15))
            try:
                if response.status_code in (301,302,303,307,308):
                    next_url=urljoin(url,response.headers.get('Location',''))
                    if not _storage_host(next_url) or next_url==url:
                        raise ValueError('invalid_checkpoint_redirect')
                    if urlsplit(next_url).hostname!=urlsplit(url).hostname:
                        headers.pop('Authorization',None)
                    url=next_url
                    continue
                length=response.headers.get('Content-Length')
                encoding=response.headers.get('Content-Encoding','identity')
                if (response.status_code!=200 or not isinstance(encoding,str) or encoding.lower()!='identity' or
                        length is not None and (not isinstance(length,str) or not length.isascii() or
                            not length.isdecimal() or int(length)!=ref['size_bytes'])):
                    raise ValueError('invalid_checkpoint_response')
                with open('checkpoint.pt','xb') as target:
                    for chunk in response.iter_content(chunk_size=1024*1024):
                        if not isinstance(chunk,bytes) or size+len(chunk)>ref['size_bytes']:
                            raise ValueError('invalid_checkpoint')
                        size+=len(chunk); digest.update(chunk); target.write(chunk)
                if size!=ref['size_bytes'] or digest.hexdigest()!=ref['sha256']:
                    raise ValueError('invalid_checkpoint')
                return
            finally:
                response.close()
        raise ValueError('invalid_checkpoint_redirect')
    finally:
        session.close()


def main():
    raw=sys.stdin.buffer.read(2049)
    if len(raw)>2048:
        raise ValueError('invalid_reference')
    ref=json.loads(raw)
    required={'service','repo_id','repo_type','path_in_repo','revision','sha256','size_bytes','run_id','source_sha','private'}
    token=os.environ.get('HF_ARTIFACT_READ_TOKEN','')
    if (not isinstance(ref,dict) or set(ref)!=required or not token or len(token)>4096 or
            not isinstance(ref['repo_id'],str) or re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',ref['repo_id']) is None or
            not isinstance(ref['run_id'],str) or re.fullmatch(r'[a-f0-9]{32}',ref['run_id']) is None or
            not isinstance(ref['revision'],str) or re.fullmatch(r'[a-f0-9]{40}',ref['revision']) is None or
            not isinstance(ref['source_sha'],str) or re.fullmatch(r'[a-f0-9]{40}',ref['source_sha']) is None or
            not isinstance(ref['sha256'],str) or re.fullmatch(r'[a-f0-9]{64}',ref['sha256']) is None or
            type(ref['size_bytes']) is not int or not 1<=ref['size_bytes']<=1024**3 or
            ref['service']!='huggingface_hub' or ref['repo_type']!='model' or ref['private'] is not True or
            ref['path_in_repo']!=f"runs/{ref['run_id']}/checkpoint.pt"):
        raise ValueError('invalid_reference')
    # Per-file limit is an additional guard, not a total scratch quota.
    limit=max(ref['size_bytes'],1024*1024)
    resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
    from huggingface_hub import HfApi, hf_hub_url, get_hf_file_metadata
    api=HfApi(token=token)
    def private_revision():
        info=api.repo_info(repo_id=ref['repo_id'],repo_type='model',revision=ref['revision'],token=token)
        if getattr(info,'private',None) is not True or getattr(info,'sha',None)!=ref['revision']:
            raise ValueError('private_revision_unverified')
    private_revision()
    url=hf_hub_url(repo_id=ref['repo_id'],filename=ref['path_in_repo'],repo_type='model',revision=ref['revision'])
    if not _storage_host(url) or urlsplit(url).hostname!='huggingface.co':
        raise ValueError('invalid_checkpoint_url')
    metadata=get_hf_file_metadata(url,token=token,timeout=10,retry_on_errors=False)
    _download_exact(metadata,ref,token)
    private_revision()


if __name__=='__main__':
    try:
        main()
    except BaseException:
        sys.exit(1)
