"""Bound one private Hub download in a disposable child process.

The owner-bound caller supplies a private scratch directory with an enforced
total quota, and must dispose its entire worker if process cleanup is unknown.
This module does not grant access or start an evaluation.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

_ENTRYPOINT = Path(__file__).with_name('owner_hf_checkpoint_download_entrypoint.py')


@contextmanager
def bounded_checkpoint_download(reference, *, token, temporary_parent, deadline):
    if (not isinstance(token,str) or not token or token != token.strip() or len(token)>4096 or
            any(c.isspace() for c in token) or not isinstance(reference,dict) or
            type(reference.get('size_bytes')) is not int or not 1 <= reference['size_bytes'] <= 1024**3 or
            not isinstance(reference.get('sha256'),str) or re.fullmatch(r'[a-f0-9]{64}',reference['sha256']) is None or
            not isinstance(deadline,(int,float)) or isinstance(deadline,bool) or
            not time.monotonic() < deadline <= time.monotonic()+3600 or temporary_parent is None or
            Path(temporary_parent).is_symlink() or not Path(temporary_parent).is_dir() or
            sys.platform != 'linux' or
            not all(hasattr(os,n) for n in ('waitid','P_PID','WEXITED','WNOHANG','WNOWAIT'))):
        raise ValueError('invalid_checkpoint_download')
    payload=json.dumps(reference,sort_keys=True,separators=(',',':')).encode('utf-8')
    if len(payload)>2048:
        raise ValueError('invalid_checkpoint_download')
    with tempfile.TemporaryDirectory(prefix='gpu-control-hf-download-',dir=temporary_parent) as temporary:
        env={'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','HOME':temporary,'TMPDIR':temporary,
             'HF_HOME':temporary,'HF_HUB_DISABLE_XET':'1','PYTHONDONTWRITEBYTECODE':'1',
             'HF_ARTIFACT_READ_TOKEN':token}
        process=subprocess.Popen([sys.executable,str(_ENTRYPOINT)],cwd=temporary,env=env,
            stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        reaped=False
        try:
            process.stdin.write(payload)
            process.stdin.close()
            while True:
                observed=os.waitid(os.P_PID,process.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
                expired=time.monotonic()>=deadline
                if observed is not None or expired:
                    try:
                        os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    except OSError:
                        raise RuntimeError('checkpoint_download_cleanup_unconfirmed') from None
                    try:
                        code=process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        raise RuntimeError('checkpoint_download_cleanup_unconfirmed') from None
                    reaped=True
                    if observed is None or expired:
                        raise TimeoutError('checkpoint_read_deadline_exceeded')
                    if code!=0:
                        raise RuntimeError('checkpoint_download_failed')
                    break
                time.sleep(min(.05,max(0,deadline-time.monotonic())))
            path=Path(temporary)/'checkpoint.pt'
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,'rb') as stream:
                import stat
                info=os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size!=reference['size_bytes']:
                    raise RuntimeError('checkpoint_reconciliation_mismatch')
                digest=hashlib.sha256()
                while chunk:=stream.read(1024*1024):
                    if time.monotonic()>=deadline:
                        raise TimeoutError('checkpoint_read_deadline_exceeded')
                    digest.update(chunk)
                if digest.hexdigest()!=reference['sha256']:
                    raise RuntimeError('checkpoint_reconciliation_mismatch')
                stream.seek(0)
                yield stream
        finally:
            if not reaped:
                try:
                    os.killpg(process.pid,signal.SIGKILL)
                except OSError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    raise RuntimeError('checkpoint_download_cleanup_unconfirmed') from None
