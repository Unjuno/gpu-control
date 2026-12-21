# Restricted tensor evaluation for ZeroGPU

This is an offline integration candidate. No Space or MCP endpoint accepts
these requests yet. The existing private Space exercise covers the child
policy with dummy data only.

The trusted GPU parent accepts framed numeric requests on two dedicated
pipes. It holds all device handles and accepts no Python object, model file,
serialized graph, arbitrary method name or user-selected device. Each evaluation
gets a fresh handle table. The child starts with an empty environment and
installs the Linux filesystem and syscall policies before reading its entrypoint.

A repository can implement an evaluation entrypoint using the bundled client.
A small example of unscaled self-attention follows.

```python
import struct
from tensor_client import matrix

x = matrix(2, 2, struct.pack('<4f', 1, 2, 3, 4))
attention = (x @ x.transpose()).softmax()
values = struct.unpack('<4f', (attention @ x).read())
```

Reserve standard input and output for the protocol. Write metrics to the
declared scratch files. The client supports rank-two little-endian float32
matrices, matrix multiplication, transpose, addition and multiplication
(including row broadcast), GELU, SiLU, layer normalization and softmax.
Release handles explicitly. This API does not transparently run PyTorch
repositories, custom CUDA kernels, or arbitrary dependency installers.

Before deployment the caller must verify the exact source and manifest, use
private link-free staging with bounded storage, enforce CPU and memory limits
and an external hard deadline covering the entire GPU process, validate
outputs independently and bind them to the same owner and run. A synchronized
matrix product is evidence of a device operation only. It does not authenticate
model metrics or prove provider cleanup. Never use the test backend for a live
receipt. Do not enable paid fallback.

`verified_evaluation.evaluate_verified_input` is the trusted staging entry.
It reuses the Sites adapter's owner-plan binding, source bundle, checkpoint,
output and wheel verification helpers. Supply only a descriptor from an
authenticated stager. The caller must independently bind its digest to the
authorized run and require the current private Space revision. Only locked
zip-importable py3-none-any wheels are accepted. No pip installer runs in
the parent. A checkpoint is exposed as read-only bytes via
`GPU_CONTROL_INPUT_CHECKPOINT`. The child writes metrics in
`GPU_CONTROL_CHECKPOINT_DIR`. The receiver must verify the report against
the actual files. GPU-operation evidence remains separate from this report.
The evaluation helper has no public listener or credentials.

The private host calls `space_parent.receive_staged` after verifying quota,
isolation and the input descriptor. The host supplies the observed revision
independently of the request. A saved receipt is returned before staging.
The one-time Sites grant precedes scheduling. Only the staged paths, entry,
arguments and time limits cross the decorated ZeroGPU boundary. The parent
and worker require a shared private filesystem and monotonic clock. Verify
these assumptions in the deployed Space before enabling admission.
A timeout with no durable receipt stays unknown, even after local files
disappear. Reconcile the original run without issuing another GPU request.
