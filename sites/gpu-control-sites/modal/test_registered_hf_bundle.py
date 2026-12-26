"""Compatibility and size checks for the private Kaggle-to-ZeroGPU archive."""
import ast
import json
import os
from pathlib import Path
import stat
import struct
import warnings
import zipfile

import pytest


@pytest.fixture
def reader():
    # Import only the artifact reader from the standalone Space, without
    # starting Gradio, importing a model or allocating a GPU.
    path = Path(__file__).parent / 'provider_runtime/workloads/orbitune-zero-gpu-eval/app.py'
    body = [n for n in ast.parse(path.read_text()).body
            if (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                and n.targets[0].id.startswith("MAX_")) or
            (isinstance(n, ast.FunctionDef) and n.name == "_read_training_bundle")]
    scope = dict(json=json, os=os, Path=Path, stat=stat, struct=struct, zipfile=zipfile)
    exec(compile(ast.Module(body=body, type_ignores=[]), str(path), "exec"), scope)
    return scope["_read_training_bundle"]


def bundle(tmp_path, *, method=zipfile.ZIP_STORED, mode=0o100600, duplicate=False, changes=None):
    path = tmp_path / 'orbitune-output.zip'
    values = {'result.json': b'{"status":"succeeded","exit_status":0,"steps":100}',
              'training-config.json': b'{}', 'evaluation.json': b'{}', 'checkpoint.pt': b'checkpoint'}
    values.update(changes or {})
    with zipfile.ZipFile(path, 'w') as archive:
        for name in sorted(values) + (["result.json"] if duplicate else []):
            info = zipfile.ZipInfo("gpu-control-output/" + name, (1980, 1, 1, 0, 0, 0))
            info.external_attr = mode << 16
            info.compress_type = method
            archive.writestr(info, values[name])
    return path


def test_exact_publisher_format_and_bounded_read_only(tmp_path, reader, monkeypatch):
    archive = bundle(tmp_path, changes={"evaluation.json": b" " * (1024 * 1024 - 2) + b"{}"})
    original = zipfile.ZipExtFile.read
    def bounded(member, n=-1):
        assert 0 < n <= 1024 * 1024 + 1
        return original(member, n)
    monkeypatch.setattr(zipfile.ZipExtFile, "read", bounded)
    checkpoint, result = reader(archive)
    assert checkpoint == b'checkpoint' and result['steps'] == 100


@pytest.mark.parametrize('options', [
    {'duplicate': True}, {'method': zipfile.ZIP_DEFLATED}, {'mode': 0o120600}, {'mode': 0o040700},
    {'mode': 0o010600}, {'changes': {'checkpoint.pt': b''}},
    *[{'changes': {name: b'x' * (1024 * 1024 + 1)}} for name in
      ('result.json', 'evaluation.json', 'training-config.json')],
])
def test_reject_before_reading_any_member(tmp_path, reader, monkeypatch, options):
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='Duplicate name:', category=UserWarning)
        archive = bundle(tmp_path, **options)
    monkeypatch.setattr(zipfile.ZipFile, 'open', lambda *a, **k: pytest.fail("untrusted member opened"))
    with pytest.raises(ValueError, match="ARTIFACT_"):
        reader(archive)


@pytest.mark.parametrize('change', [b'{}', b'null', b'{"status":"failed","exit_status":0,"steps":100}'])
def test_failed_or_incomplete_result_not_accepted(tmp_path, reader, change):
    with pytest.raises(ValueError, match="ARTIFACT_RESULT_INVALID"):
        reader(bundle(tmp_path, changes={'result.json': change}))


def test_checkpoint_limit_applies_before_open(tmp_path, reader, monkeypatch):
    archive = bundle(tmp_path)
    monkeypatch.setitem(reader.__globals__, "MAX_CHECKPOINT_BYTES", 8)
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda *a, **k: pytest.fail("untrusted member opened"))
    with pytest.raises(ValueError, match="ARTIFACT_MEMBER_INVALID"):
        reader(archive)
