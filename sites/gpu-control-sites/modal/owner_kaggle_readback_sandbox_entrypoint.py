"""Fixed, credential-isolated readback entrypoint for a memory-bounded Sandbox.

Only a trusted caller may supply the environment. No provider or repository data
is interpreted as code. The caller must enforce the Sandbox memory and timeout
limits and confirm that it stopped before accepting the result.
"""
import json
import os

from owner_kaggle_chunk_readback import PAGE_BYTES
from owner_kaggle_readback_runner import readback_owner_kaggle

_ALLOWED = {'operation', 'owner', 'run_id', 'version', 'source_sha256', 'wheelhouse_sha256',
            'runner_sha256', 'accelerator', 'artifact_paths', 'descriptor', 'offset', 'max_bytes',
            'timeout_seconds', 'require_checkpoint'}


def main():
    try:
        raw = os.environ.get('GPU_CONTROL_READBACK_OPTIONS', '')
        if not 1 <= len(raw.encode('utf-8')) <= 16384:
            raise ValueError('invalid_options')
        options = json.loads(raw)
        if not isinstance(options, dict) or not set(options) <= _ALLOWED:
            raise ValueError('invalid_options')
        result = readback_owner_kaggle(**options, trusted_root='/dev/shm')
        output = json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False)
        if len(output.encode('utf-8')) > 4 * ((PAGE_BYTES + 2) // 3) + 8192:
            raise ValueError('output_too_large')
        print(output, flush=True)
    except Exception:
        print('{"state":"error","reason":"PROVIDER_READBACK_FAILED"}', flush=True)


if __name__ == '__main__':
    main()
