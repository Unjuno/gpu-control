"""Evaluate verified inputs only inside a separately isolated provider worker.

This helper does not establish isolation, GPU use, free quota or cleanup. The
caller must authenticate and bind the owner and supply an actual isolated
worker, private quota-limited scratch and an independently enforced deadline.
Never invoke it in a credential-bearing Space process.
"""
import os
import hashlib
import re
import tempfile
import time
from pathlib import Path

from owner_hf_input import verified_owner_hf_input
from owner_kaggle_input import run_mounted_owner_source
from owner_source_bundle import check_deadline
from owner_hf_output_verify import encode_owner_hf_report, verify_owner_hf_output
from owner_hf_plan_binding import validate_owner_hf_plan_binding
from custom_training_plan import validate_custom_command


def validate_owner_hf_evaluation(descriptor, plan, *, work_root, output_dir):
    if (not isinstance(plan, dict) or plan.get('provider') != 'huggingface_space' or
            plan.get('execution_kind') != 'owner_selected_python' or plan.get('paid_fallback_allowed') is not False or
            type(plan.get('provider_max_cost_microusd')) is not int or plan['provider_max_cost_microusd'] != 0 or
            type(plan.get('runtime_seconds')) is not int or not 1 <= plan['runtime_seconds'] <= 60 or
            not isinstance(plan.get('manifest'), dict) or plan['manifest'].get('task') != 'evaluate' or
            not isinstance(plan.get('command'), list) or not isinstance(plan.get('manifest'),dict) or
            not isinstance(descriptor, dict) or descriptor.get('run_id') != plan.get('run_id') or
            descriptor.get('commit') != plan.get('commit') or descriptor.get('manifest_sha256') != plan.get('manifest_sha256') or
            descriptor.get('lock_sha256') != plan.get('lock_sha256') or
            not isinstance(plan.get('run_id'), str) or re.fullmatch(r'[a-f0-9]{32}',plan['run_id']) is None):
        raise ValueError('invalid_hf_evaluation_plan')
    validate_custom_command(plan['command'],allow_arguments=True)
    if plan['command'][2:] != plan['manifest'].get('arguments', []):
        raise ValueError('invalid_hf_evaluation_plan')
    reference = plan.get('checkpoint_source')
    if reference is not None and (not isinstance(reference,dict) or set(reference) != {
            'run_id','provider','plan_fingerprint','source_commit','size_bytes','sha256'} or
            reference.get('provider') not in {'modal','kaggle'} or
            not isinstance(reference.get('run_id'),str) or re.fullmatch(r'[a-f0-9]{32}',reference['run_id']) is None or
            not isinstance(reference.get('plan_fingerprint'),str) or re.fullmatch(r'[a-f0-9]{64}',reference['plan_fingerprint']) is None or
            not isinstance(reference.get('source_commit'),str) or re.fullmatch(r'[a-f0-9]{40}',reference['source_commit']) is None):
        raise ValueError('invalid_hf_checkpoint_binding')
    expected = None if reference is None else {'size_bytes':reference.get('size_bytes'), 'sha256':reference.get('sha256')}
    if descriptor.get('checkpoint') != expected:
        raise ValueError('invalid_hf_checkpoint_binding')
    root = Path(work_root).resolve(strict=True)
    requested_output = Path(output_dir)
    # Exclusively create a private run directory; never reuse prior output.
    # The isolated caller owns work_root exclusively for the whole run.
    if (not root.is_dir() or not requested_output.is_absolute() or
            requested_output.name in {'', '.', '..'} or requested_output.parent.resolve(strict=True) != root):
        raise ValueError('invalid_hf_work_root')
    return root, requested_output


def run_verified_owner_hf_evaluation(stream, descriptor, plan, *, work_root, output_dir):
    root, requested_output = validate_owner_hf_evaluation(descriptor, plan, work_root=work_root, output_dir=output_dir)
    reference = plan.get('checkpoint_source')
    deadline = time.monotonic() + plan['runtime_seconds']
    with verified_owner_hf_input(stream, descriptor, temporary_parent=root, deadline=deadline) as verified:
        # Invalid inputs must not consume the run's unique output directory.
        check_deadline(deadline)
        try:
            requested_output.mkdir(mode=0o700, exist_ok=False)
        except OSError as exc:
            raise ValueError('invalid_hf_work_root') from exc
        output = requested_output.resolve(strict=True)
        dispatched = False
        try:
            with tempfile.TemporaryDirectory(prefix='gpu-control-hf-stage-', dir=root) as temporary:
                stage = Path(temporary)
                for item in verified.iterdir():
                    check_deadline(deadline)
                    if item.name != 'checkpoint.pt':
                        os.link(item, stage / item.name, follow_symlinks=False)
                remaining = int(deadline - time.monotonic())
                if remaining < 1:
                    raise TimeoutError('owner_source_runtime_expired')
                # Once the runner is called, preserve output even on an
                # ambiguous failure; it may contain a partial checkpoint.
                dispatched = True
                return run_mounted_owner_source(stage, descriptor['source_sha256'], plan['command'][1],
                    manifest_sha256=plan['manifest_sha256'], lock_sha256=plan['lock_sha256'],
                    wheelhouse_sha256=descriptor['wheelhouse_sha256'], work_root=root, checkpoint_dir=output,
                    runtime_seconds=remaining, allow_evaluation_without_checkpoint=True,
                    **({'input_checkpoint':verified / 'checkpoint.pt'} if reference is not None else {}))
        finally:
            if not dispatched:
                try:
                    output.rmdir()  # Never delete nonempty or ambiguous output.
                except OSError:
                    pass


def run_owner_hf_evaluation_with_receipt(stream, descriptor, plan, *, owner, plan_fingerprint, saved_plan_json, work_root, output_dir):
    """Return a bounded identity-bound result after local file verification.

    The caller must authenticate owner, obtain the saved immutable plan by run
    ID, isolate this worker and protect its output transport.
    This receipt alone is not provider attestation or cleanup evidence.
    """
    validate_owner_hf_plan_binding(owner,plan_fingerprint,saved_plan_json,plan)
    result=run_verified_owner_hf_evaluation(stream,descriptor,plan,work_root=work_root,output_dir=output_dir)
    report=encode_owner_hf_report(result)
    verified=verify_owner_hf_output(output_dir,report,plan=plan)
    return {'owner':owner,'run_id':plan['run_id'],'plan_fingerprint':plan_fingerprint,
            'source_commit':plan['commit'],'report_sha256':hashlib.sha256(report).hexdigest(),
            'result':verified}
