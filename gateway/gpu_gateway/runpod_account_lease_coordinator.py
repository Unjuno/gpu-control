from __future__ import annotations

from dataclasses import replace
import re

from .authorization_id import is_authorization_id
from .backend_contracts import ProviderAccountLeaseRequest
from .config import Settings
from .provider_account_scope import derive_provider_account_scope
from .provider_account_lease_store import ProviderAccountLease, ProviderAccountLeaseStore
from gpu_control.hex import LOWERCASE_HEX_64_FRAGMENT


class RunPodAccountLeaseCoordinator:
    """Own the RunPod account lease lifecycle around worker run claims."""

    def __init__(self, lease_store: ProviderAccountLeaseStore, settings: Settings):
        self.lease_store = lease_store
        self.settings = settings

    def reserve_submission(self, job: dict, backend, *, attempt: int, now: int):
        """Prepare and atomically reserve the exact RunPod allocation challenge."""
        if not all(callable(getattr(backend, name, None)) for name in (
                "prepare_provider_account_lease", "start_candidate_bound_with_account_lease",
                "reconcile_candidate_bound_with_account_lease", "provider_job_id")):
            return None
        credential = self.settings.runpod_api_key
        account_scope_id = self.settings.runpod_account_scope_id
        try:
            hmac_key = self.settings.provider_account_scope_hmac_key
            request = backend.prepare_provider_account_lease(job)
        except Exception:
            return None
        if (not credential or not account_scope_id or hmac_key is None or
                not isinstance(request, ProviderAccountLeaseRequest) or
                not isinstance(request.core_plan_fingerprint, str) or
                re.fullmatch(LOWERCASE_HEX_64_FRAGMENT, request.core_plan_fingerprint) is None or
                not is_authorization_id(request.authorization_id) or
                not isinstance(request.request_challenge, dict)):
            return None
        try:
            scope = derive_provider_account_scope("runpod", account_scope_id, hmac_key)
        except (TypeError, ValueError):
            return None
        return self.lease_store.reserve_provider_account_lease_with_submission_intent(
            provider="runpod", account_scope=scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"],
            core_plan_fingerprint=request.core_plan_fingerprint,
            authorization_id=request.authorization_id, run_lease_token=job["lease_token"],
            attempt=attempt, request_challenge=request.request_challenge, now=now,
        )

    def load_for_run(self, job: dict, backend, *, now: int):
        intent = job.get("submission_intent")
        if (not isinstance(intent, dict) or intent.get("provider") != "runpod" or
                "account_scope" not in intent):
            return None
        if not callable(getattr(backend, "reconcile_candidate_bound_with_account_lease", None)):
            return None
        return self.lease_store.read_provider_account_lease_for_run(
            run_id=job["id"], owner=job["owner"], plan_fingerprint=job["fingerprint"],
            run_lease_token=job["lease_token"], now=now, provider="runpod",
        )

    def transition(self, job: dict, lease: ProviderAccountLease, *,
                   expected_state: str, new_state: str, now: int,
                   provider_job_id: str | None = None) -> bool:
        return self.lease_store.transition_provider_account_lease_for_run(
            account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
            run_lease_token=job["lease_token"],
            core_plan_fingerprint=lease.core_plan_fingerprint,
            authorization_id=lease.authorization_id, expected_state=expected_state,
            new_state=new_state, now=now, provider="runpod",
            provider_job_id=provider_job_id,
        )

    def finish_pre_submission_abort(
            self, job: dict, lease: ProviderAccountLease, *, state: str,
            result: dict, error: str, record_version: int, now: int) -> bool:
        """Close a reserved lease only after proving provider create never began."""
        return self.lease_store.finish_run_after_pre_submission_abort(
            account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
            run_lease_token=job["lease_token"],
            core_plan_fingerprint=lease.core_plan_fingerprint,
            authorization_id=lease.authorization_id,
            state=state, result=result, error=error,
            record_version=record_version, now=now, provider="runpod",
        )

    def activate_for_handle(self, job: dict, backend, handle: dict, *, now: int) -> bool:
        intent = job.get("submission_intent")
        if not isinstance(intent, dict) or "account_scope" not in intent:
            return True
        lease = self.load_for_run(job, backend, now=now)
        if lease is None:
            return False
        try:
            resource_id = backend.provider_job_id(handle)
        except Exception:
            return False
        if not isinstance(resource_id, str) or not resource_id or len(resource_id) > 512:
            return False
        if lease.state in {"active", "cleanup_pending"}:
            return lease.provider_job_id == resource_id
        if lease.state not in {"submitting", "uncertain"}:
            return False
        return self.transition(
            job, lease, expected_state=lease.state, new_state="active",
            now=now, provider_job_id=resource_id,
        )

    def cleanup_context(self, job: dict, backend, handle: dict, *, now: int):
        intent = job.get("submission_intent")
        if not isinstance(intent, dict) or "account_scope" not in intent:
            return None
        if intent.get("provider") != "runpod" or job.get("plan", {}).get("provider") != "runpod":
            raise RuntimeError("provider account lease identity mismatch")
        provider_job_id = getattr(backend, "provider_job_id", None)
        if not callable(provider_job_id):
            raise RuntimeError("provider adapter cannot identify the leased resource")
        resource_id = provider_job_id(handle)
        if not isinstance(resource_id, str) or not resource_id or len(resource_id) > 512:
            raise RuntimeError("provider adapter returned an invalid resource identity")
        lease = self.lease_store.read_provider_account_lease_for_run(
            run_id=job["id"], owner=job["owner"], plan_fingerprint=job["fingerprint"],
            run_lease_token=job["lease_token"], now=now, provider="runpod",
        )
        if (lease is None or lease.account_scope != intent.get("account_scope") or
                lease.provider_job_id != resource_id):
            raise RuntimeError("provider account lease does not match the cleanup resource")
        if lease.state == "active":
            if not self.transition(
                    job, lease, expected_state="active", new_state="cleanup_pending",
                    now=now, provider_job_id=resource_id):
                raise RuntimeError("provider lease changed before cleanup")
            lease = replace(lease, state="cleanup_pending")
        if lease.state != "cleanup_pending":
            raise RuntimeError("provider account lease is not ready for cleanup")
        return lease, resource_id

    def finish_after_provider_cleanup(self, job: dict, lease: ProviderAccountLease, *,
                                      provider_job_id: str, state: str, result: dict,
                                      error: str, record_version: int, now: int) -> bool:
        """Atomically close a RunPod lease with its terminal run record."""
        return self.lease_store.finish_run_after_provider_cleanup(
            account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
            run_lease_token=job["lease_token"],
            core_plan_fingerprint=lease.core_plan_fingerprint,
            authorization_id=lease.authorization_id, provider_job_id=provider_job_id,
            cleanup_confirmed=True, state=state, result=result, error=error,
            record_version=record_version, now=now, provider="runpod",
        )

    def finish_pre_submission_abort(self, job: dict, lease: ProviderAccountLease, *,
                                    state: str, result: dict, error: str,
                                    record_version: int, now: int) -> bool:
        """Close a proven never-submitted RunPod lease and run atomically."""
        return self.lease_store.finish_run_after_pre_submission_abort(
            account_scope=lease.account_scope, run_id=job["id"], owner=job["owner"],
            plan_fingerprint=job["fingerprint"], lease_token=lease.lease_token,
            run_lease_token=job["lease_token"],
            core_plan_fingerprint=lease.core_plan_fingerprint,
            authorization_id=lease.authorization_id, state=state, result=result,
            error=error, record_version=record_version, now=now, provider="runpod",
        )
