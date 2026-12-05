"""Keep cleanup compatibility in explicit parsers and writes canonical."""

from __future__ import annotations

import re

from _architecture_support import REPOSITORY_ROOT


SITES_ROOT = REPOSITORY_ROOT / "sites" / "gpu-control-sites"
WORKER_ROOT = SITES_ROOT / "worker"
MODAL_ROOT = SITES_ROOT / "modal"
LEGACY_FIELD_ACCESS = re.compile(r"[\"']cleanup[\"']|\.cleanup\b")


def _production_sources():
    yield from (path for path in WORKER_ROOT.rglob("*.js") if not path.name.endswith(".test.js"))
    yield from (path for path in MODAL_ROOT.rglob("*.py") if not path.name.startswith("test_"))


def test_legacy_training_cleanup_field_is_confined_to_read_boundaries() -> None:
    legacy_readers = set()
    provider_resource_cleanup_calls = []
    for path in _production_sources():
        source = path.read_text(encoding="utf-8")
        if path == MODAL_ROOT / "provider_adapter_observation.py":
            provider_resource_cleanup_calls.extend(re.findall(r"\.cleanup\b[^\n]*", source))
            source = re.sub(r"\.cleanup\b[^\n]*", "", source)
        if LEGACY_FIELD_ACCESS.search(source):
            legacy_readers.add(path.relative_to(SITES_ROOT).as_posix())

    assert legacy_readers == {
        "modal/custom_training_lifecycle.py",
        "worker/delegated_experiment_operations.js",
        "worker/training_cleanup_state.js",
        "worker/training_provider_observations.js",
    }
    assert provider_resource_cleanup_calls == [".cleanup(handle)"]


def test_new_training_result_persistence_uses_one_cleanup_field() -> None:
    writer = (WORKER_ROOT / "training_provider_observations.js").read_text(encoding="utf-8")
    tools = (WORKER_ROOT / "training_tool_reconciliation.js").read_text(encoding="utf-8")
    persisted_fields = re.search(
        r"const PERSISTED_PROVIDER_RESULT_FIELDS = \[(.*?)\];", writer, re.DOTALL
    )

    assert persisted_fields is not None
    assert '"cleanup_state"' in persisted_fields.group(1)
    assert '"cleanup"' not in persisted_fields.group(1)
    assert 'cleanup_state: "confirmed"' in tools
    assert 'cleanup: "confirmed"' not in tools
    assert "delete bounded.cleanup;" in writer


def test_training_status_and_list_share_one_persisted_projection() -> None:
    state = (WORKER_ROOT / "training_plan_state.js").read_text(encoding="utf-8")
    sources = (WORKER_ROOT / "training_source.js").read_text(encoding="utf-8")
    projection = (WORKER_ROOT / "training_run_projection.js").read_text(encoding="utf-8")

    assert "projectTrainingRun(row, now)" in state
    assert "projectTrainingRun(row, now)" in sources
    assert "readTrainingEvidence(row.provider_result_json, TERMINAL_TRAINING_STATES)" in projection
    assert "readTrainingEvidence(row.provider_observation_json, OBSERVABLE_STATES)" in projection
    assert projection.count("function readTrainingEvidence(") == 1
    assert "const { cleanup: legacyCleanup, ...canonicalResult }" in projection


def test_training_status_and_list_share_durable_cleanup_projection() -> None:
    state = (WORKER_ROOT / "training_plan_state.js").read_text(encoding="utf-8")
    sources = (WORKER_ROOT / "training_source.js").read_text(encoding="utf-8")
    projection = (WORKER_ROOT / "training_run_projection.js").read_text(encoding="utf-8")

    assert "projectTrainingRun(row, now)" in state
    assert "projectTrainingRun(row, now)" in sources
    assert "row.cleanup_confirmed_at !== null" in projection
    assert 'cleanup_state: cleanupState' in projection
