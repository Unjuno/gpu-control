"""Delivery locking and outbox pump contract tests."""

import os
import subprocess
import sys
import time
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))

from capacity_event_state import CapacityEventState
from capacity_event_delivery import CapacityEventDeliveryPump
from capacity_event_test_support import FakeCapacitySender, FakeClock, record



def test_capacity_delivery_lock_excludes_a_separate_process(tmp_path):
    state_path = tmp_path / "state.json"
    state = CapacityEventState(state_path)
    lock_path = tmp_path / ".state.json.delivery.lock"
    child_blocked = tmp_path / "delivery-child-blocked"
    child_acquired = tmp_path / "delivery-child-acquired"
    child_unexpectedly_acquired = tmp_path / "delivery-child-unexpectedly-acquired"
    child_script = r'''
import fcntl
import os
from pathlib import Path
import sys
from capacity_event_state import CapacityEventState

fd = os.open(sys.argv[2], os.O_RDWR)
try:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        Path(sys.argv[3]).touch()
        with CapacityEventState(sys.argv[1])._delivery_lock():
            Path(sys.argv[4]).touch()
    else:
        Path(sys.argv[5]).touch()
finally:
    os.close(fd)
'''
    child = None
    try:
        with state._delivery_lock():
            child = subprocess.Popen(
                [sys.executable, "-c", child_script, str(state_path),
                 str(lock_path), str(child_blocked), str(child_acquired),
                 str(child_unexpectedly_acquired)],
                env={**os.environ, "PYTHONPATH": str(DEPLOY)},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            deadline = time.monotonic() + 3
            while not child_blocked.exists() and child.poll() is None and \
                    time.monotonic() < deadline:
                time.sleep(0.01)
            assert child_blocked.exists(), "child did not observe the held delivery lock"
            assert not child_acquired.exists()
            assert not child_unexpectedly_acquired.exists()

        assert child.wait(timeout=3) == 0
        assert child_acquired.exists()
        assert not child_unexpectedly_acquired.exists()
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            child.wait(timeout=3)


def test_capacity_delivery_pump_sends_fixed_payload_and_persists_ack(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="alert-cursor", free_bytes=10, minimum_free_bytes=20))
    sender = FakeCapacitySender("delivered")
    pump = CapacityEventDeliveryPump(
        state, sender, clock_us=FakeClock(100, 101), batch_limit=4)

    result = pump.run_once()

    assert result.attempted == result.delivered == 1
    message, idempotency_key, source_timestamp_us = sender.calls[0]
    assert message == {
        "check": "gpu-control-artifact-capacity", "status": "alert",
        "reason": "below_minimum_free_bytes", "free_bytes": 10,
        "minimum_free_bytes": 20,
    }
    assert idempotency_key == "alert-cursor"
    assert source_timestamp_us == 1761600000000000
    assert state.delivery_records()[0]["state"] == "acknowledged"


def test_capacity_delivery_pump_honors_retry_backoff(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="retry-cursor"))
    sender = FakeCapacitySender("retryable_failure", "delivered")
    pump = CapacityEventDeliveryPump(state, sender, clock_us=FakeClock(10, 10))

    first = pump.run_once()
    too_early = state.due_deliveries(now_us=10 + 4_999_999)
    due = state.due_deliveries(now_us=10 + 5_000_000)
    second = CapacityEventDeliveryPump(
        state, sender, clock_us=FakeClock(10 + 5_000_000, 10 + 5_000_001))
    second_result = second.run_once()

    assert first.pending == 1
    assert too_early == []
    assert [item["cursor"] for item in due] == ["retry-cursor"]
    assert second_result.delivered == 1
    assert sender.calls[0][1] == sender.calls[1][1] == "retry-cursor"


def test_capacity_delivery_pump_keeps_later_clear_behind_alert_retry(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="ordered-alert", status="alert"))
    state.accept(record(cursor="ordered-clear", status="ok",
                        timestamp="1761600000000001"))
    sender = FakeCapacitySender("retryable_failure", "delivered", "delivered")

    first = CapacityEventDeliveryPump(
        state, sender, clock_us=FakeClock(100, 100), batch_limit=8).run_once()
    during_backoff = CapacityEventDeliveryPump(
        state, sender, clock_us=FakeClock(100 + 4_999_999), batch_limit=8).run_once()
    after_backoff = CapacityEventDeliveryPump(
        state, sender,
        clock_us=FakeClock(100 + 5_000_000, 100 + 5_000_001,
                           100 + 5_000_002, 100 + 5_000_003),
        batch_limit=8).run_once()

    assert first.attempted == first.pending == 1
    assert during_backoff.attempted == 0
    assert after_backoff.attempted == after_backoff.delivered == 2
    assert [call[1] for call in sender.calls] == [
        "ordered-alert", "ordered-alert", "ordered-clear"]


def test_capacity_delivery_pump_redacts_sender_exception(tmp_path):
    path = tmp_path / "state.json"
    state = CapacityEventState(path)
    state.accept(record(cursor="exception-cursor"))
    sender = FakeCapacitySender(RuntimeError("token=do-not-persist"))
    result = CapacityEventDeliveryPump(
        state, sender, clock_us=FakeClock(100)).run_once()

    assert result.pending == 1
    assert "do-not-persist" not in path.read_text()
    assert state.delivery_records()[0]["attempt_history"][0]["result"] == "retryable_failure"
