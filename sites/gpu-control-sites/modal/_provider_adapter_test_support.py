"""Shared fake backend for Modal provider adapter tests."""
from types import SimpleNamespace


class FakeBackend:
    def __init__(self, provider):
        self.provider = provider
        self.started = 0
        self.cancelled = 0
        self.reconciled = None
        self.observation = SimpleNamespace(state="succeeded", result={"provider": provider, "gpu_used": True})

    def reconcile(self, run):
        return self.reconciled

    def start(self, run):
        self.started += 1
        return {"provider": self.provider, "run_id": run["id"],
                "plan_fingerprint": run["fingerprint"], "opaque": "handle"}

    def capture(self, handle, **_kwargs):
        return self.observation

    def cleanup(self, handle):
        return None

    def is_clean(self, handle):
        return True

    def cancel(self, handle):
        self.cancelled += 1
