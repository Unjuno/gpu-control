import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).parents[1] / 'workloads/runpod-owner/claim_protocol.py'
spec = importlib.util.spec_from_file_location('runpod_claim_protocol', path)
protocol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protocol)


def test_signature_matches_sites_protocol():
    body = protocol.create_claim_body('a' * 32, 'b' * 64, 'c' * 64, 100, bytes([7]) * 32)
    assert body['signature'] == '6719af55cc6ec6539afdc74cbd616b9e5ecfc48cc76dfb2b6b8cc5067f552171'
    assert set(body) == {'run_id', 'worker_fingerprint', 'owner_binding_sha256', 'issued_at', 'signature'}


@pytest.mark.parametrize('time,key', [(True, bytes(32)), (0, bytes(31)), (-1, bytes(32)), (1, 'bad')])
def test_invalid_claim_is_rejected(time, key):
    with pytest.raises(ValueError):
        protocol.create_claim_body('a' * 32, 'b' * 64, 'c' * 64, time, key)
