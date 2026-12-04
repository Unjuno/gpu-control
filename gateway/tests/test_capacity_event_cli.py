"""Command-line contract tests for the capacity-event bridge."""

import json
from pathlib import Path
import sys

DEPLOY = Path(__file__).resolve().parents[1] / "deploy"
sys.path.insert(0, str(DEPLOY))

from capacity_event_state import CapacityEventState, JournalctlSource
from capacity_event_bridge import main as capacity_bridge_main
from capacity_event_test_support import FakeJournalctl, record



def test_capacity_bridge_cli_reports_explicit_reconciliation(tmp_path, capsys):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="expired", status="alert"))
    latest = record(cursor="current", timestamp="1761600000000001", status="ok")
    runner = FakeJournalctl(
        json.dumps({"__CURSOR": "another-retained-cursor"}) + "\n",
        json.dumps(latest) + "\n",
        json.dumps({"__CURSOR": "another-retained-cursor"}) + "\n",
    )
    source = JournalctlSource(runner=runner)

    result = capacity_bridge_main(
        ["--reconcile-latest", "--state-path", str(tmp_path / "state.json")],
        source_factory=lambda: source,
        state_factory=lambda _path: state,
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["reconciled"] is True
    assert output["reconciled_status"] == "ok"
    assert output["health"]["pending"] == 2


def test_capacity_bridge_health_cli_is_journal_free_and_redacted(tmp_path, capsys):
    state = CapacityEventState(tmp_path / "state.json")
    state.accept(record(cursor="private-cursor-value", status="alert"))

    def unexpected_journal_access():
        raise AssertionError("health query must not access journald")

    result = capacity_bridge_main(
        ["--show-health", "--state-path", str(tmp_path / "state.json")],
        source_factory=unexpected_journal_access,
        state_factory=lambda _path: state,
    )

    output_text = capsys.readouterr().out
    output = json.loads(output_text)
    assert result == 0
    assert output["health"]["initialized"] is True
    assert output["health"]["pending"] == 1
    assert "private-cursor-value" not in output_text
    assert "below_minimum_free_bytes" not in output_text


def test_capacity_bridge_health_cli_redacts_corrupt_state_errors(tmp_path, capsys):
    state_path = tmp_path / "state.json"
    state_path.write_text("{invalid json", encoding="utf-8")
    state_path.chmod(0o600)

    def unexpected_journal_access():
        raise AssertionError("health query must not access journald")

    result = capacity_bridge_main(
        ["--show-health", "--state-path", str(state_path)],
        source_factory=unexpected_journal_access,
        state_factory=lambda path: CapacityEventState(path),
    )

    captured = capsys.readouterr()
    assert result == 1
    assert captured.out == ""
    assert captured.err.strip() == "capacity_bridge_result=journal_or_state_error"
    assert str(state_path) not in captured.err
    assert "invalid json" not in captured.err


def test_capacity_bridge_cli_requires_explicit_bootstrap_and_hides_cursor(tmp_path, capsys):
    latest = record(cursor="private-journal-cursor")
    runner = FakeJournalctl(json.dumps(latest) + "\n")

    result = capacity_bridge_main(
        ["--bootstrap-latest", "--state-path", str(tmp_path / "bridge.json")],
        source_factory=lambda: JournalctlSource(runner=runner),
    )

    output = capsys.readouterr().out
    assert result == 0
    assert '"initialized":true' in output
    assert '"pending":1' in output
    assert "private-journal-cursor" not in output
    assert '"event"' not in output


def test_capacity_bridge_cli_refuses_implicit_bootstrap(tmp_path, capsys):
    runner = FakeJournalctl(json.dumps(record()) + "\n")

    result = capacity_bridge_main(
        ["--poll-once", "--state-path", str(tmp_path / "bridge.json")],
        source_factory=lambda: JournalctlSource(runner=runner),
    )

    output = capsys.readouterr()
    assert result == 4
    assert "capacity_bridge_result=bootstrap_required" in output.err
    assert runner.calls == []
