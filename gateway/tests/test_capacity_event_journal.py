"""Journal polling, bootstrap, and retention contract tests."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))

from capacity_event_state import (
    CapacityEventError, CapacityEventState, JournalPoller, JournalRetentionGap,
    JournalStateUninitialized, JournalctlSource,
)
from capacity_event_test_support import FakeJournalctl, record



def test_journal_poller_resumes_after_durable_cursor_with_fixed_bounded_query(tmp_path):
    previous = record(cursor="prior", timestamp="1761600000000000")
    next_record = record(cursor="next", timestamp="1761600000000001", status="ok")
    runner = FakeJournalctl(
        json.dumps({"__CURSOR": "prior"}) + "\n",
        json.dumps(next_record) + "\n",
        json.dumps({"__CURSOR": "prior"}) + "\n",
    )
    source = JournalctlSource(runner=runner, max_records=12)
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(previous)

    processed = JournalPoller(source, state).poll_once()

    assert len(processed) == 1 and processed[0].transition == "ok"
    query = runner.calls[1][0]
    assert "--after-cursor=prior" in query
    assert "--lines=+12" in query
    assert "--no-pager" in query and "--output=json" in query
    assert "--unit=gpu-control-artifact-capacity.service" in query
    assert "--identifier=gpu-control-capacity" in query
    assert runner.calls[1][1]["shell"] is False


def test_journal_poller_serializes_cursor_read_query_and_batch_application(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="initial", timestamp="1761600000000000"))
    first_query_entered = threading.Event()
    release_first_query = threading.Event()
    second_started = threading.Event()
    second_source_entered = threading.Event()
    second_cursors = []
    errors = []

    class FirstSource:
        def cursor_exists(self, cursor):
            assert cursor == "initial"
            return True

        def read_after(self, cursor):
            assert cursor == "initial"
            first_query_entered.set()
            if not release_first_query.wait(2):
                raise AssertionError("first poll was not released")
            return [record(cursor="clear", timestamp="1761600000000001", status="ok")]

    class SecondSource:
        def cursor_exists(self, cursor):
            second_source_entered.set()
            second_cursors.append(cursor)
            return True

        def read_after(self, cursor):
            second_cursors.append(cursor)
            return [record(cursor="later", timestamp="1761600000000002")]

    first_poller = JournalPoller(FirstSource(), state)
    second_poller = JournalPoller(SecondSource(), CapacityEventState(state.path))

    def poll(poller):
        try:
            poller.poll_once()
        except Exception as exc:  # surface worker-thread failures in the test thread
            errors.append(exc)

    first_thread = threading.Thread(target=poll, args=(first_poller,))
    second_thread = threading.Thread(
        target=lambda: (second_started.set(), poll(second_poller)))
    first_thread.start()
    assert first_query_entered.wait(1)
    second_thread.start()
    assert second_started.wait(1)
    assert not second_source_entered.wait(0.1)

    release_first_query.set()
    first_thread.join(3)
    second_thread.join(3)

    assert not first_thread.is_alive() and not second_thread.is_alive()
    assert errors == []
    assert second_cursors == ["clear", "clear", "clear"]
    assert state.checkpoint_cursor() == "later"
    assert state.delivery_health()["current_status"] == "alert"


def test_journal_poll_lock_excludes_a_separate_process(tmp_path):
    state_path = tmp_path / "state.json"
    state = CapacityEventState(state_path)
    state.accept(record(cursor="initial"))
    lock_path = tmp_path / ".state.json.poll.lock"
    child_blocked = tmp_path / "child-blocked"
    child_acquired = tmp_path / "child-acquired"
    child_unexpectedly_acquired = tmp_path / "child-unexpectedly-acquired"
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
        with CapacityEventState(sys.argv[1])._poll_lock():
            Path(sys.argv[4]).touch()
    else:
        Path(sys.argv[5]).touch()
finally:
    os.close(fd)
'''
    child = None
    try:
        with state._poll_lock():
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
            assert child_blocked.exists(), "child did not observe the held process lock"
            assert not child_acquired.exists()
            assert not child_unexpectedly_acquired.exists()

        assert child.wait(timeout=3) == 0
        assert child_acquired.exists()
        assert not child_unexpectedly_acquired.exists()
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            child.wait(timeout=3)


def test_journal_poller_fails_unknown_if_checkpoint_was_vacuumed(tmp_path):
    runner = FakeJournalctl(json.dumps({"__CURSOR": "other-cursor"}) + "\n")
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="missing", timestamp="1761600000000000"))

    with pytest.raises(JournalRetentionGap):
        JournalPoller(JournalctlSource(runner=runner), state).poll_once()
    assert state._read()["cursor"] == "missing"
    assert state.delivery_records()[0]["state"] == "pending"


def test_journal_poller_explicitly_reconciles_retention_gap_and_preserves_outbox(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="expired-alert", status="alert"))
    latest = record(cursor="retained-ok", timestamp="1761600000000001", status="ok")

    class ExpiredCursorSource:
        def __init__(self):
            self.cursor_checks = 0
            self.reads = []

        def cursor_exists(self, cursor):
            assert cursor == "expired-alert"
            self.cursor_checks += 1
            return False

        def read_after(self, cursor):
            self.reads.append(cursor)
            assert cursor is None
            return [latest]

    source = ExpiredCursorSource()
    result = JournalPoller(source, state).reconcile_latest()

    assert result.accepted is True
    assert result.transition == "reconciled_ok"
    assert source.cursor_checks == 2
    assert source.reads == [None]
    assert state.checkpoint_cursor() == "retained-ok"
    deliveries = state.delivery_records()
    assert [item["cursor"] for item in deliveries] == ["expired-alert", "retained-ok"]
    assert all(item["state"] == "pending" for item in deliveries)


def test_journal_poller_reconciliation_reannounces_same_current_status(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="expired-alert", status="alert"))
    latest = record(cursor="latest-alert", status="alert")

    class ExpiredCursorSource:
        def cursor_exists(self, cursor):
            return False

        def read_after(self, cursor):
            assert cursor is None
            return [latest]

    result = JournalPoller(ExpiredCursorSource(), state).reconcile_latest()

    assert result.transition == "reconciled_alert"
    assert [item["cursor"] for item in state.delivery_records()] == [
        "expired-alert", "latest-alert"]


def test_journal_poller_refuses_reconcile_while_checkpoint_is_retained(tmp_path):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="still-retained"))

    class RetainedCursorSource:
        def cursor_exists(self, cursor):
            assert cursor == "still-retained"
            return True

        def read_after(self, cursor):
            raise AssertionError("must not read latest state during normal recovery")

    with pytest.raises(CapacityEventError, match="journal_checkpoint_still_retained"):
        JournalPoller(RetainedCursorSource(), state).reconcile_latest()

    assert state.checkpoint_cursor() == "still-retained"
    assert [item["cursor"] for item in state.delivery_records()] == ["still-retained"]


def test_journal_poller_bootstraps_from_latest_capacity_event_only(tmp_path):
    latest = record(cursor="latest", timestamp="1761600000000000")
    runner = FakeJournalctl(json.dumps(latest) + "\n")
    source = JournalctlSource(runner=runner, max_records=5)
    state = CapacityEventState(tmp_path / "state.json")

    processed = JournalPoller(source, state).bootstrap_latest()

    assert processed[0].transition == "alert"
    query = runner.calls[0][0]
    assert "--lines=1" in query
    assert not any(arg.startswith("--after-cursor=") for arg in query)


def test_journal_poller_requires_explicit_bootstrap_when_checkpoint_is_absent(tmp_path):
    runner = FakeJournalctl(json.dumps(record(cursor="latest")) + "\n")
    state = CapacityEventState(tmp_path / "state.json")

    with pytest.raises(JournalStateUninitialized):
        JournalPoller(JournalctlSource(runner=runner), state).poll_once()
    assert runner.calls == []
    assert state.checkpoint_cursor() is None


def test_initial_ok_bootstrap_sets_baseline_without_creating_clear_delivery(tmp_path):
    latest = record(cursor="latest", status="ok")
    runner = FakeJournalctl(json.dumps(latest) + "\n")
    state = CapacityEventState(tmp_path / "state.json")

    processed = JournalPoller(JournalctlSource(runner=runner), state).bootstrap_latest()

    assert processed[0].transition is None
    assert state.checkpoint_cursor() == "latest"
    assert state.delivery_records() == []
