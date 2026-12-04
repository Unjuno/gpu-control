from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType


def _load_app(monkeypatch):
    class FakeBlock:
        def click(self, *_args, **_kwargs):
            return None

    class FakeBlocks:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def __getattr__(self, _name):
            return lambda *_args, **_kwargs: FakeBlock()

    gradio = ModuleType("gradio")
    gradio.Error = type("GradioError", (Exception,), {})
    gradio.Blocks = FakeBlocks
    gradio.Markdown = lambda *_args, **_kwargs: FakeBlock()
    gradio.Textbox = lambda *_args, **_kwargs: FakeBlock()
    gradio.JSON = lambda *_args, **_kwargs: FakeBlock()
    gradio.Button = lambda *_args, **_kwargs: FakeBlock()

    spaces = ModuleType("spaces")
    spaces.GPU = lambda **_kwargs: lambda function: function
    torch = ModuleType("torch")
    torch.Tensor = object
    torch.device = lambda name: name
    hub = ModuleType("huggingface_hub")
    hub.hf_hub_download = lambda **_kwargs: None
    orbitune = ModuleType("orbitune")
    orbitune.__path__ = []
    model = ModuleType("orbitune.model")
    model.OrbituneGPT = type("OrbituneGPT", (), {})

    for name, value in {
        "gradio": gradio, "spaces": spaces, "torch": torch,
        "huggingface_hub": hub, "orbitune": orbitune, "orbitune.model": model,
    }.items():
        monkeypatch.setitem(sys.modules, name, value)

    path = (Path(__file__).parent / "provider_runtime" / "workloads" /
            "orbitune-zero-gpu-eval" / "app.py")
    spec = importlib.util.spec_from_file_location("_test_zero_gpu_space_app", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_space_receipt_is_unknown_and_cancel_is_explicitly_unsupported(monkeypatch):
    app = _load_app(monkeypatch)
    request_id = f"{'a' * 32}-{'b' * 12}"

    assert app.status(request_id) == {"request_id": request_id, "state": "unknown"}
    assert app.cancel(request_id) == {"request_id": request_id, "state": "unsupported"}

    result = {"request_id": request_id, "state": "succeeded"}
    app._RESULTS[request_id] = result
    assert app.status(request_id) is result
    assert app.cancel(request_id) == {"request_id": request_id, "state": "unsupported"}
