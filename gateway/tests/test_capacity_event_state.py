"""Persistence and state-machine contract tests for capacity events."""

import json
import threading
from pathlib import Path
import sys

import pytest

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))

from capacity_event_state import CapacityEventError, CapacityEventState
from capacity_event_test_support import record



def test_capacity_state_accepts_alert_then_clear_and_deduplicates(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    alert = state.accept(record())
    duplicate = state.accept(record())
    clear = state.accept(record(cursor="s=2", timestamp="1761600300000000", status="ok"))

    assert (alert.accepted, alert.transition) == (True, "alert")
    assert (duplicate.accepted, duplicate.transition) == (False, None)
    assert (clear.accepted, clear.transition) == (True, "ok")
    assert clear.current_status == "ok"


def test_capacity_state_accepts_journal_order_when_wall_clock_moves_backwards(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="before-clock-change", timestamp="1761600300000000"))

    after_clock_change = state.accept(record(
        cursor="after-clock-change", timestamp="1761600000000000", status="ok"))

    assert after_clock_change.accepted is True
    assert after_clock_change.transition == "ok"
    assert state.checkpoint_cursor() == "after-clock-change"

@pytest.mark.parametrize("changes", [
    {"SYSLOG_IDENTIFIER": "other"},
    {"_SYSTEMD_UNIT": "untrusted.service"},
    {"MESSAGE": "not-json"},
    {"__CURSOR": ""},
    {"__REALTIME_TIMESTAMP": "-1"},
])
def test_capacity_state_rejects_untrusted_or_malformed_journal_records(tmp_path, changes):
    journal_changes = {key: value for key, value in changes.items()
                       if key in {"SYSLOG_IDENTIFIER", "_SYSTEMD_UNIT"}}
    item = record(journal_overrides=journal_changes, **{
        key: value for key, value in changes.items()
        if key not in {"SYSLOG_IDENTIFIER", "_SYSTEMD_UNIT"}})
    with pytest.raises(CapacityEventError):
        CapacityEventState(tmp_path / "state.json").accept(item)


def test_capacity_state_rejects_user_supplied_unit_as_trusted_identity(tmp_path):
    item = record()
    item.pop("_SYSTEMD_UNIT")
    item["SYSTEMD_UNIT"] = "gpu-control-artifact-capacity.service"
    with pytest.raises(CapacityEventError):
        CapacityEventState(tmp_path / "state.json").accept(item)


def test_capacity_state_rejects_schema_extensions_and_replayed_old_events(tmp_path):
    path = tmp_path / "state.json"
    state = CapacityEventState(path)
    state.accept(record(cursor="old", timestamp="1761600000000001"))
    state.accept(record(cursor="new", timestamp="1761600000000002", status="ok"))
    with pytest.raises(CapacityEventError):
        state.accept(record(cursor="bad", timestamp="1761600000000003", extra="secret"))

    restarted = CapacityEventState(path)
    older = restarted.accept(record(cursor="old", timestamp="1761600000000003"))
    assert (older.accepted, older.transition, older.current_status) == (False, None, "ok")


def test_capacity_state_rejects_unrecognized_reason_text(tmp_path):
    item = record(reason="/private/path secret=do-not-persist")
    with pytest.raises(CapacityEventError):
        CapacityEventState(tmp_path / "state.json").accept(item)


def test_capacity_state_rejects_duplicate_json_keys(tmp_path):
    item = record()
    item["MESSAGE"] = ('{"check":"gpu-control-artifact-capacity",'
                       '"status":"alert","status":"alert",'
                       '"available":false,"reason":"below_minimum_free_bytes"}')
    with pytest.raises(CapacityEventError):
        CapacityEventState(tmp_path / "state.json").accept(item)


def test_capacity_state_fails_closed_on_corrupt_persisted_state(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"timestamp_us":1,"cursor":"x","event":{}}')
    path.chmod(0o600)
    with pytest.raises(CapacityEventError):
        CapacityEventState(path).accept(record(cursor="next", timestamp="2"))


def test_capacity_state_persists_pending_delivery_and_attempt_before_ack(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    event = record(cursor="alert-1")
    accepted = state.accept(event)

    pending = state.pending_deliveries()
    assert len(pending) == 1
    assert pending[0]["cursor"] == "alert-1"
    assert pending[0]["attempt_history"] == []
    assert state.record_delivery_attempt(
        "alert-1", "retryable_failure", attempted_at_us=1761600000500000) == "pending"
    assert len(state.pending_deliveries()[0]["attempt_history"]) == 1

    restarted = CapacityEventState(tmp_path / "state.json")
    assert restarted.pending_deliveries()[0]["attempt_history"][0]["result"] == "retryable_failure"
    assert restarted.record_delivery_attempt(
        "alert-1", "delivered", attempted_at_us=1761600000400000,
        acknowledged_at_us=1761600000400000) == "acknowledged"
    assert restarted.pending_deliveries() == []


def test_capacity_state_does_not_advance_cursor_if_delivery_journal_is_full(tmp_path):
    from capacity_event_state import MAX_DELIVERY_HISTORY

    state = CapacityEventState(tmp_path / "state.json")
    for index in range(MAX_DELIVERY_HISTORY):
        state.accept(record(cursor=f"alert-{index}", timestamp=str(1761600000000000 + index),
                            status="alert" if index % 2 == 0 else "ok"))
    with pytest.raises(CapacityEventError):
        state.accept(record(cursor="overflow", timestamp=str(1761600000000000 + MAX_DELIVERY_HISTORY),
                            status="alert" if MAX_DELIVERY_HISTORY % 2 == 0 else "ok"))
    state = CapacityEventState(tmp_path / "state.json")
    assert state._read()["cursor"] == f"alert-{MAX_DELIVERY_HISTORY - 1}"


def test_capacity_state_rejects_acknowledged_record_without_successful_attempt(tmp_path):
    path = tmp_path / "state.json"
    CapacityEventState(path).accept(record(cursor="alert-1"))
    payload = json.loads(path.read_text())
    payload["deliveries"][0]["state"] = "acknowledged"
    path.write_text(json.dumps(payload))
    path.chmod(0o600)
    with pytest.raises(CapacityEventError):
        CapacityEventState(path).delivery_records()
    with pytest.raises(CapacityEventError):
        CapacityEventState(path).record_delivery_attempt(
            "alert-1", "delivered", attempted_at_us=20, acknowledged_at_us=20)


def test_capacity_state_serializes_concurrent_checkpoint_updates(tmp_path):
    path = tmp_path / "state.json"
    CapacityEventState(path).accept(record(cursor="base", status="ok"))
    older_state = CapacityEventState(path)
    newer_state = CapacityEventState(path)
    old_write_started = threading.Event()
    release_old_write = threading.Event()
    newer_started = threading.Event()
    newer_done = threading.Event()
    failures = []
    original_write = older_state._write

    def delayed_old_write(value):
        old_write_started.set()
        if not release_old_write.wait(3):
            raise AssertionError("timed out waiting to serialize old event")
        original_write(value)

    older_state._write = delayed_old_write

    def accept_old():
        try:
            older_state.accept(record(cursor="older", timestamp="1761600000000001"))
        except Exception as exc:
            failures.append(exc)

    def accept_newer():
        newer_started.set()
        try:
            newer_state.accept(record(cursor="newer", timestamp="1761600000000002", status="ok"))
        except Exception as exc:
            failures.append(exc)
        finally:
            newer_done.set()

    older_thread = threading.Thread(target=accept_old)
    newer_thread = threading.Thread(target=accept_newer)
    older_thread.start()
    assert old_write_started.wait(2)
    newer_thread.start()
    assert newer_started.wait(2)
    # With the state lock, the newer writer is waiting for the old write.
    # Without it, the newer snapshot commits first and the old snapshot wins.
    newer_done.wait(0.1)
    release_old_write.set()
    older_thread.join(3)
    newer_thread.join(3)

    assert not older_thread.is_alive() and not newer_thread.is_alive()
    assert failures == []
    assert CapacityEventState(path).checkpoint_cursor() == "newer"


def test_capacity_state_preserves_write_oserror_and_releases_lock(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")

    def fail_write(_value):
        raise OSError("disk full")

    state._write = fail_write
    with pytest.raises(OSError, match="disk full"):
        state.accept(record(cursor="failed-write"))

    # The failed protected operation must not leave the file lock held.
    recovered = CapacityEventState(tmp_path / "state.json")
    assert recovered.accept(record(cursor="recovered-write")).accepted is True


def test_capacity_state_bounds_retries_and_retains_exhausted_delivery(tmp_path):
    from capacity_event_state import MAX_DELIVERY_ATTEMPTS

    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="alert-1"))
    for _ in range(MAX_DELIVERY_ATTEMPTS):
        result = state.record_delivery_attempt(
            "alert-1", "retryable_failure", attempted_at_us=1761600001000000)
    assert result == "exhausted"
    assert state.pending_deliveries() == []
    assert state.delivery_records()[0]["state"] == "exhausted"
    assert len(state.delivery_records()[0]["attempt_history"]) == MAX_DELIVERY_ATTEMPTS


def test_capacity_delivery_health_exposes_only_bounded_counters(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    assert state.delivery_health() == {
        "initialized": False, "current_status": None,
        "pending": 0, "acknowledged": 0, "exhausted": 0,
        "delivery_attempts": 0, "delivered_attempts": 0,
        "retryable_failures": 0, "permanent_failures": 0,
    }
    state.accept(record(cursor="health-cursor"))
    state.record_delivery_attempt(
        "health-cursor", "retryable_failure", attempted_at_us=100)
    health = state.delivery_health()

    assert health == {
        "initialized": True, "current_status": "alert",
        "pending": 1, "acknowledged": 0, "exhausted": 0,
        "delivery_attempts": 1, "delivered_attempts": 0,
        "retryable_failures": 1, "permanent_failures": 0,
    }
    assert "cursor" not in health and "event" not in health


def test_capacity_state_file_is_private_and_rejects_symlink(tmp_path):
    path = tmp_path / "state.json"
    CapacityEventState(path).accept(record())
    assert path.stat().st_mode & 0o777 == 0o600
    assert (tmp_path / ".state.json.lock").stat().st_mode & 0o777 == 0o600

    target = tmp_path / "target"
    target.write_text("{}")
    link = tmp_path / "linked-state"
    link.symlink_to(target)
    with pytest.raises(CapacityEventError):
        CapacityEventState(link).accept(record())
    assert target.read_text() == "{}"
