"""Shared fixtures for the capacity-event contract tests."""

import json


def record(*, cursor="s=1", timestamp="1761600000000000", status="alert",
           journal_overrides=None, **overrides):
    event = {"check": "gpu-control-artifact-capacity", "status": status,
             "available": status == "ok",
             "reason": "below_minimum_free_bytes" if status == "alert" else None}
    if status == "ok":
        event.update(free_bytes=100, minimum_free_bytes=50)
    event.update(overrides)
    journal = {"SYSLOG_IDENTIFIER": "gpu-control-capacity",
               "_SYSTEMD_UNIT": "gpu-control-artifact-capacity.service",
               "__CURSOR": cursor, "__REALTIME_TIMESTAMP": timestamp,
               "MESSAGE": json.dumps(event)}
    journal.update(journal_overrides or {})
    return journal


class FakeJournalctl:
    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = []

    def __call__(self, args, **kwargs):
        from types import SimpleNamespace
        self.calls.append((args, kwargs))
        output = self.outputs.pop(0)
        return SimpleNamespace(returncode=0, stdout=output, stderr="")


class FakeCapacitySender:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = []

    def send(self, message, *, idempotency_key, source_timestamp_us):
        self.calls.append((message, idempotency_key, source_timestamp_us))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeClock:
    def __init__(self, *values):
        self.values = list(values)

    def __call__(self):
        return self.values.pop(0) if len(self.values) > 1 else self.values[0]
