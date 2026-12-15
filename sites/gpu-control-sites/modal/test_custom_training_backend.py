from types import SimpleNamespace
import base64
import hashlib
import json

import pytest

from custom_training_backend import CustomTrainingBackend
from custom_training_dependencies import MAX_WHEELHOUSE_BYTES


class Volume:
    def with_mount_options(self, **options):
        return options


def test_stage_binding_obeys_the_same_wheelhouse_size_limit():
    plan = {"commit": "a" * 40, "manifest_sha256": "b" * 64, "lock_sha256": "c" * 64,
            "dependencies_lock": "requirements.lock", "command": ["python", "train.py"]}
    staged = {"commit": plan["commit"], "manifest_sha256": plan["manifest_sha256"],
              "lock_sha256": plan["lock_sha256"], "dependencies_lock": plan["dependencies_lock"],
              "entrypoint": "train.py", "wheelhouse_sha256": "d" * 64,
              "wheelhouse_packages": 2, "wheelhouse_bytes": MAX_WHEELHOUSE_BYTES}
    assert CustomTrainingBackend._valid_stage_binding(staged, plan)
    assert not CustomTrainingBackend._valid_stage_binding({**staged, "wheelhouse_bytes": MAX_WHEELHOUSE_BYTES + 1}, plan)


@pytest.mark.parametrize('failure_code', ['TRAINING_RUNTIME_LIMIT', 'TRAINING_OUTPUT_INVALID',
                                        'TRAINING_METRICS_MISSING', 'TRAINING_PROCESS_SIGNALED'])
def test_failed_checkpoint_requires_matching_source_and_a_nonzero_exit(failure_code):
    plan = {"run_id": "a" * 32, "commit": "b" * 40, "manifest_sha256": "c" * 64,
            "lock_sha256": "d" * 64, "gpu": "L4"}
    checkpoint = {"filename": "checkpoint.pt", "sha256": "e" * 64, "size_bytes": 17}
    payload = {"run_id": plan["run_id"], "source_sha": plan["commit"],
        "manifest_sha256": plan["manifest_sha256"], "lock_sha256": plan["lock_sha256"],
        "gpu_profile": "L4", "state": "failed", "failure_code": failure_code,
        "checkpoint": checkpoint}
    backend = CustomTrainingBackend(app=None, image=None, source_volume=None, checkpoint_volume=None,
        create=None, lookup=None, stage=None)
    result = backend._terminal_result(payload, plan, exit_code=1, cancel_requested=False, cleanup="confirmed")
    assert result["state"] == "failed" and result["checkpoint"] == checkpoint
    for invalid_payload, exit_code in [({**payload, "source_sha": "f" * 40}, 1), (payload, 0),
                                       ({**payload, "failure_code": "OTHER"}, 1)]:
        result = backend._terminal_result(invalid_payload, plan, exit_code=exit_code,
            cancel_requested=False, cleanup="confirmed")
        assert result["checkpoint"] is None


def test_stages_before_creation_and_observes_same_sandbox(tmp_path):
    events = []
    gpu_result = {"state": "succeeded", "run_id": "a" * 32, "source_sha": "b" * 40,
              "manifest_sha256": "c" * 64, "lock_sha256": "d" * 64,
              "gpu_profile": "L4", "gpu_used": True, "gpu": {"name": "NVIDIA L4"},
              "checkpoint": {"filename": "checkpoint.pt", "size_bytes": 5, "sha256": "e" * 64},
              "metrics": {"filename": "metrics.json", "size_bytes": 12, "sha256": "f" * 64,
                          "values": {"loss": 0.5}}, "artifacts": []}
    stage_result = {"commit": "b" * 40, "manifest_sha256": "c" * 64,
                    "lock_sha256": "d" * 64, "dependencies_lock": "requirements.lock",
                    "entrypoint": "train.py", "wheelhouse_sha256": "9" * 64,
                    "wheelhouse_packages": 1, "wheelhouse_bytes": 1}
    stage = SimpleNamespace(object_id="sb-stage", poll=lambda: 0,
                            stdout=[json.dumps(stage_result).encode()],
                            terminate=lambda *, wait: events.append(("terminate_stage", wait)))
    sandbox = SimpleNamespace(object_id="sb-gpu", poll=lambda: 0,
                              stdout=[json.dumps(gpu_result).encode()],
                              terminate=lambda *, wait: events.append(("terminate_gpu", wait)))
    sandboxes = {}
    sandbox_options = []
    def create(*args, **kwargs):
        events.append(("create", kwargs["name"]))
        value = stage if "-stage-" in kwargs["name"] else sandbox
        if value is sandbox:
            sandbox_options.append(kwargs)
        sandboxes[kwargs["name"]] = value
        return value
    source_root, checkpoint_root = tmp_path / "source", tmp_path / "checkpoint"
    source_root.mkdir()
    checkpoint_root.mkdir()
    def reload_source():
        events.append(("reload_source",))
        run = source_root / ("a" * 32)
        run.mkdir(exist_ok=True)
        (run / ".gpu-control-stage.json").write_text(json.dumps(stage_result))
    def reload_output():
        events.append(("reload_output",))
        run = checkpoint_root / ("a" * 32)
        run.mkdir(exist_ok=True)
        (run / ".gpu-control-run").write_bytes(b"")
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
                                    create=create, lookup=lambda name: sandboxes.get(name), stage=lambda: None,
                                    reload_source=reload_source, reload_output=reload_output,
                                    cleanup_source=lambda _run_id: True,
                                    source_root=str(source_root), checkpoint_root=str(checkpoint_root))
    plan = {"run_id": "a" * 32, "commit": "b" * 40, "repository": "owner/project",
            "command": ["python", "train.py"], "runtime_seconds": 120, "gpu": "L4",
            "manifest": {"python_version": "3.12"},
            "manifest_sha256": "c" * 64, "lock_sha256": "d" * 64,
            "dependencies_lock": "requirements.lock"}
    backend.set_gpu_start_claim(lambda: True)
    handle = "custom-training-" + "a" * 32
    assert backend.start(plan) == handle
    assert [event[0] for event in events] == ["create"]
    observed = backend.inspect(handle, plan)
    assert observed["state"] == "succeeded" and observed["gpu_used"] is True
    assert observed["cleanup"] == "confirmed" and observed["checkpoint"] == gpu_result["checkpoint"]
    assert observed["metrics"] == gpu_result["metrics"]
    assert sandbox_options[0]["env"]["GPU_CONTROL_PYTHON_VERSION"] == "3.12"
    assert [event[0] for event in events] == ["create", "terminate_stage", "reload_source",
                                               "reload_output", "create", "terminate_gpu", "reload_output"]


def test_recovers_terminal_result_from_volume_after_adapter_journal_loss(tmp_path):
    run_id = "a" * 32
    payload = {"state": "succeeded", "run_id": run_id, "source_sha": "b" * 40,
        "manifest_sha256": "c" * 64, "lock_sha256": "d" * 64, "gpu_profile": "L4",
        "gpu_used": True, "gpu": {"name": "NVIDIA L4"},
        "checkpoint": {"filename": "checkpoint.pt", "size_bytes": 5, "sha256": "e" * 64},
        "metrics": {"filename": "metrics.json", "size_bytes": 12, "sha256": "f" * 64,
                    "values": {"loss": 0.5}}, "artifacts": []}
    result_path = tmp_path / run_id / "result.json"
    result_path.parent.mkdir()
    result_path.write_text(json.dumps(payload))
    reloads, lookups, starts, cleanups = [], [], [], []
    def lookup(name):
        lookups.append(name)
        return None
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: starts.append(1), lookup=lookup, stage=lambda: None,
        cleanup_source=lambda value: cleanups.append(value) or True,
        reload_output=lambda: reloads.append("reload"), checkpoint_root=str(tmp_path))
    backend.set_gpu_start_probe(lambda: False)
    plan = {"run_id": run_id, "commit": "b" * 40, "manifest_sha256": "c" * 64,
        "lock_sha256": "d" * 64, "gpu": "L4"}
    handle = f"custom-training-{run_id}"
    assert backend.recover(plan) == handle
    result = backend.inspect(handle, plan)
    assert result["state"] == "succeeded" and result["cleanup"] == "confirmed"
    assert result["gpu_used"] is True and result["checkpoint"] == payload["checkpoint"]
    assert reloads == ["reload", "reload"]
    assert lookups == [handle, f"custom-training-stage-{run_id}", handle, f"custom-training-stage-{run_id}"]
    assert cleanups == [run_id] and starts == []


def test_missing_or_mismatched_volume_result_stays_uncertain(tmp_path):
    run_id = "a" * 32
    result_path = tmp_path / run_id / "result.json"
    result_path.parent.mkdir()
    result_path.write_text(json.dumps({"state": "succeeded", "run_id": run_id, "source_sha": "z" * 40}))
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail("must not allocate"), lookup=lambda _name: None,
        stage=lambda: None, cleanup_source=lambda _run_id: True, checkpoint_root=str(tmp_path))
    plan = {"run_id": run_id, "commit": "b" * 40, "manifest_sha256": "c" * 64,
        "lock_sha256": "d" * 64, "gpu": "L4"}
    assert backend.recover(plan) is None
    assert backend.inspect(f"custom-training-{run_id}", plan)["state"] == "uncertain"


def test_stage_failure_does_not_allocate_gpu():
    stage = SimpleNamespace(object_id="sb-stage", poll=lambda: 1, stdout=[],
                            terminate=lambda *, wait: None)
    sandboxes = {"custom-training-stage-" + "a" * 32: stage}
    def create(*args, **kwargs):
        if "-stage-" in kwargs["name"]:
            return stage
        pytest.fail("allocated GPU before stage success")
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
                                    create=create, lookup=lambda name: sandboxes.get(name), stage=lambda: None,
                                    cleanup_source=lambda _run_id: True, cleanup_checkpoint=lambda _run_id: True,
                                    reload_source=lambda: None)
    plan = {"repository": "owner/project", "commit": "b" * 40, "run_id": "a" * 32,
            "manifest_sha256": "c" * 64, "lock_sha256": "d" * 64, "dependencies_lock": "requirements.lock",
            "command": ["python", "train.py"], "runtime_seconds": 120, "gpu": "L4",
            "manifest": {"python_version": "3.12"}}
    assert backend.start(plan) == "custom-training-" + "a" * 32
    result = backend.inspect("custom-training-" + "a" * 32, plan)
    assert result["state"] == "failed" and result["gpu_used"] is False


def test_valid_source_cannot_start_gpu_until_checkpoint_marker_is_visible(tmp_path):
    run = "a" * 32
    source = tmp_path / "source" / run
    source.mkdir(parents=True)
    checkpoint_root = tmp_path / "checkpoints"
    checkpoint_root.mkdir()
    plan = {"run_id": run, "commit": "b" * 40, "manifest_sha256": "c" * 64,
            "lock_sha256": "d" * 64, "dependencies_lock": "requirements.lock", "command": ["python", "train.py"]}
    marker = {"commit": plan["commit"], "manifest_sha256": plan["manifest_sha256"],
              "lock_sha256": plan["lock_sha256"], "dependencies_lock": plan["dependencies_lock"],
              "entrypoint": "train.py", "wheelhouse_sha256": "e" * 64,
              "wheelhouse_packages": 1, "wheelhouse_bytes": 1}
    (source / ".gpu-control-stage.json").write_text(json.dumps(marker))
    stage = SimpleNamespace(poll=lambda: 0, terminate=lambda *, wait: None)
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail("GPU must not start"), lookup=lambda *_: None,
        stage=lambda: None, source_root=str(source.parent), checkpoint_root=str(checkpoint_root))
    result = backend._start_gpu_from_stage(stage, plan, "custom-training-" + run)
    assert result["state"] == "failed"
    assert result["failure_code"] == "TRAINING_CHECKPOINT_STAGE_MISSING"
    assert result["cleanup"] == "pending"


@pytest.mark.parametrize("stage_exit", [0, 1])
def test_stage_failure_never_confirms_cleanup_when_stop_or_commit_fails(tmp_path, stage_exit):
    events = []
    stops = []
    def terminate(*, wait):
        stops.append(wait)
        if stage_exit == 1 or len(stops) > 1:
            raise RuntimeError("termination failed")
    stage = SimpleNamespace(poll=lambda: stage_exit,
                            terminate=terminate)
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail("GPU must not start"), lookup=lambda *_: None,
        stage=lambda: None, source_root=str(tmp_path),
        cleanup_source=lambda _id: events.append("source") or True,
        cleanup_checkpoint=lambda _id: events.append("checkpoint") or True)
    plan = {"run_id": "a" * 32}
    result = backend._start_gpu_from_stage(stage, plan, "custom-training-" + "a" * 32)
    assert result["cleanup"] == "pending"
    assert events == []


def test_stage_failure_never_confirms_cleanup_when_volume_reload_fails():
    stage = SimpleNamespace(poll=lambda: 1, terminate=lambda *, wait: None)
    def failed_reload():
        raise RuntimeError("reload failed")
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail("GPU must not start"), lookup=lambda *_: None,
        stage=lambda: None, reload_source=failed_reload,
        cleanup_source=lambda _id: pytest.fail("must not delete after failed reload"),
        cleanup_checkpoint=lambda _id: pytest.fail("must not delete after failed reload"))
    result = backend._start_gpu_from_stage(stage, {"run_id": "a" * 32}, "custom-training-" + "a" * 32)
    assert result["state"] == "failed" and result["cleanup"] == "pending"


def test_declared_artifact_chunk_is_owner_run_scoped_and_reports_expected_digest(tmp_path):
    run_id = "a" * 32
    payload = b"metrics-data"
    artifact_path = "artifacts/eval.csv"
    artifact = {"artifact_id": hashlib.sha256(artifact_path.encode()).hexdigest(),
                "path": artifact_path, "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest()}
    path = tmp_path / run_id / "checkpoint" / artifact_path
    path.parent.mkdir(parents=True)
    path.write_bytes(payload)
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: None, lookup=lambda *_: None, stage=lambda: None,
        checkpoint_root=str(tmp_path))
    chunk = backend.artifact(run_id, artifact, 0, 5)
    assert chunk["data"] == "bWV0cmk="
    assert chunk["next_offset"] == 5 and chunk["eof"] is False
    path.write_bytes(b"metric-error")
    changed = backend.artifact(run_id, artifact, 0, 5)
    assert changed["sha256"] == artifact["sha256"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() != changed["sha256"]


def test_reconcile_cancelled_stage_retries_cleanup_only_after_stage_is_absent():
    run_id = "a" * 32
    events = []
    stage = SimpleNamespace(object_id="stage")
    sandboxes = [None, None, None]
    stages = [None, stage, None]
    source_results = iter([False, True])
    backend = CustomTrainingBackend(
        app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail("must not create a sandbox"),
        lookup=lambda name: events.append(("lookup", name)) or
            (sandboxes.pop(0) if name == f"custom-training-{run_id}" else stages.pop(0)), stage=lambda: None,
        reload_source=lambda: events.append(("reload_source",)),
        reload_output=lambda: events.append(("reload_output",)),
        cleanup_source=lambda value: events.append(("cleanup_source", value)) or next(source_results),
        cleanup_checkpoint=lambda value: events.append(("cleanup_checkpoint", value)) or True)
    backend.set_gpu_start_probe(lambda: False)

    assert backend.reconcile_cancelled_stage(run_id) == {"state": "uncertain"}
    assert events == [("lookup", f"custom-training-{run_id}"),
                      ("lookup", f"custom-training-stage-{run_id}"), ("reload_source",),
                      ("reload_output",), ("cleanup_source", run_id),
                      ("cleanup_checkpoint", run_id)]
    assert backend.reconcile_cancelled_stage(run_id) == {"state": "uncertain"}
    assert events[-2:] == [("lookup", f"custom-training-{run_id}"),
                           ("lookup", f"custom-training-stage-{run_id}")]
    assert backend.reconcile_cancelled_stage(run_id) == {
        "state": "cancelled", "cleanup": "confirmed", "gpu_used": False}
    assert events[-6:] == [
        ("lookup", f"custom-training-{run_id}"),
        ("lookup", f"custom-training-stage-{run_id}"),
        ("reload_source",), ("reload_output",), ("cleanup_source", run_id),
        ("cleanup_checkpoint", run_id)]


def test_reconcile_cancelled_stage_refuses_cleanup_while_gpu_sandbox_exists():
    run_id = "b" * 32
    gpu = SimpleNamespace(object_id="gpu")
    events = []
    backend = CustomTrainingBackend(
        app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail("must not create a sandbox"),
        lookup=lambda name: events.append(name) or (gpu if name == f"custom-training-{run_id}" else None),
        stage=lambda: None,
        cleanup_source=lambda *_: pytest.fail("must not delete source while GPU is live"),
        cleanup_checkpoint=lambda *_: pytest.fail("must not delete output while GPU is live"))
    backend.set_gpu_start_probe(lambda: False)
    assert backend.reconcile_cancelled_stage(run_id) == {"state": "uncertain"}
    assert events == [f"custom-training-{run_id}"]


def test_reconcile_cancelled_stage_rejects_invalid_run_id():
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: None, lookup=lambda _name: None, stage=lambda: None)
    with pytest.raises(ValueError, match="invalid_run_id"):
        backend.reconcile_cancelled_stage("../other-run")


def test_cancel_intent_seen_before_gpu_create_stops_staging(tmp_path):
    run = 'a' * 32
    source = tmp_path / 'source' / run
    source.mkdir(parents=True)
    output = tmp_path / 'checkpoint' / run
    output.mkdir(parents=True)
    (output / '.gpu-control-run').write_bytes(b'')
    plan = {'run_id': run, 'commit': 'b' * 40, 'manifest_sha256': 'c' * 64,
            'lock_sha256': 'd' * 64, 'dependencies_lock': 'requirements.lock',
            'command': ['python', 'train.py'], 'runtime_seconds': 120, 'gpu': 'L4',
            'manifest': {'python_version': '3.12'}}
    marker = {'commit': plan['commit'], 'manifest_sha256': plan['manifest_sha256'],
              'lock_sha256': plan['lock_sha256'], 'dependencies_lock': plan['dependencies_lock'],
              'entrypoint': 'train.py', 'wheelhouse_sha256': 'e' * 64,
              'wheelhouse_packages': 1, 'wheelhouse_bytes': 1}
    (source / '.gpu-control-stage.json').write_text(json.dumps(marker))
    stage = SimpleNamespace(poll=lambda: 0, terminate=lambda *, wait: None)
    calls = []
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_a, **_kw: pytest.fail('GPU must not be allocated'), lookup=lambda *_: None,
        stage=lambda: None, source_root=str(source.parent), checkpoint_root=str(output.parent),
        cleanup_source=lambda _: calls.append('source') or True,
        cleanup_checkpoint=lambda _: calls.append('checkpoint') or True)
    backend.set_cancel_probe(lambda: True)
    result = backend._start_gpu_from_stage(stage, plan, 'custom-training-' + run)
    assert result == {'state': 'cancelled', 'gpu_used': False, 'checkpoint': None, 'cleanup': 'confirmed'}
    assert calls == ['source', 'checkpoint']


def test_ambiguous_gpu_creation_is_not_retried_after_a_name_can_be_reused(tmp_path):
    run = 'a' * 32
    source = tmp_path / 'source' / run
    source.mkdir(parents=True)
    output = tmp_path / 'checkpoint' / run
    output.mkdir(parents=True)
    (output / '.gpu-control-run').write_bytes(b'')
    plan = {'run_id': run, 'commit': 'b' * 40, 'manifest_sha256': 'c' * 64,
            'lock_sha256': 'd' * 64, 'dependencies_lock': 'requirements.lock',
            'command': ['python', 'train.py'], 'runtime_seconds': 120, 'gpu': 'L4',
            'manifest': {'python_version': '3.12'}}
    marker = {'commit': plan['commit'], 'manifest_sha256': plan['manifest_sha256'],
              'lock_sha256': plan['lock_sha256'], 'dependencies_lock': plan['dependencies_lock'],
              'entrypoint': 'train.py', 'wheelhouse_sha256': 'e' * 64,
              'wheelhouse_packages': 1, 'wheelhouse_bytes': 1}
    (source / '.gpu-control-stage.json').write_text(json.dumps(marker))
    stage = SimpleNamespace(poll=lambda: 0, terminate=lambda *, wait: None)
    claims, creates = [], []
    def claim():
        if claims:
            return False
        claims.append(True)
        return True
    def create(*_args, **_kwargs):
        creates.append(True)
        raise TimeoutError('provider response lost')
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=create, lookup=lambda *_: None, stage=lambda: None,
        source_root=str(source.parent), checkpoint_root=str(output.parent))
    backend.set_gpu_start_claim(claim)
    with pytest.raises(TimeoutError):
        backend._start_gpu_from_stage(stage, plan, 'custom-training-' + run)
    assert backend._start_gpu_from_stage(stage, plan, 'custom-training-' + run) == {'state': 'uncertain'}
    assert len(creates) == 1


def test_cancel_after_ambiguous_gpu_create_never_confirms_early_cleanup(tmp_path):
    from custom_training_lifecycle import dispatch
    class Store(dict):
        def put(self, key, value, *, skip_if_exists=False):
            if skip_if_exists and key in self:
                return False
            self[key] = value
            return True
    run, fingerprint = 'a' * 32, 'b' * 64
    source = tmp_path / 'source' / run
    source.mkdir(parents=True)
    output = tmp_path / 'checkpoint' / run
    output.mkdir(parents=True)
    (output / '.gpu-control-run').write_bytes(b'')
    plan = {'run_id': run, 'commit': 'c' * 40, 'manifest_sha256': 'd' * 64,
            'lock_sha256': 'e' * 64, 'dependencies_lock': 'requirements.lock',
            'command': ['python', 'train.py'], 'runtime_seconds': 120, 'gpu': 'L4',
            'manifest': {'python_version': '3.12'}}
    marker = {'commit': plan['commit'], 'manifest_sha256': plan['manifest_sha256'],
              'lock_sha256': plan['lock_sha256'], 'dependencies_lock': plan['dependencies_lock'],
              'entrypoint': 'train.py', 'wheelhouse_sha256': 'f' * 64,
              'wheelhouse_packages': 1, 'wheelhouse_bytes': 1}
    (source / '.gpu-control-stage.json').write_text(json.dumps(marker))
    stage = SimpleNamespace(poll=lambda: 0, terminate=lambda *, wait: None)
    cleanups, creates = [], []
    def create(*_args, **_kwargs):
        creates.append(True)
        raise TimeoutError('response lost')
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=create, lookup=lambda name: stage if '-stage-' in name else None,
        stage=lambda: None, source_root=str(source.parent), checkpoint_root=str(output.parent),
        cleanup_source=lambda _: cleanups.append('source') or True,
        cleanup_checkpoint=lambda _: cleanups.append('checkpoint') or True)
    store = Store({f'custom-training:{run}': {'owner': 'owner', 'fingerprint': fingerprint,
        'plan': plan, 'handle': 'custom-training-' + run, 'state': 'staging'}})
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan}
    with pytest.raises(TimeoutError):
        dispatch(store, backend, 'owner', 'status', args, validate=lambda *_: None, admission_enabled=True)
    assert dispatch(store, backend, 'owner', 'cancel', args, validate=lambda *_: None,
                    admission_enabled=True) == {'state': 'cancel_requested'}
    assert len(creates) == 1
    assert cleanups == []
    assert 'terminal' not in store[f'custom-training:{run}']


def test_missing_sandboxes_after_ambiguous_gpu_create_never_delete_source():
    run_id = 'a' * 32
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail('must not start a replacement GPU'),
        lookup=lambda _name: None, stage=lambda: None,
        cleanup_source=lambda _run: pytest.fail('source may still be in use'))
    backend.set_gpu_start_probe(lambda: True)
    assert backend.inspect('custom-training-' + run_id, {'run_id': run_id}) == {
        'state': 'uncertain', 'cleanup': 'unknown'}


def test_checkpoint_can_read_through_trusted_volume_mount_symlink(tmp_path):
    run = 'a' * 32
    data = b'checkpoint'
    volume = tmp_path / 'volume'
    checkpoint = volume / run / 'checkpoint'
    checkpoint.mkdir(parents=True)
    (checkpoint / 'checkpoint.pt').write_bytes(data)
    mount = tmp_path / 'mount'
    mount.symlink_to(volume, target_is_directory=True)
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: None, lookup=lambda *_: None, stage=lambda: None, checkpoint_root=str(mount))
    metadata = {'filename': 'checkpoint.pt', 'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    assert base64.b64decode(backend.checkpoint(run, metadata, 0, len(data))['data']) == data


def test_checkpoint_parent_symlink_cannot_escape_owner_run(tmp_path):
    run, other = 'a' * 32, 'b' * 32
    data = b'private'
    target = tmp_path / other / 'checkpoint'
    target.mkdir(parents=True)
    (target / 'checkpoint.pt').write_bytes(data)
    (tmp_path / run).mkdir()
    (tmp_path / run / 'checkpoint').symlink_to(target, target_is_directory=True)
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: None, lookup=lambda *_: None, stage=lambda: None, checkpoint_root=str(tmp_path))
    metadata = {'filename': 'checkpoint.pt', 'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    with pytest.raises((ValueError, OSError)):
        backend.checkpoint(run, metadata, 0, len(data))


def test_artifact_parent_symlink_cannot_escape_owner_run(tmp_path):
    run, other = 'a' * 32, 'b' * 32
    data, relative = b'private', 'artifacts/data.bin'
    target = tmp_path / other / 'checkpoint' / 'artifacts'
    target.mkdir(parents=True)
    (target / 'data.bin').write_bytes(data)
    (tmp_path / run).mkdir()
    (tmp_path / run / 'checkpoint').symlink_to(target.parent, target_is_directory=True)
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: None, lookup=lambda *_: None, stage=lambda: None, checkpoint_root=str(tmp_path))
    metadata = {'artifact_id': hashlib.sha256(relative.encode()).hexdigest(), 'path': relative,
                'size_bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    with pytest.raises((ValueError, OSError)):
        backend.artifact(run, metadata, 0, len(data))


def test_signed_terminal_receipt_reads_real_checkpoint_after_journal_loss(tmp_path):
    import base64
    from custom_training_lifecycle import dispatch
    run, fingerprint, commit = 'a' * 32, 'b' * 64, 'c' * 40
    payload = b'checkpoint-bytes'
    target = tmp_path / run / 'checkpoint' / 'checkpoint.pt'
    target.parent.mkdir(parents=True)
    target.write_bytes(payload)
    metadata = {'filename': 'checkpoint.pt', 'size_bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}
    plan = {'run_id': run, 'commit': commit, 'image_id': 'im-12345678'}
    receipt = {'owner': 'owner', 'run_id': run, 'fingerprint': fingerprint, 'commit': commit,
               'image_id': plan['image_id'], 'state': 'succeeded', 'cleanup': 'confirmed', 'checkpoint': metadata}
    class Store(dict):
        def put(self, *_args, **_kwargs): pytest.fail('receipt must not create records')
    backend = CustomTrainingBackend(app=None, image=None, source_volume=Volume(), checkpoint_volume=Volume(),
        create=lambda *_args, **_kwargs: pytest.fail('must not start'), lookup=lambda *_: pytest.fail('must not look up'),
        stage=lambda: None, checkpoint_root=str(tmp_path))
    args = {'run_id': run, 'plan_fingerprint': fingerprint, 'approved_plan': plan,
            'approved_result': receipt, 'offset': 0, 'max_bytes': len(payload)}
    result = dispatch(Store(), backend, 'owner', 'checkpoint', args, validate=lambda *_: None, admission_enabled=False)
    assert base64.b64decode(result['checkpoint_chunk']['data']) == payload
    assert result['checkpoint_chunk']['sha256'] == hashlib.sha256(payload).hexdigest()
