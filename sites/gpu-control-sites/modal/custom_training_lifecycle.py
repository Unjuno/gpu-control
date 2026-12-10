"""Owner-bound durable lifecycle for the custom Sandbox adapter.

The injected validator must verify source, image, quote, budget reservation,
admission and the signed plan before this module may be used with a provider.
The store's put(skip_if_exists=True) must be an atomic create operation.
"""
import re
import time
import uuid


def _handle(value):
    if not isinstance(value, str) or re.fullmatch(r"custom-training-[a-f0-9]{32}", value) is None:
        raise ValueError("invalid_sandbox_handle")
    return value


def _checkpoint_ready(result, checkpoint):
    if not isinstance(checkpoint, dict) or result.get("cleanup") != "confirmed":
        return False
    return result.get("state") == "succeeded" or (
        result.get("state") == "failed" and result.get("failure_code") == "TRAINING_RUNTIME_LIMIT")


def dispatch(store, backend, owner, action, args, *, validate, admission_enabled,
             holder_id=None, holder_terminal=None):
    """Serialize each run; cancellation requested during an operation is durable.

    An interrupted holder is never replaced on age alone. Recovery requires
    provider evidence that the exact holder has finished.
    """
    run_id, fingerprint = args.get("run_id"), args.get("plan_fingerprint")
    if (not isinstance(owner, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}", owner) is None or
            not isinstance(run_id, str) or re.fullmatch(r"[a-f0-9]{32}", run_id) is None or
            not isinstance(fingerprint, str) or re.fullmatch(r"[a-f0-9]{64}", fingerprint) is None):
        raise ValueError("invalid_run_identity")
    key, intent_key, lock_key = (f"custom-training:{run_id}", f"custom-training-cancel:{run_id}",
                                 f"custom-training-lock:{run_id}")
    identity = {"owner": owner, "fingerprint": fingerprint}
    current = store.get(key)
    if current is not None and (current.get("owner") != owner or current.get("fingerprint") != fingerprint):
        raise ValueError("run_identity_mismatch")
    if action in {"checkpoint", "artifact"}:
        # Terminal records are immutable. Reading their private bytes directly
        # avoids placing artifact chunks in Modal's spawned-result store.
        if not isinstance(current, dict) or current.get("terminal") is None:
            return {"state": "checkpoint_not_ready" if action == "checkpoint" else "artifact_not_ready"}
        return _dispatch_locked(store, backend, owner, action, args,
                                validate=validate, admission_enabled=admission_enabled)
    if action == "cancel":
        plan = args.get("approved_plan")
        if current is None and (not isinstance(plan, dict) or plan.get("run_id") != run_id):
            raise ValueError("run_identity_mismatch")
        store.put(intent_key, identity, skip_if_exists=True)
    intent = store.get(intent_key)
    if intent is not None and intent != identity:
        raise ValueError("run_identity_mismatch")
    lock = {**identity, "holder_id": holder_id, "token": uuid.uuid4().hex}
    if not store.put(lock_key, lock, skip_if_exists=True):
        old_lock = store.get(lock_key)
        if (isinstance(old_lock, dict) and old_lock.get("owner") == owner and
                old_lock.get("fingerprint") == fingerprint and
                isinstance(old_lock.get("holder_id"), str) and
                isinstance(old_lock.get("token"), str) and callable(holder_terminal)):
            recovery_key = f"custom-training-recovery:{run_id}:{old_lock['token']}"
            if store.put(recovery_key, identity, skip_if_exists=True):
                try:
                    if holder_terminal(old_lock["holder_id"]) is True and store.get(lock_key) == old_lock:
                        store.pop(lock_key, None)
                finally:
                    store.pop(recovery_key, None)
        if not store.put(lock_key, lock, skip_if_exists=True):
            return {"state": "cancel_requested" if action == "cancel" else "uncertain"}
    try:
        intent = store.get(intent_key)
        if intent is not None and intent != identity:
            raise ValueError("run_identity_mismatch")
        if intent is not None and action == "submit":
            return {"state": "cancel_requested"}
        effective_action = "cancel" if intent is not None and action == "status" else action
        if intent is not None and action in {"checkpoint", "artifact"}:
            current = store.get(key)
            if not isinstance(current, dict) or current.get("terminal") is None:
                return {"state": "checkpoint_not_ready" if action == "checkpoint" else "artifact_not_ready"}
        set_cancel_probe = getattr(backend, "set_cancel_probe", None)
        if callable(set_cancel_probe):
            set_cancel_probe(lambda: store.get(intent_key) == identity)
        set_gpu_start_claim = getattr(backend, "set_gpu_start_claim", None)
        if callable(set_gpu_start_claim):
            def claim_gpu_start():
                claim_key = f"custom-training-gpu-claim:{run_id}"
                if store.put(claim_key, identity, skip_if_exists=True):
                    return True
                if store.get(claim_key) != identity:
                    raise ValueError("run_identity_mismatch")
                return False
            set_gpu_start_claim(claim_gpu_start)
        set_gpu_start_probe = getattr(backend, "set_gpu_start_probe", None)
        if callable(set_gpu_start_probe):
            def gpu_start_claimed():
                claim = store.get(f"custom-training-gpu-claim:{run_id}")
                if claim is not None and claim != identity:
                    raise ValueError("run_identity_mismatch")
                return claim is not None
            set_gpu_start_probe(gpu_start_claimed)
        result = _dispatch_locked(store, backend, owner, effective_action, args,
                                  validate=validate, admission_enabled=admission_enabled)
        # A cancel may have arrived while this holder was inspecting staging
        # or creating a GPU. Process it before another caller can confirm
        # cleanup; never publish a terminal cancel while a create is in flight.
        late_intent = store.get(intent_key)
        if late_intent == identity and action in {"status", "submit"} and effective_action != "cancel":
            result = _dispatch_locked(store, backend, owner, "cancel", args,
                                      validate=validate, admission_enabled=admission_enabled)
        return result
    finally:
        if store.get(lock_key) == lock:
            store.pop(lock_key, None)


def _dispatch_locked(store, backend, owner, action, args, *, validate, admission_enabled):
    run_id = args.get("run_id")
    fingerprint = args.get("plan_fingerprint")
    if action in {"status", "cancel"} and fingerprint is None:
        raise ValueError("invalid_run_identity")
    if (not isinstance(owner, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@-]{0,255}", owner) is None or
            not isinstance(run_id, str) or re.fullmatch(r"[a-f0-9]{32}", run_id) is None or
            not isinstance(fingerprint, str) or re.fullmatch(r"[a-f0-9]{64}", fingerprint) is None):
        raise ValueError("invalid_run_identity")
    key = f"custom-training:{run_id}"
    record = store.get(key)
    if record is not None and (record.get("owner") != owner or record.get("fingerprint") != fingerprint):
        raise ValueError("run_identity_mismatch")
    if record is None and action == "cancel":
        plan = args.get("approved_plan")
        if not isinstance(plan, dict) or plan.get("run_id") != run_id:
            raise ValueError("run_identity_mismatch")
        intent = {"owner": owner, "fingerprint": fingerprint, "plan": plan,
                  "state": "cancel_requested"}
        if store.put(key, intent, skip_if_exists=True):
            record = intent
        else:
            record = store.get(key)
            if record is None or record.get("owner") != owner or record.get("fingerprint") != fingerprint:
                raise ValueError("run_identity_mismatch")
    if record is None and action in {"status", "cancel", "checkpoint", "artifact"}:
        plan = args.get("approved_plan")
        if not isinstance(plan, dict) or plan.get("run_id") != run_id:
            raise ValueError("run_identity_mismatch")
        # The Sites Worker supplies this immutable plan from its owner-bound
        # D1 row over the signed adapter channel. Recovery may inspect only the
        # deterministic handle and durable output for this run; it never calls
        # start() and therefore cannot allocate a replacement runtime.
        recover = getattr(backend, "recover", None)
        handle = recover(plan) if callable(recover) else None
        if not isinstance(handle, str):
            return {"state": "uncertain"}
        recovered = {"owner": owner, "fingerprint": fingerprint, "plan": plan,
                     "handle": _handle(handle),
                     "state": "cancel_requested" if action == "cancel" else "running"}
        if store.put(key, recovered, skip_if_exists=True):
            record = recovered
        else:
            record = store.get(key)
            if record is None or record.get("owner") != owner or record.get("fingerprint") != fingerprint:
                raise ValueError("run_identity_mismatch")
    if action == "submit" and record is None:
        if not admission_enabled:
            return {"state": "blocked", "reason": "TRAINING_ADMISSION_DISABLED"}
        plan, expiry = args.get("plan"), args.get("authorization_expires_at")
        source_token = args.get("source_token")
        if source_token is not None and (not isinstance(source_token, str) or not 20 <= len(source_token) <= 512):
            raise ValueError("invalid_source_token")
        now = int(time.time())
        approved_plan = args.get("approved_plan")
        if (not isinstance(plan, dict) or not isinstance(approved_plan, dict) or
                approved_plan != plan or plan.get("run_id") != run_id):
            raise ValueError("invalid_plan")
        if type(expiry) is not int or not now < expiry <= now + 900:
            return {"state": "blocked", "reason": "TRAINING_AUTHORIZATION_EXPIRED"}
        validate(owner, fingerprint, plan)
        claim = {"owner": owner, "fingerprint": fingerprint, "plan": plan, "state": "dispatching"}
        if store.put(key, claim, skip_if_exists=True):
            # Any failure after claim is ambiguous. Do not launch a second job.
            # source_token is a short-lived GitHub App installation token
            # supplied only for trusted source staging. Never persist it in
            # the durable owner/run record or pass it to the Sandbox.
            handle = backend.start(plan, source_token=source_token)
            if not isinstance(handle, str) or re.fullmatch(r"custom-training-[a-f0-9]{32}", handle) is None:
                raise ValueError("invalid_sandbox_handle")
            store.put(key, {**claim, "handle": handle, "state": "staging"})
            return {"state": "staging"}
        record = store.get(key)
        if record is None or record.get("owner") != owner or record.get("fingerprint") != fingerprint:
            raise ValueError("run_identity_mismatch")
    if record is None:
        return {"state": "not_found"}
    if action == "submit":
        return {"state": record["state"] if "handle" in record else "uncertain"}
    if action not in {"status", "cancel", "checkpoint", "artifact"}:
        raise ValueError("invalid_action")
    plan = args.get("approved_plan")
    if ((plan is not None and (not isinstance(plan, dict) or plan != record.get("plan"))) or
            record.get("plan", {}).get("run_id") != run_id):
        raise ValueError("run_identity_mismatch")
    if "handle" not in record:
        if action == "cancel" and record.get("state") != "cancel_requested":
            record = {**record, "state": "cancel_requested",
                      "stage_create_uncertain": record.get("state") == "dispatching"}
            store.put(key, record)
        # A Sandbox create can succeed while its response is lost. Recover the
        # deterministic provider name before declaring uncertainty; never
        # repeat the create call for this plan.
        recover = getattr(backend, "recover", None)
        handle = recover(record.get("plan", {})) if callable(recover) else None
        if not isinstance(handle, str):
            if record.get("state") == "cancel_requested":
                if record.get("stage_create_uncertain") is True:
                    return {"state": "cancel_requested"}
                reconcile = getattr(backend, "reconcile_cancelled_stage", None)
                cancelled = reconcile(run_id) if callable(reconcile) else None
                if (isinstance(cancelled, dict) and cancelled.get("state") == "cancelled" and
                        cancelled.get("cleanup") == "confirmed"):
                    store.put(key, {**record, "state": "cancelled", "terminal": cancelled})
                    return cancelled
                return {"state": "cancel_requested"}
            return {"state": "uncertain"}
        record = {**record, "handle": _handle(handle),
                  "state": "cancel_requested" if record.get("state") == "cancel_requested" else "running"}
        store.put(key, record)
    if record.get("terminal") is not None:
        result = record["terminal"]
        if action == "checkpoint":
            checkpoint = result.get("checkpoint")
            if not _checkpoint_ready(result, checkpoint):
                return {"state": "checkpoint_not_ready"}
            return {"state": "succeeded", "checkpoint_chunk": backend.checkpoint(
                run_id, checkpoint, args.get("offset"), args.get("max_bytes"))}
        if action == "artifact":
            artifact = next((item for item in result.get("artifacts", [])
                             if item.get("artifact_id") == args.get("artifact_id")), None)
            if result.get("state") != "succeeded" or artifact is None:
                return {"state": "artifact_not_ready"}
            return {"state": "succeeded", "artifact_chunk": backend.artifact(
                run_id, artifact, args.get("offset"), args.get("max_bytes"))}
        return result
    if action == "cancel" and record["state"] != "cancel_requested":
        # Persist cancellation before the provider call. If cleanup is
        # ambiguous, recovery must never inspect staging as an uncancelled run
        # and allocate the GPU.
        record = {**record, "state": "cancel_requested"}
        store.put(key, record)
    if record["state"] == "cancel_requested":
        cancelled = backend.cancel(record["handle"])
        if isinstance(cancelled, dict) and cancelled.get("state") == "uncertain":
            reconcile = getattr(backend, "reconcile_cancelled_stage", None)
            if callable(reconcile):
                cancelled = reconcile(run_id)
        if isinstance(cancelled, dict) and cancelled.get("state") == "uncertain":
            return {"state": "cancel_requested"}
        if (isinstance(cancelled, dict) and cancelled.get("state") == "cancelled" and
                cancelled.get("cleanup") == "confirmed"):
            store.put(key, {**record, "state": "cancelled", "terminal": cancelled})
            return cancelled
    result = backend.inspect(record["handle"], record["plan"], record.get("state") == "cancel_requested")
    if not isinstance(result, dict) or result.get("state") not in {"staging", "running", "cancel_requested", "cleanup_pending", "uncertain", "succeeded", "failed", "cancelled"}:
        raise ValueError("invalid_provider_state")
    if result["state"] == "uncertain":
        # Provider absence without a durable result is an observation, not a
        # terminal failure. Keep the existing record intact for recovery.
        return result
    if result["state"] in {"staging", "running"}:
        return {**result, "state": "cancel_requested" if record["state"] == "cancel_requested" else result["state"]}
    if result["state"] in {"cancel_requested", "cleanup_pending"}:
        return result
    if result["state"] != "running":
        # Provider exit is not cleanup evidence. Keep the run observable, but
        # do not turn execution completion into a terminal product state until
        # the backend proves the per-run Sandbox and source staging are cleaned.
        if result.get("cleanup") != "confirmed":
            return {"state": "cleanup_pending", "execution_state": result["state"]}
        store.put(key, {**record, "state": result["state"], "terminal": result})
        record = {**record, "state": result["state"], "terminal": result}
    if action == "checkpoint":
        checkpoint = result.get("checkpoint")
        if not _checkpoint_ready(result, checkpoint):
            return {"state": "checkpoint_not_ready"}
        return {"state": "succeeded", "checkpoint_chunk": backend.checkpoint(
            run_id, checkpoint, args.get("offset"), args.get("max_bytes"))}
    if action == "artifact":
        artifacts = result.get("artifacts", [])
        artifact = next((item for item in artifacts if item.get("artifact_id") == args.get("artifact_id")), None)
        if result.get("state") != "succeeded" or artifact is None:
            return {"state": "artifact_not_ready"}
        return {"state": "succeeded", "artifact_chunk": backend.artifact(
            run_id, artifact, args.get("offset"), args.get("max_bytes"))}
    return result
