"""Private ZeroGPU diagnostic; this is not an owner-repository executor."""
import gradio as gr
import spaces
import torch


@spaces.GPU(duration=20)
def gpu_diagnostic():
    if not torch.cuda.is_available():
        return {"state": "failed", "reason": "GPU_NOT_AVAILABLE"}
    x = torch.ones((512, 512), device="cuda")
    result = (x @ x).sum().item()
    torch.cuda.synchronize()
    return {"state": "succeeded", "device": torch.cuda.get_device_name(0),
            "gpu_used": True, "checksum": result, "purpose": "diagnostic only"}


with gr.Blocks() as demo:
    gr.Markdown("# GPU Control — private ZeroGPU diagnostic\n"
                "Checks a real GPU. This is not the repository execution service.")
    button = gr.Button("Run GPU diagnostic")
    output = gr.JSON()
    button.click(gpu_diagnostic, outputs=output)

demo.launch()
