"""Identity of the fixed HF Python evaluator, independent of the Space commit.

This covers trusted evaluator code, not the host, drivers, or OS image.
"""
import hashlib
from pathlib import Path

FILES = ('app.py', 'space_probe.py', 'child_policy.py', 'runtime_identity.py', 'space_parent.py', 'stage_transport.py', 'tensor_broker.py', 'tensor_client.py',
         'tensor_worker.py', 'verified_evaluation.py')


def runtime_identity():
    digest = hashlib.sha256()
    for name in FILES:
        path = Path(__file__).resolve().with_name(name)
        if path.is_symlink() or not path.is_file():
            raise ValueError('missing_tensor_runtime')
        digest.update(name.encode('ascii') + b'\0' + hashlib.sha256(path.read_bytes()).digest())
    return 'hf-python-sha256:' + digest.hexdigest()


if __name__ == '__main__':
    print(runtime_identity())
