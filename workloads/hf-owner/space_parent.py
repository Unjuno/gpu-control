"""Private Space entry. The host verifies quota, isolation and staging provenance."""
import spaces

from owner_hf_output_verify import receive_owner_hf_evaluation
from owner_hf_plan_binding import read_owner_hf_receipt
from owner_source_bundle import check_deadline
import verified_evaluation as evaluator


def _duration(source, output, entry, arguments, deadline, seconds):
    if type(seconds) is not int or not 1 <= seconds <= 60:
        raise ValueError('invalid_tensor_duration')
    check_deadline(deadline)
    return seconds


@spaces.GPU(duration=_duration)
def _compute(source, output, entry, arguments, deadline, seconds):
    # The queue may have consumed the remaining wall time.
    check_deadline(deadline)
    # The CUDA worker can have different kernel settings from the HTTP
    # process. Exercise the real child restrictions here before model code.
    from space_probe import probe_child_policy
    if probe_child_policy()['state'] != 'fixture_passed':
        raise RuntimeError('gpu_child_policy_unavailable')
    check_deadline(deadline)
    return evaluator.evaluate(source, output, entry, arguments, deadline=deadline)


def receive_staged(store, owner, request, *, claim_key, observed_revision,
                   stream, descriptor, work_root, output_dir):
    """Internal calls only. Never expose staging paths or keys as Gradio inputs."""
    previous = read_owner_hf_receipt(store, owner, request)
    if 'result' in previous:
        return previous
    _, output = evaluator.validate_target(
        descriptor, request['approved_plan'], owner=owner,
        saved_plan_json=request['saved_plan_json'], plan_fingerprint=request['plan_fingerprint'],
        space_revision=observed_revision, work_root=work_root, output_dir=output_dir)
    if output.exists() or output.is_symlink():
        # An interrupted attempt may have left uncommitted files.
        return previous

    def dispatch(**bound):
        return evaluator.evaluate_verified_input(
            stream, descriptor, work_root=work_root, schedule=_compute, **bound)

    return receive_owner_hf_evaluation(store, owner, request, claim_key=claim_key,
                                       evaluate_once=dispatch, output_dir=output_dir)
