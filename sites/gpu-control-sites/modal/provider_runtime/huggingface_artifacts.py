"""Private, immutable Hugging Face Hub artifact publication boundary."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import importlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time
from typing import Any, Callable

from .settings import ProviderSettings


_SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_MAX_MCP_ARTIFACT_BYTES = 8 * 1024 * 1024


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class HuggingFaceArtifactStore:
    """Upload on a trusted worker and verify by immutable commit re-download.

    The returned reference is deliberately credential-free and can safely be
    persisted in a run result.  Kaggle never receives the Hub write token.
    """

    def __init__(
        self,
        settings: ProviderSettings,
        *,
        api: Any = None,
        downloader: Callable[..., str] | None = None,
        max_bytes: int = 20 * 1024 * 1024 * 1024,
    ) -> None:
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError("Hugging Face artifact size limit must be positive")
        self.settings = settings
        self.max_bytes = max_bytes
        self._default_checkpoint_downloader = api is None and downloader is None
        if api is None or downloader is None:
            hub = importlib.import_module("huggingface_hub")
            api = api or hub.HfApi(token=settings.hf_artifact_write_token)
            downloader = downloader or hub.hf_hub_download
        self.api = api
        self.downloader = downloader

    def _verify_private_revision(self, repo_id: str, revision: str, *, token: str | None = None) -> None:
        try:
            info = self.api.repo_info(
                repo_id=repo_id, repo_type="model", revision=revision,
                token=self.settings.hf_artifact_write_token if token is None else token,
            )
        except Exception as exc:
            raise RuntimeError("immutable Hugging Face artifact revision is unavailable") from exc
        if getattr(info, "private", None) is not True or getattr(info, "sha", None) != revision:
            raise RuntimeError("Hugging Face artifact revision is not exact and private")

    @staticmethod
    def _remote_path(path_in_repo: str) -> str:
        if not isinstance(path_in_repo, str) or not path_in_repo or len(path_in_repo) > 512:
            raise ValueError("Hugging Face artifact path is invalid")
        path = PurePosixPath(path_in_repo)
        if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
            raise ValueError("Hugging Face artifact path must be canonical and relative")
        if any(ord(character) < 32 or ord(character) == 127 for character in path_in_repo):
            raise ValueError("Hugging Face artifact path contains control characters")
        return str(path)

    def publish(
        self,
        artifact_path: str | Path,
        *,
        repo_id: str,
        path_in_repo: str,
        run_id: str,
        source_sha: str,
    ) -> dict[str, object]:
        if not self.settings.hf_artifact_write_token:
            raise RuntimeError("Hugging Face worker token is not configured")
        if (_REPO_RE.fullmatch(repo_id or "") is None or
                repo_id not in self.settings.hf_artifact_repositories):
            raise ValueError("Hugging Face repository is not allowlisted")
        if not isinstance(run_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", run_id) is None:
            raise ValueError("artifact run id is invalid")
        if not isinstance(source_sha, str) or _SHA40_RE.fullmatch(source_sha) is None:
            raise ValueError("artifact source SHA is invalid")
        remote_path = self._remote_path(path_in_repo)
        local_path = Path(artifact_path)
        if local_path.is_symlink() or not local_path.is_file():
            raise ValueError("artifact must be a regular non-symlink file")
        size = local_path.stat().st_size
        if size < 1 or size > self.max_bytes:
            raise ValueError("artifact size exceeds the configured bound")
        info = self.api.repo_info(
            repo_id=repo_id, repo_type="model", token=self.settings.hf_artifact_write_token,
        )
        if getattr(info, "private", None) is not True:
            raise ValueError("Hugging Face artifact repository must be private")
        base_revision = getattr(info, "sha", None)
        if not isinstance(base_revision, str) or _SHA40_RE.fullmatch(base_revision) is None:
            raise RuntimeError("Hugging Face repository did not return an immutable revision")
        checksum = _sha256(local_path)
        exists = self.api.file_exists(
            repo_id=repo_id, filename=remote_path, repo_type="model",
            revision=base_revision,
            token=self.settings.hf_artifact_write_token,
        )
        if type(exists) is not bool:
            raise RuntimeError("Hugging Face file existence result is invalid")
        if exists:
            revision = base_revision
            existing = Path(self.downloader(
                repo_id=repo_id, filename=remote_path, repo_type="model",
                revision=revision, token=self.settings.hf_artifact_write_token,
            ))
            if not existing.is_file() or _sha256(existing) != checksum:
                raise RuntimeError("immutable artifact path already contains different content")
        else:
            commit = self.api.upload_file(
                path_or_fileobj=str(local_path),
                path_in_repo=remote_path,
                repo_id=repo_id,
                repo_type="model",
                token=self.settings.hf_artifact_write_token,
                commit_message=f"gpu-control artifact {run_id}",
                # Reject a concurrent branch update rather than overwrite a
                # path created after the exact-revision existence check.
                parent_commit=base_revision,
            )
            revision = getattr(commit, "oid", None)
        if not isinstance(revision, str) or _SHA40_RE.fullmatch(revision) is None:
            raise RuntimeError("Hugging Face upload did not return an immutable revision")
        self._verify_private_revision(repo_id, revision)
        downloaded = Path(self.downloader(
            repo_id=repo_id,
            filename=remote_path,
            repo_type="model",
            revision=revision,
            token=self.settings.hf_artifact_write_token,
        ))
        if not downloaded.is_file() or _sha256(downloaded) != checksum:
            raise RuntimeError("Hugging Face artifact re-download checksum mismatch")
        self._verify_private_revision(repo_id, revision)
        return {
            "service": "huggingface_hub",
            "repo_id": repo_id,
            "repo_type": "model",
            "path_in_repo": remote_path,
            "revision": revision,
            "sha256": checksum,
            "size_bytes": size,
            "run_id": run_id,
            "source_sha": source_sha,
            "private": True,
        }

    def reconcile_checkpoint(self, *, repo_id: str, run_id: str, source_sha: str,
                             expected_sha256: str, expected_size: int) -> dict[str, object]:
        """Read and verify an existing exact checkpoint path without uploading.

        The caller must authenticate and bind the run and wait until any prior
        uploader is stopped and enforce private disk and wall-clock limits. A
        missing file or any error is not proof that an ambiguous earlier upload
        cannot later complete.
        """
        if (not self.settings.hf_artifact_write_token or not isinstance(repo_id, str) or
                _REPO_RE.fullmatch(repo_id) is None or repo_id not in self.settings.hf_artifact_repositories or
                not isinstance(run_id, str) or re.fullmatch(r'[0-9a-f]{32}', run_id) is None or
                not isinstance(source_sha, str) or _SHA40_RE.fullmatch(source_sha) is None or
                not isinstance(expected_sha256, str) or re.fullmatch(r'[0-9a-f]{64}', expected_sha256) is None or
                type(expected_size) is not int or not 1 <= expected_size <= min(self.max_bytes, 1024**3)):
            raise ValueError('invalid_checkpoint_reconciliation')
        info = self.api.repo_info(repo_id=repo_id, repo_type='model', token=self.settings.hf_artifact_write_token)
        revision = getattr(info, 'sha', None)
        if getattr(info, 'private', None) is not True or not isinstance(revision, str) or _SHA40_RE.fullmatch(revision) is None:
            raise ValueError('invalid_checkpoint_reconciliation')
        remote_path = f'runs/{run_id}/checkpoint.pt'
        downloaded = Path(self.downloader(repo_id=repo_id, filename=remote_path, repo_type='model',
            revision=revision, token=self.settings.hf_artifact_write_token)).resolve(strict=True)
        if not downloaded.is_file() or downloaded.stat().st_size != expected_size or _sha256(downloaded) != expected_sha256:
            raise RuntimeError('checkpoint_reconciliation_mismatch')
        self._verify_private_revision(repo_id, revision)
        return {'service':'huggingface_hub', 'repo_id':repo_id, 'repo_type':'model',
                'path_in_repo':remote_path, 'revision':revision, 'sha256':expected_sha256,
                'size_bytes':expected_size, 'run_id':run_id, 'source_sha':source_sha, 'private':True}

    @contextmanager
    def open_verified_checkpoint(self, reference: object, *, deadline: float, temporary_parent=None):
        """Open one immutable private checkpoint after full size/hash verification.

        The caller must derive the reference from an authenticated owned run,
        and enforce a hard deadline and bounded private download storage.
        """
        required={'service','repo_id','repo_type','path_in_repo','revision','sha256',
                  'size_bytes','run_id','source_sha','private'}
        if (not isinstance(reference,dict) or set(reference)!=required or
                not isinstance(deadline,(int,float)) or isinstance(deadline,bool) or
                not time.monotonic() < deadline <= time.monotonic()+3600):
            raise ValueError('invalid_checkpoint_reference')
        repo=reference['repo_id']; run=reference['run_id']; revision=reference['revision']
        size=reference['size_bytes']; digest=reference['sha256']; source=reference['source_sha']
        token=self.settings.hf_artifact_read_token
        if (not token or token in {self.settings.hf_artifact_write_token,self.settings.hf_space_read_token} or
                not isinstance(repo,str) or
                _REPO_RE.fullmatch(repo) is None or repo not in self.settings.hf_artifact_repositories or
                not isinstance(run,str) or re.fullmatch(r'[0-9a-f]{32}',run) is None or
                not isinstance(revision,str) or _SHA40_RE.fullmatch(revision) is None or
                not isinstance(source,str) or _SHA40_RE.fullmatch(source) is None or
                not isinstance(digest,str) or re.fullmatch(r'[0-9a-f]{64}',digest) is None or
                type(size) is not int or not 1 <= size <= min(self.max_bytes,1024**3) or
                reference['service']!='huggingface_hub' or reference['repo_type']!='model' or
                reference['private'] is not True or reference['path_in_repo']!=f'runs/{run}/checkpoint.pt'):
            raise ValueError('invalid_checkpoint_reference')
        if self._default_checkpoint_downloader:
            # Production uses a fixed, credential-isolated child with a parent
            # watchdog. The caller still needs an aggregate scratch quota.
            from owner_hf_checkpoint_download import bounded_checkpoint_download
            with bounded_checkpoint_download(reference,token=token,temporary_parent=temporary_parent,
                                             deadline=deadline) as stream:
                yield stream
            return
        self._verify_private_revision(repo,revision,token=token)
        path=Path(self.downloader(repo_id=repo,filename=reference['path_in_repo'],repo_type='model',
            revision=revision,token=token)).resolve(strict=True)
        if time.monotonic() >= deadline:
            raise TimeoutError('checkpoint_read_deadline_exceeded')
        with path.open('rb') as stream:
            info=os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size!=size:
                raise RuntimeError('checkpoint_reconciliation_mismatch')
            checksum=hashlib.sha256()
            for chunk in iter(lambda:stream.read(1024*1024),b''):
                if time.monotonic() >= deadline:
                    raise TimeoutError('checkpoint_read_deadline_exceeded')
                checksum.update(chunk)
            if checksum.hexdigest()!=digest:
                raise RuntimeError('checkpoint_reconciliation_mismatch')
            self._verify_private_revision(repo,revision,token=token)
            if time.monotonic() >= deadline:
                raise TimeoutError('checkpoint_read_deadline_exceeded')
            stream.seek(0)
            yield stream

    def read(self, reference: object, *, offset: int, max_bytes: int) -> dict[str, object]:
        """Read one verified chunk from an exact private immutable reference."""
        required = {"service", "repo_id", "repo_type", "path_in_repo", "revision",
                    "sha256", "size_bytes", "run_id", "source_sha", "private"}
        if (not isinstance(reference, dict) or
                set(reference) not in (required, required | {"artifact_id"}) or
                not self.settings.hf_artifact_write_token):
            raise ValueError("Hugging Face artifact reference is invalid")
        repo_id = reference["repo_id"]
        remote_path = self._remote_path(reference["path_in_repo"])
        revision = reference["revision"]
        checksum = reference["sha256"]
        size = reference["size_bytes"]
        run_id = reference["run_id"]
        source_sha = reference["source_sha"]
        if (reference["service"] != "huggingface_hub" or reference["repo_type"] != "model" or
                reference["private"] is not True or repo_id not in self.settings.hf_artifact_repositories or
                _REPO_RE.fullmatch(repo_id or "") is None or _SHA40_RE.fullmatch(revision or "") is None or
                not isinstance(checksum, str) or re.fullmatch(r"[0-9a-f]{64}", checksum) is None or
                not isinstance(run_id, str) or re.fullmatch(r"[0-9a-f]{32}", run_id) is None or
                not isinstance(source_sha, str) or _SHA40_RE.fullmatch(source_sha) is None or
                ("artifact_id" in reference and reference["artifact_id"] != "orbitune-output.zip") or
                remote_path != f"runs/{run_id}/orbitune-output.zip" or
                not isinstance(size, int) or isinstance(size, bool) or size < 1 or
                size > min(self.max_bytes, _MAX_MCP_ARTIFACT_BYTES) or
                not isinstance(offset, int) or isinstance(offset, bool) or offset < 0 or offset > size or
                not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or not 1 <= max_bytes <= 24_576):
            raise ValueError("Hugging Face artifact reference is invalid")
        self._verify_private_revision(repo_id, revision)
        downloaded = Path(self.downloader(
            repo_id=repo_id, filename=remote_path, repo_type="model",
            revision=revision, token=self.settings.hf_artifact_write_token,
        )).resolve(strict=True)
        if (not downloaded.is_file() or
                downloaded.stat().st_size != size or _sha256(downloaded) != checksum):
            raise RuntimeError("Hugging Face artifact re-download checksum mismatch")
        with downloaded.open("rb") as stream:
            stream.seek(offset)
            chunk = stream.read(max_bytes)
        end = offset + len(chunk)
        return {
            "artifact_id": "orbitune-output.zip", "sha256": checksum,
            "size_bytes": size, "offset": offset, "next_offset": end,
            "eof": end == size, "encoding": "base64",
            "full_file_verified": True,
            "verification_method": "exact_revision_size_and_sha256",
            "data": base64.b64encode(chunk).decode("ascii"),
        }
