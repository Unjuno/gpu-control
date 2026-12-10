from pathlib import Path
from types import SimpleNamespace

from build_owner_training_image import RUNTIME_FILES, owner_training_image


def test_image_contains_only_fixed_runtime_files():
    calls = []

    class Image:
        @staticmethod
        def debian_slim(**kwargs):
            calls.append(("base", kwargs))
            return Image()

        def apt_install(self, *packages):
            calls.append(("apt", packages))
            return self

        def add_local_file(self, source, **kwargs):
            calls.append(("file", Path(source).name, kwargs))
            return self

    owner_training_image(SimpleNamespace(Image=Image))
    assert calls[:2] == [("base", {"python_version": "3.12"}), ("apt", ("git",))]
    assert [call[1] for call in calls[2:]] == list(RUNTIME_FILES)
    assert all(call[2] == {"remote_path": f"/opt/gpu-control/{call[1]}", "copy": True}
               for call in calls[2:])
