"""ZeroGPU child-process diagnostic; this does not sandbox arbitrary code."""
import json
import subprocess
import sys

import gradio as gr
import spaces


@spaces.GPU(duration=30)
def gpu_diagnostic():
    source = ('import json, torch; x=torch.ones((512,512),device="cuda"); '
              'y=(x@x).sum().item(); torch.cuda.synchronize(); '
              'print(json.dumps({"state":"succeeded","device":torch.cuda.get_device_name(0),'
              '"gpu_used":True,"checksum":y,"purpose":"isolated subprocess diagnostic"}))')
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp",
           "LOGNAME": "gpu-control", "PYTHONUNBUFFERED": "1"}
    try:
        child = subprocess.run([sys.executable, "-I", "-c", source], env=env,
                               capture_output=True, text=True, timeout=20, check=False)
        if child.returncode != 0:
            return {"state": "failed", "stage": "subprocess", "exit_code": child.returncode}
        return json.loads(child.stdout)
    except Exception as exc:
        return {"state": "failed", "stage": "subprocess", "error_type": type(exc).__name__}


with gr.Blocks() as demo:
    gr.Markdown("# GPU Control — private ZeroGPU diagnostic\n"
                "Checks a clean subprocess. This is not the repository execution service.")
    button = gr.Button("Run GPU diagnostic")
    output = gr.JSON()
    button.click(gpu_diagnostic, outputs=output)

demo.launch()
