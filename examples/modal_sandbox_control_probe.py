"""CPU-only trusted controller and network-blocked disposable Sandbox."""
import json
import modal
app=modal.App('gpu-control-sandbox-control-probe')
image=modal.Image.debian_slim(python_version='3.12')

@app.function(image=image,cpu=0.125,memory=128,timeout=30,single_use_containers=True)
def check():
    sandbox=None
    result={'gpu_started':False,'sandbox':'not_created','cleanup':'unknown'}
    try:
        sandbox=modal.Sandbox.create('python','-c','pass',app=app,image=image,
            cpu=0.125,memory=128,timeout=10,block_network=True)
        result['sandbox']='created'
        result['exit_code']=sandbox.wait(raise_on_termination=False)
        sandbox.terminate(wait=True)
        result['cleanup']='confirmed' if type(sandbox.poll()) is int else 'unknown'
    except Exception as exc:
        result['error_type']=type(exc).__name__
    finally:
        if sandbox is not None and result['cleanup']!='confirmed':
            try: sandbox.terminate(wait=True)
            except Exception: pass
    return result

@app.local_entrypoint()
def main(): print(json.dumps(check.remote(),sort_keys=True))
