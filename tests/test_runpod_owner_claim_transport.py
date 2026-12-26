import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / 'workloads/runpod-owner'))
from claim_transport import OwnerClaimTransport, _CLAIM_URL


def test_concurrent_or_ambiguous_claims_are_never_retried():
    sent = []
    worker = OwnerClaimTransport(bytes([7]) * 32)
    def send(body):
        sent.append(body)
        return False  # A timeout could have consumed the remote claim.
    with patch.object(OwnerClaimTransport, '_send_once', side_effect=send):
        async def invoke():
            return await asyncio.gather(*(worker('a'*32, 'b'*64, 'c'*64) for _ in range(3)))
        assert asyncio.run(invoke()) == [False, False, False]
    assert len(sent) == 1
    assert set(sent[0]) == {'run_id','worker_fingerprint','owner_binding_sha256','issued_at','signature'}
    assert worker._key == bytes(32)


def test_transport_accepts_only_exact_small_success_response():
    class Response:
        status = 200
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self, limit): return self.body[:limit]
    class Opener:
        def __init__(self, body): self.body = body
        def open(self, request, timeout):
            assert request.full_url == _CLAIM_URL and request.method == 'POST' and timeout == 10
            assert json.loads(request.data) == {'example': 1}
            return Response(self.body)
    for body, expected in [(b'{"accepted":true}', True), (b'{"accepted":false}', False),
                           (b'{"accepted":true,"extra":1}', False),
                           (b'{"accepted":false,"accepted":true}', False), (b' '*1025, False)]:
        with patch('claim_transport.urllib.request.build_opener', return_value=Opener(body)):
            assert OwnerClaimTransport._send_once({'example': 1}) is expected
