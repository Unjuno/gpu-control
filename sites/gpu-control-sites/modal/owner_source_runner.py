"""Execute a verified source snapshot inside a caller-provided isolation boundary.

Not a sandbox: the caller must isolate the workload from credentials, other
runs and network, and must supply a trusted Python runtime and bounded plan.
"""
import re
import tempfile
import time
from pathlib import Path

from custom_training_process import run_command
from owner_source_bundle import extract_owner_source_bundle
from custom_training_plan import validate_custom_command


def run_owner_source(archive, expected_sha256, entrypoint, runtime_python, *, work_root, checkpoint_dir,
                     runtime_seconds, deadline=None, input_checkpoint=None, arguments=None, pythonpath=None,
                     entrypoint_module=None, provider_gpu_env=None):
    if type(runtime_seconds) is not int or not 1 <= runtime_seconds <= 3600:
        raise ValueError('invalid_runtime')
    own_deadline = time.monotonic() + runtime_seconds
    deadline = own_deadline if deadline is None else min(deadline, own_deadline)
    if (not isinstance(entrypoint, str) or len(entrypoint) > 240 or not entrypoint.endswith('.py') or
            any(re.fullmatch(r'[A-Za-z0-9_.-]+', part) is None or part in {'.', '..'}
                for part in entrypoint.split('/'))):
        raise ValueError('invalid_entrypoint')
    args = [] if arguments is None else arguments
    validate_custom_command(['python', entrypoint, *args] if isinstance(args,list) else None, allow_arguments=True)
    if entrypoint_module is not None and (not isinstance(entrypoint_module, str) or len(entrypoint_module) > 240 or
            re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*', entrypoint_module) is None):
        raise ValueError('invalid_entrypoint_module')
    if pythonpath is not None and (not isinstance(pythonpath,list) or not 1 <= len(pythonpath) <= 4 or
            any(not isinstance(path,str) or len(path)>240 or path != '.' and any(
                not part or part in {'.','..'} or re.fullmatch(r'[A-Za-z0-9_.-]+',part) is None
                for part in path.split('/')) for path in pythonpath) or len(set(pythonpath)) != len(pythonpath)):
        raise ValueError('invalid_pythonpath')
    root = Path(work_root).resolve(strict=True)
    checkpoint = Path(checkpoint_dir).resolve(strict=True)
    # Preserve venv/bin/python: resolving its symlink would select system
    # Python and bypass the isolated, hash-locked environment.
    python = Path(runtime_python)
    if not python.is_absolute() or not root.is_dir() or not checkpoint.is_dir() or not python.is_file():
        raise ValueError('invalid_runtime')
    if input_checkpoint is not None:
        candidate = Path(input_checkpoint)
        try:
            if not candidate.is_absolute() or not candidate.resolve(strict=True).is_relative_to(root):
                raise ValueError('invalid_input_checkpoint')
        except OSError as exc:
            raise ValueError('invalid_input_checkpoint') from exc
    with tempfile.TemporaryDirectory(prefix='gpu-control-owner-', dir=root) as temporary:
        source = Path(temporary) / 'source'
        extract_owner_source_bundle(archive, expected_sha256, source, deadline=deadline)
        target = source.joinpath(*entrypoint.split('/'))
        if not target.is_file() or not target.resolve(strict=True).is_relative_to(source):
            raise ValueError('invalid_entrypoint')
        if checkpoint == source or checkpoint.is_relative_to(source) or source.is_relative_to(checkpoint):
            raise ValueError('invalid_checkpoint_directory')
        remaining = int(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError('owner_source_runtime_expired')
        resolved_args = []
        for arg in args:
            if arg == '{output_dir}':
                resolved_args.append(str(checkpoint))
            elif arg == '{input_checkpoint}':
                if input_checkpoint is None:
                    raise ValueError('invalid_input_checkpoint')
                resolved_args.append(str(Path(input_checkpoint).resolve(strict=True)))
            else:
                resolved_args.append(arg)
        paths = None
        if pythonpath is not None:
            paths=[]
            for relative in pythonpath:
                candidate=source if relative=='.' else source.joinpath(*relative.split('/'))
                if candidate.is_symlink() or not candidate.is_dir() or not candidate.resolve(strict=True).is_relative_to(source):
                    raise ValueError('invalid_pythonpath')
                paths.append(str(candidate.resolve(strict=True)))
        command = [str(python), str(target), *resolved_args]
        if entrypoint_module is not None:
            relative_module = Path(*entrypoint_module.split('.'))
            roots = [source] + [Path(path) for path in (paths or []) if Path(path) != source]
            matches = [base / relative_module.with_suffix('.py') for base in roots]
            # Do not allow a package or different source root to shadow the
            # entrypoint the owner inspected and pinned in the plan.
            for index, (base, match) in enumerate(zip(roots, matches)):
                package = base / relative_module / '__init__.py'
                if package.exists() or match.exists():
                    if package.exists() or match.resolve(strict=True) != target.resolve(strict=True):
                        raise ValueError('invalid_entrypoint_module')
                    first = entrypoint_module.split('.')[0]
                    if any((prior / first).exists() or (prior / f'{first}.py').exists() for prior in roots[:index]):
                        raise ValueError('invalid_entrypoint_module')
                    parts = entrypoint_module.split('.')[:-1]
                    if any((base.joinpath(*parts[:i]).with_suffix('.py')).exists() for i in range(1, len(parts) + 1)):
                        raise ValueError('invalid_entrypoint_module')
                    break
            else:
                raise ValueError('invalid_entrypoint_module')
            command = [str(python), '-m', entrypoint_module, *resolved_args]
        return run_command(command, source, remaining,
                           checkpoint_dir=checkpoint, output_limit=8192,
                           **({'provider_gpu_env':provider_gpu_env} if provider_gpu_env is not None else {}),
                           **({'source_pythonpath':paths} if paths is not None else {}),
                           **({'input_checkpoint':input_checkpoint} if input_checkpoint is not None else {}))
