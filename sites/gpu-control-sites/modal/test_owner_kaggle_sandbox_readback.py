import json
from types import SimpleNamespace

import pytest
from owner_kaggle_sandbox_readback import sandbox_readback


class FakeSandbox:
    def __init__(self, data='{"state":"ok"}', *, exit_code=0, cleanup=True):
        self.stdout = [data]
        self.exit_code = exit_code
        self.cleanup = cleanup
        self.terminated = False

    def wait(self, **_):
        pass

    def poll(self):
        return self.exit_code if self.cleanup or not self.terminated else None

    def terminate(self, **_):
        self.terminated = True


def setup(fake):
    calls = []
    modal = SimpleNamespace(Sandbox=SimpleNamespace(create=lambda *a, **kw: calls.append((a, kw)) or fake),
                            Image=SimpleNamespace(from_id=lambda value: value))
    return modal, calls


def test_readback_uses_bounded_sandbox_and_confirms_cleanup():
    fake = FakeSandbox('{"state":"ok","remaining_seconds":123}')
    modal, calls = setup(fake)
    result = sandbox_readback(modal=modal, app='app', image_id='im-12345678', secret=object(),
                              ephemeral_admin=True, options={'operation': 'quota', 'owner': 'user'})
    args, kwargs = calls[0]
    assert args == ('python', '/root/site-modal/owner_kaggle_readback_sandbox_entrypoint.py')
    assert kwargs['runtime'] == 'gvisor' and kwargs['memory'] == (512, 512) and kwargs['timeout'] == 30
    assert kwargs['env']['GPU_CONTROL_KAGGLE_EPHEMERAL_ADMIN'] == 'true'
    assert json.loads(kwargs['env']['GPU_CONTROL_READBACK_OPTIONS'])['timeout_seconds'] == 12
    assert fake.terminated and result['remaining_seconds'] == 123


@pytest.mark.parametrize('fake', [FakeSandbox('x' * 200000), FakeSandbox('{}', exit_code=1),
                                  FakeSandbox('{}', cleanup=False)])
def test_readback_rejects_unbounded_output_failure_and_unconfirmed_cleanup(fake):
    modal, _ = setup(fake)
    with pytest.raises(RuntimeError):
        sandbox_readback(modal=modal, app='app', image_id='im-12345678', secret=object(),
                         ephemeral_admin=False, options={'operation': 'quota', 'owner': 'user'})
    assert fake.terminated


def test_readback_rejects_injected_options_before_creation():
    modal, calls = setup(FakeSandbox())
    with pytest.raises(ValueError):
        sandbox_readback(modal=modal, app='app', image_id='im-12345678', secret=object(),
                         ephemeral_admin=False, options={'operation': 'quota', 'trusted_root': '/'})
    assert calls == []
