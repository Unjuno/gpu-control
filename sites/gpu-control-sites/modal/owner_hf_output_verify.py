"""Recheck an owner-selected HF evaluation's returned files as untrusted data.

The caller must authenticate the owner, bind the report and bytes to the
saved run and provider execution, and provide a private bounded directory
with no concurrent writer. This helper proves neither GPU usage, provider
cleanup nor the safety of deserializing checkpoint files.
"""
import re
import hashlib
import json
import stat
from pathlib import Path

from custom_training_job import artifacts_manifest, checkpoint_manifest, metrics_manifest
from custom_training_plan import validate_output_paths
from owner_kaggle_output_verify import parse_owner_kaggle_report, verify_owner_kaggle_report


def encode_owner_hf_report(result):
    """Make the bounded transport report without asserting GPU evidence."""
    fields={'state','exit_code','output','output_truncated','gpu_activity_seen','checkpoint','metrics','artifacts'}
    if not isinstance(result,dict) or set(result) not in (fields,fields | {'failure_code'}):
        raise ValueError('invalid_hf_output')
    try:
        raw=json.dumps({**result,'gpu_usage_evidence':'unverified'},ensure_ascii=False,
                       allow_nan=False,separators=(',',':')).encode('utf-8')
    except (TypeError,ValueError,UnicodeError) as exc:
        raise ValueError('invalid_hf_output') from exc
    if len(raw)>65536:
        raise ValueError('invalid_hf_output')
    parse_owner_kaggle_report(raw)
    return raw


def verify_owner_hf_output(output_dir, report_bytes, *, plan):
    if (not isinstance(plan,dict) or plan.get('provider') != 'huggingface_space' or
            plan.get('execution_kind') != 'owner_selected_python' or plan.get('paid_fallback_allowed') is not False or
            type(plan.get('provider_max_cost_microusd')) is not int or plan['provider_max_cost_microusd'] != 0 or
            not isinstance(plan.get('run_id'),str) or re.fullmatch(r'[a-f0-9]{32}',plan['run_id']) is None or
            not isinstance(plan.get('manifest'),dict) or plan['manifest'].get('task') != 'evaluate' or
            not isinstance(report_bytes,bytes) or not 1 <= len(report_bytes) <= 65536):
        raise ValueError('invalid_hf_output')
    artifact_paths=validate_output_paths(plan['manifest'].get('outputs'),require_checkpoint=False)
    root=Path(output_dir)
    try:
        if not stat.S_ISDIR(root.lstat().st_mode):
            raise ValueError('invalid_hf_output')
        report=parse_owner_kaggle_report(report_bytes)
        checkpoint=checkpoint_manifest(root) if report['checkpoint'] is not None else None
        metrics=metrics_manifest(root) if report['metrics'] is not None else None
        artifacts=artifacts_manifest(root,artifact_paths) if report['artifacts'] else []
        result=verify_owner_kaggle_report(report,artifact_paths=artifact_paths,
            checkpoint=checkpoint,metrics=metrics,artifacts=artifacts,require_checkpoint=False)
    except OSError as exc:
        raise ValueError('invalid_hf_output') from exc
    return {**result,'cleanup':'unknown'}


def record_owner_hf_output(store, owner, arguments, output_dir, report_bytes, *, trusted_tensor_observation=None):
    """Only the trusted receiver gets journal access. Recompute file hashes before saving."""
    from owner_hf_plan_binding import _hf_receipt_key, save_verified_hf_receipt
    _hf_receipt_key(owner, arguments)
    plan = arguments['approved_plan']
    verified = verify_owner_hf_output(output_dir, report_bytes, plan=plan)
    receipt = {'owner': owner, 'run_id': plan['run_id'], 'plan_fingerprint': arguments['plan_fingerprint'],
               'source_commit': plan['commit'], 'report_sha256': hashlib.sha256(report_bytes).hexdigest(),
               'result': verified}
    # Only accept this field from a separate authenticated parent channel.
    # Never derive it from a repository report, artifact or metric.
    if trusted_tensor_observation is not None:
        receipt['tensor_observation'] = trusted_tensor_observation
    save_verified_hf_receipt(store, owner, arguments, receipt)
    return receipt


def receive_owner_hf_evaluation(store, owner, arguments, *, claim_key, evaluate_once, output_dir):
    """Internal trusted adapter only. No transport, credentials or MCP admission here.

    The caller must verify live quota and isolation. Only a fresh signed
    Sites grant permits a dispatch. The claim key never enters the evaluator.
    evaluate_once must be a non-retrying authenticated parent transport with a
    private output directory. A timeout never releases the grant.
    """
    import time
    from owner_hf_plan_binding import claim_hf_execution_once, read_owner_hf_receipt
    previous = read_owner_hf_receipt(store, owner, arguments)
    if 'result' in previous:
        return previous
    plan = arguments['approved_plan']
    revision = plan.get('expected_space_revision')
    if (not isinstance(revision, str) or not re.fullmatch('[a-f0-9]{40}', revision)
            or plan.get('accelerator') != 'ZeroGPU' or type(plan.get('gpu_count')) is not int
            or plan['gpu_count'] != 1 or type(plan.get('max_cost_microusd')) is not int
            or plan['max_cost_microusd'] != 0 or type(plan.get('runtime_seconds')) is not int
            or not 1 <= plan['runtime_seconds'] <= 60):
        raise ValueError('invalid_tensor_target')
    if not claim_hf_execution_once(owner, arguments['run_id'], arguments['plan_fingerprint'], revision,
                                   key=claim_key, now=int(time.time())):
        return read_owner_hf_receipt(store, owner, arguments)
    report, observation = evaluate_once(owner=owner, plan=plan, saved_plan_json=arguments['saved_plan_json'],
                                        plan_fingerprint=arguments['plan_fingerprint'], space_revision=revision,
                                        output_dir=output_dir)
    if observation is None:
        raise ValueError('missing_hf_parent_observation')
    record_owner_hf_output(store, owner, arguments, output_dir, report,
                           trusted_tensor_observation=observation)
    return read_owner_hf_receipt(store, owner, arguments)
