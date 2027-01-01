from pathlib import Path
import hashlib
from types import SimpleNamespace

import pytest

from provider_runtime import Observation, ProviderSettings, bounded_text
from provider_runtime.huggingface_artifacts import HuggingFaceArtifactStore


def test_contracts_are_bounded_and_reject_unknown_states() -> None:
    assert bounded_text([b"abc", "def"], 4) == ("abcd", True)
    assert Observation("succeeded", {"ok": True}).state == "succeeded"
    with pytest.raises(ValueError, match="unsupported state"):
        Observation("unknown")


def test_provider_settings_accept_only_fixed_secret_bearing_boundaries(tmp_path: Path) -> None:
    settings = ProviderSettings(
        enable_kaggle=True,
        kaggle_api_token="kaggle-token",
        kaggle_username="UnjunoOrg",
        kaggle_staging_root=str(tmp_path / "stage"),
        kaggle_source_cache_root=str(tmp_path / "cache"),
        enable_huggingface_space=True,
        hf_space_read_token="hf-read",
        hf_artifact_write_token="hf-write",
        hf_artifact_repositories=("Unjuno/private-artifacts",),
        hf_space_allowlist=("Unjuno/private-zero-gpu",),
    )
    settings.validate()


def test_provider_settings_redacts_and_separates_secrets() -> None:
    settings = ProviderSettings(
        kaggle_api_token="kaggle-secret",
        hf_space_read_token="hf-secret",
        hf_artifact_write_token="hf-secret",
        hf_artifact_repositories=("Unjuno/artifacts",),
    )
    rendered = repr(settings)
    assert "kaggle-secret" not in rendered
    assert "hf-secret" not in rendered
    with pytest.raises(ValueError, match="must be distinct"):
        settings.validate()


def test_artifact_read_token_is_distinct_and_requires_an_allowlist() -> None:
    for settings in (
        ProviderSettings(hf_artifact_read_token='same',hf_artifact_write_token='same',
            hf_artifact_repositories=('owner/private',)),
        ProviderSettings(hf_artifact_read_token='same',hf_space_read_token='same',
            hf_artifact_repositories=('owner/private',)),
        ProviderSettings(hf_artifact_read_token='read-only'),
    ):
        with pytest.raises(ValueError): settings.validate()
        assert 'read-only' not in repr(settings)


@pytest.mark.parametrize("change", [
    {"kaggle_staging_root": "relative"},
    {"kaggle_api_token": "token with spaces"},
    {"hf_artifact_repositories": ("not-a-resource",)},
    {"hf_space_allowlist": ()},
])
def test_provider_settings_fail_closed(tmp_path: Path, change: dict) -> None:
    values = dict(
        enable_kaggle=True, kaggle_api_token="kaggle-token", kaggle_username="UnjunoOrg",
        kaggle_staging_root=str(tmp_path / "stage"), kaggle_source_cache_root=str(tmp_path / "cache"),
        enable_huggingface_space=True, hf_space_read_token="hf-read",
        hf_artifact_repositories=("Unjuno/private-artifacts",),
        hf_space_allowlist=("Unjuno/private-zero-gpu",),
    )
    values.update(change)
    with pytest.raises(ValueError):
        ProviderSettings(**values).validate()


def test_private_artifact_read_verifies_full_file_before_returning_chunk(tmp_path: Path) -> None:
    payload = b"verified-private-artifact"
    blob = tmp_path / "hub-cache-blob"
    blob.write_bytes(payload)
    artifact = tmp_path / "orbitune-output.zip"
    artifact.symlink_to(blob)
    revision = "a" * 40
    run_id = "b" * 32
    settings = ProviderSettings(
        hf_artifact_write_token="hf-write",
        hf_artifact_repositories=("Unjuno/private-artifacts",),
    )
    api = SimpleNamespace(repo_info=lambda **_kwargs: SimpleNamespace(private=True, sha=revision))
    store = HuggingFaceArtifactStore(
        settings, api=api, downloader=lambda **_kwargs: str(artifact), max_bytes=1024)
    reference = {
        "service": "huggingface_hub", "repo_id": "Unjuno/private-artifacts",
        "repo_type": "model", "path_in_repo": f"runs/{run_id}/orbitune-output.zip",
        "revision": revision, "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload), "run_id": run_id, "source_sha": "c" * 40,
        "private": True,
    }

    chunk = store.read(reference, offset=9, max_bytes=7)

    assert chunk["artifact_id"] == "orbitune-output.zip"
    assert chunk["next_offset"] == 16
    assert chunk["eof"] is False
    assert chunk["sha256"] == reference["sha256"]
    assert chunk["full_file_verified"] is True
    assert chunk["verification_method"] == "exact_revision_size_and_sha256"
    broken = {**reference, "sha256": "d" * 64}
    with pytest.raises(RuntimeError, match="checksum mismatch"):
        store.read(broken, offset=0, max_bytes=7)


def test_checkpoint_reconciliation_is_read_only_and_binds_full_immutable_file(tmp_path: Path) -> None:
    payload=b'large checkpoint'; blob=tmp_path/'blob'; blob.write_bytes(payload)
    revision='a'*40; run='b'*32; source='c'*40; checksum=hashlib.sha256(payload).hexdigest()
    requests=[]
    class Api:
        def repo_info(self,**kwargs):
            requests.append(('info',kwargs.get('revision')))
            return SimpleNamespace(private=True,sha=revision)
        def upload_file(self,**_kwargs): pytest.fail('reconciliation must never upload')
    def download(**kwargs):
        requests.append(('download',kwargs['revision'],kwargs['filename']))
        return str(blob)
    store=HuggingFaceArtifactStore(ProviderSettings(hf_artifact_write_token='test-only',
        hf_artifact_repositories=('Unjuno/private-artifacts',)),api=Api(),downloader=download,max_bytes=1024)
    args=dict(repo_id='Unjuno/private-artifacts',run_id=run,source_sha=source,
              expected_sha256=checksum,expected_size=len(payload))
    receipt=store.reconcile_checkpoint(**args)
    assert receipt['revision']==revision and receipt['private'] is True
    assert receipt['path_in_repo']==f'runs/{run}/checkpoint.pt'
    assert requests == [('info',None),('download',revision,f'runs/{run}/checkpoint.pt'),('info',revision)]
    for invalid in ({'expected_sha256':'d'*64}, {'expected_size':len(payload)+1}):
        with pytest.raises(RuntimeError,match='checkpoint_reconciliation_mismatch'):
            store.reconcile_checkpoint(**{**args,**invalid})
    for invalid in ({'repo_id':'other/private'}, {'run_id':'../escape'}, {'expected_size':1025}):
        with pytest.raises(ValueError,match='invalid_checkpoint_reconciliation'):
            store.reconcile_checkpoint(**{**args,**invalid})
    store.api.repo_info=lambda **_kwargs:SimpleNamespace(private=False,sha=revision)
    with pytest.raises(ValueError,match='invalid_checkpoint_reconciliation'):
        store.reconcile_checkpoint(**args)
    store.api.repo_info=lambda **kwargs:SimpleNamespace(private=True,sha=('e'*40 if kwargs.get('revision') else revision))
    with pytest.raises(RuntimeError,match='revision is not exact and private'):
        store.reconcile_checkpoint(**args)


def test_artifact_publication_does_not_overwrite_a_concurrent_commit(tmp_path: Path) -> None:
    checkpoint=tmp_path/'checkpoint.pt'; checkpoint.write_bytes(b'checkpoint')
    original='a'*40; concurrent='b'*40; run='c'*32
    class Api:
        head=original
        def repo_info(self, **_kwargs):
            return SimpleNamespace(private=True,sha=self.head)
        def file_exists(self, **kwargs):
            assert kwargs['revision']==original
            # Another writer creates the same path after the snapshot.
            self.head=concurrent
            return False
        def upload_file(self, **kwargs):
            assert kwargs['parent_commit']==original
            if kwargs['parent_commit'] != self.head:
                raise RuntimeError('concurrent commit')
            pytest.fail('must not overwrite the concurrent artifact')
    store=HuggingFaceArtifactStore(ProviderSettings(hf_artifact_write_token='test-only',
        hf_artifact_repositories=('Unjuno/private-artifacts',)),api=Api(),
        downloader=lambda **_kwargs:pytest.fail('no upload should be verified'),max_bytes=1024)
    with pytest.raises(RuntimeError,match='concurrent commit'):
        store.publish(checkpoint,repo_id='Unjuno/private-artifacts',
            path_in_repo=f'runs/{run}/checkpoint.pt',run_id=run,source_sha='d'*40)
