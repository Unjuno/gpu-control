import sys
import time
import os

import pytest

from custom_training_process import kaggle_cuda_environment, run_command


def test_command_runs_as_argv_without_inheriting_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("PROVIDER_SECRET", "sensitive")
    result = run_command([sys.executable, "-c", "import os; print(os.getenv('PROVIDER_SECRET', 'absent'))"],
                         tmp_path, 5)
    assert result["state"] == "succeeded"
    assert result["output"].strip() == "absent"


def test_kaggle_gpu_environment_copies_only_fixed_cuda_fields(tmp_path,monkeypatch):
    monkeypatch.setenv('PROVIDER_SECRET','must-not-leak')
    parent={'CUDA_VISIBLE_DEVICES':'0,1','LD_LIBRARY_PATH':'/tmp/untrusted:/usr/local/nvidia/lib64:/usr/local/cuda/compat',
            'PROVIDER_SECRET':'must-not-leak','LD_PRELOAD':'/tmp/injected.so'}
    gpu_env=kaggle_cuda_environment(parent)
    assert gpu_env=={'CUDA_VISIBLE_DEVICES':'0,1','LD_LIBRARY_PATH':'/usr/local/nvidia/lib64:/usr/local/cuda/compat'}
    code='import json,os;print(json.dumps({k:os.environ.get(k) for k in ["CUDA_VISIBLE_DEVICES","LD_LIBRARY_PATH","PROVIDER_SECRET","LD_PRELOAD"]}))'
    import json
    result=run_command([sys.executable,'-c',code],tmp_path,5,provider_gpu_env=gpu_env)
    assert result['state']=='succeeded'
    values=json.loads(result['output'])
    assert values['CUDA_VISIBLE_DEVICES']=='0,1' and values['PROVIDER_SECRET'] is None and values['LD_PRELOAD'] is None
    assert values['LD_LIBRARY_PATH']=='/usr/local/nvidia/lib64:/usr/local/cuda/compat'
    with pytest.raises(ValueError,match='invalid_provider_gpu_environment'):
        run_command([sys.executable,'-c','pass'],tmp_path,5,provider_gpu_env={'PROVIDER_SECRET':'bad'})
    with pytest.raises(ValueError,match='invalid_provider_gpu_environment'):
        kaggle_cuda_environment({'CUDA_VISIBLE_DEVICES':'0;bad'})


def test_kaggle_gpu_environment_preserves_provider_visibility_restrictions():
    assert kaggle_cuda_environment({'CUDA_VISIBLE_DEVICES':'-1'})=={'CUDA_VISIBLE_DEVICES':'-1'}
    assert kaggle_cuda_environment({'CUDA_VISIBLE_DEVICES':''})=={'CUDA_VISIBLE_DEVICES':''}
    assert kaggle_cuda_environment({'CUDA_VISIBLE_DEVICES':'GPU-12345678-abcd'})=={'CUDA_VISIBLE_DEVICES':'GPU-12345678-abcd'}


def test_workload_has_username_when_uid_has_no_passwd_entry(tmp_path):
    code = "import getpass, pwd; pwd.getpwuid = lambda _: (_ for _ in ()).throw(KeyError()); print(getpass.getuser())"
    result = run_command([sys.executable, "-c", code], tmp_path, 5)
    assert result["state"] == "succeeded"
    assert result["output"].strip() == "gpu-control"


def test_timeout_and_output_truncation(tmp_path):
    result = run_command([sys.executable, "-c", "import time; print('x'*100, flush=True); time.sleep(10)"],
                         tmp_path, 1, output_limit=10)
    assert result["state"] == "timeout"
    assert result["output"] == "x" * 10
    assert result["output_truncated"] is True


def test_multibyte_output_stays_within_encoded_byte_limit(tmp_path):
    result = run_command(
        [sys.executable, "-c", "import sys; sys.stdout.write('€' * 3000)"],
        tmp_path, 5, output_limit=8192)

    assert result["state"] == "succeeded"
    assert result["output_truncated"] is True
    assert len(result["output"].encode("utf-8")) <= 8192


def test_cancel_and_failure_are_distinct(tmp_path):
    start = time.monotonic()
    cancelled = run_command([sys.executable, "-c", "import time; time.sleep(10)"], tmp_path, 5,
                            cancelled=lambda: time.monotonic() - start > 0.1)
    failed = run_command([sys.executable, "-c", "raise SystemExit(7)"], tmp_path, 5)
    assert cancelled["state"] == "cancelled"
    assert failed["state"] == "failed" and failed["exit_code"] == 7


def test_invalid_command_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        run_command(["bad\x00arg"], tmp_path, 1)


def test_workload_privilege_drop_fails_closed_without_root(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    with pytest.raises(ValueError, match="cannot_drop_workload_privileges"):
        run_command([sys.executable, "-c", "pass"], tmp_path, 1, drop_privileges=True)


def test_gpu_evidence_requires_positive_trusted_sample(tmp_path):
    result = run_command([sys.executable, "-c", "import time; time.sleep(.3)"],
                         tmp_path, 2, on_poll=lambda: True)
    assert result["state"] == "succeeded"
    assert result["gpu_activity_seen"] is True


@pytest.mark.parametrize('row, positive', [
    (b'0 123 C 11 0 0 python', True), (b'0 124 C 88 0 0 python', False),
    (b'0 123 C 0 90 0 python', False), (b'0 123 C - 88 0 python', False),
    (b'0 123 C 101 0 0 python', False), (b'0 123 G 90 0 0 app', False),
])
def test_kaggle_sm_requires_exact_compute_pid(row, positive):
    from custom_training_process import _positive_process_sm
    assert _positive_process_sm(b'# gpu pid type sm mem\n' + row, 123) is positive


def test_kaggle_sm_monitor_no_provider_environment(monkeypatch):
    import threading
    import custom_training_process as module
    from types import SimpleNamespace
    def sample(argv, **opts):
        assert argv == ['/usr/bin/nvidia-smi', 'pmon', '-s', 'u', '-c', '1']
        assert opts['env'] == {'LC_ALL':'C'} and opts['cwd'] == '/' and opts['timeout'] == 2
        return SimpleNamespace(returncode=0, stdout=b'0 123 C 5 0 python')
    monkeypatch.setattr(module.subprocess, 'run', sample)
    seen = threading.Event()
    module._observe_kaggle_sm(SimpleNamespace(pid=123, poll=lambda: None), threading.Event(), seen)
    assert seen.is_set()
