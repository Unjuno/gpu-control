"""Keep owner-training cleanup compatibility reads away from write paths."""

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


def test_legacy_training_cleanup_field_is_confined_to_read_normalizers() -> None:
    legacy_readers = set()
    provider_resource_cleanup_calls = []
    for path in _production_sources():
        source = path.read_text(encoding="utf-8")
        if path == MODAL_ROOT / "provider_adapter_core.py":
            provider_resource_cleanup_calls.extend(re.findall(r"\.cleanup\b[^\n]*", source))
            source = re.sub(r"\.cleanup\b[^\n]*", "", source)
        if LEGACY_FIELD_ACCESS.search(source):
            legacy_readers.add(path.relative_to(SITES_ROOT).as_posix())

    assert legacy_readers == {
        "modal/custom_training_lifecycle.py",
        "worker/training_cleanup_state.js",
    }
    assert provider_resource_cleanup_calls == [".cleanup(handle)"]


def test_new_training_result_writes_use_only_the_canonical_cleanup_field() -> None:
    backend = (MODAL_ROOT / "custom_training_backend.py").read_text(encoding="utf-8")
    state = (WORKER_ROOT / "training_plan_state.js").read_text(encoding="utf-8")
    tools = (WORKER_ROOT / "training_tools.js").read_text(encoding="utf-8")
    persisted_fields = re.search(
        r"const PERSISTED_PROVIDER_RESULT_FIELDS = \[(.*?)\];", state, re.DOTALL
    )

    assert persisted_fields is not None
    assert '"cleanup_state"' in persisted_fields.group(1)
    assert '"cleanup"' not in persisted_fields.group(1)
    assert not re.search(r"[\"']cleanup[\"']\s*:", backend)
    assert "canonicalTrainingCleanupResult(remote)" in tools


def test_training_status_and_list_share_persisted_result_decoding() -> None:
    state = (WORKER_ROOT / "training_plan_state.js").read_text(encoding="utf-8")
    sources = (WORKER_ROOT / "training_source.js").read_text(encoding="utf-8")
    decoder = (WORKER_ROOT / "training_provider_result.js").read_text(encoding="utf-8")

    assert 'readPersistedTrainingProviderResult(row.provider_result_json)' in state
    assert 'readPersistedTrainingProviderResult(resultJson)' in sources
    assert "trainingCleanupState(result) !== \"confirmed\"" in decoder
    assert "JSON.parse(resultJson)" not in sources
    assert "function readProviderResult(" not in state


def test_training_status_and_list_share_durable_cleanup_projection() -> None:
    state = (WORKER_ROOT / "training_plan_state.js").read_text(encoding="utf-8")
    sources = (WORKER_ROOT / "training_source.js").read_text(encoding="utf-8")
    cleanup = (WORKER_ROOT / "training_cleanup_state.js").read_text(encoding="utf-8")

    assert "persistedTrainingCleanupState(row.dispatch_claimed_at, row.cleanup_confirmed_at)" in state
    assert "persistedTrainingCleanupState(run.dispatch_claimed_at, cleanup_confirmed_at)" in sources
    assert 'if (dispatchClaimedAt === null) return "not_required";' in cleanup
    assert 'return cleanupConfirmedAt !== null ? "confirmed" : "unknown";' in cleanup
