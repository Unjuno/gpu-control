# Unreleased candidate. The handler refuses jobs until trusted durable claim
# and artifact-store callbacks are wired; building an image does not enable it.
FROM nvidia/cuda:12.8.1-base-ubuntu24.04@sha256:133c78a0575303be34164d0b90137a042172bdf60696af01a3c424ab402d86e2 AS base

ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends bubblewrap ca-certificates libgomp1 libseccomp2 python3 python3-pip python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/gpu-control/venv

FROM base AS tensor-build
COPY workloads/runpod-owner/build_tensor_kernels.py workloads/runpod-owner/tensor_kernels.cu /build/
RUN printf '%s\n' 'nvidia-cuda-nvrtc-cu12==12.8.93 --hash=sha256:a7756528852ef889772a84c6cd89d41dfa74667e24cca16bb31f8f061e3e9994' > /build/nvrtc.lock \
    && /opt/gpu-control/venv/bin/python -m pip install --no-cache-dir --only-binary=:all: --no-deps --require-hashes -r /build/nvrtc.lock \
    && /opt/gpu-control/venv/bin/python -I /build/build_tensor_kernels.py /kernels

FROM base AS worker
COPY workloads/runpod-owner/requirements.txt /tmp/runpod-requirements.txt
RUN /opt/gpu-control/venv/bin/python -m pip install --no-cache-dir --require-hashes \
      --only-binary=:all: -r /tmp/runpod-requirements.txt \
    && rm /tmp/runpod-requirements.txt

COPY workloads/runpod-owner/isolated_runner.py workloads/runpod-owner/owner_bootstrap.py workloads/runpod-owner/serverless_handler.py workloads/runpod-owner/claim_protocol.py workloads/runpod-owner/claim_transport.py workloads/runpod-owner/artifact_transport.py workloads/runpod-owner/input_transport.py workloads/runpod-owner/control_transport.py /opt/gpu-control/
COPY sites/gpu-control-sites/modal/owner_source_bundle.py sites/gpu-control-sites/modal/custom_training_source.py /opt/gpu-control/
COPY --from=tensor-build /kernels /opt/gpu-control/kernels
COPY workloads/hf-owner/child_policy.py workloads/hf-owner/tensor_broker.py workloads/hf-owner/tensor_client.py workloads/hf-owner/tensor_worker.py /opt/gpu-control/
COPY workloads/runpod-owner/cuda_tensor_broker.py workloads/runpod-owner/runpod_tensor.py /opt/gpu-control/
RUN chmod 0444 /opt/gpu-control/owner_bootstrap.py

WORKDIR /opt/gpu-control
ENTRYPOINT ["/opt/gpu-control/venv/bin/python", "/opt/gpu-control/serverless_handler.py"]
