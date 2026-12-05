import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
SITES = ROOT / "sites/gpu-control-sites"
LIMIT = "MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES"
LIMIT_PATTERN = re.compile(r"(?<![0-9])(?:24\s*\*\s*1024|24_576|24576)(?![0-9])")


def test_modal_chunk_readers_use_the_generated_sites_transfer_limit() -> None:
    contract = json.loads((SITES / "contracts/artifact-transfer-limit.json").read_text())
    assert contract == {"schema_version": 1, "max_chunk_bytes": 24_576}
    generated = SITES / "modal/provider_runtime/artifact_transfer_limit.py"
    assert f"{LIMIT} = {contract['max_chunk_bytes']}" in generated.read_text()

    consumers = [
        "modal/custom_training_backend.py",
        "modal/map_checkpoint.py",
        "modal/map_training_backend.py",
        "modal/provider_runtime/huggingface_artifacts.py",
    ]
    for relative_path in consumers:
        source = (SITES / relative_path).read_text()
        assert LIMIT in source, relative_path
        assert not LIMIT_PATTERN.search(source), relative_path
