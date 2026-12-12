# Unreleased candidate. The handler refuses jobs until trusted durable claim
# and artifact-store callbacks are wired; building an image does not enable it.
FROM nvidia/cuda:12.8.1-base-ubuntu24.04@sha256:133c78a0575303be34164d0b90137a042172bdf60696af01a3c424ab402d86e2

ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update -qq \
    && apt-get install -y --no-install-recommends bubblewrap ca-certificates libgomp1 python3 python3-pip python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/gpu-control/venv

COPY workloads/runpod-owner/requirements.txt /tmp/runpod-requirements.txt
RUN /opt/gpu-control/venv/bin/python -m pip install --no-cache-dir --require-hashes \
      --only-binary=:all: -r /tmp/runpod-requirements.txt \
    && rm /tmp/runpod-requirements.txt

COPY workloads/runpod-owner/isolated_runner.py workloads/runpod-owner/owner_bootstrap.py workloads/runpod-owner/serverless_handler.py workloads/runpod-owner/claim_protocol.py workloads/runpod-owner/claim_transport.py workloads/runpod-owner/artifact_transport.py workloads/runpod-owner/input_transport.py workloads/runpod-owner/control_transport.py /opt/gpu-control/
COPY sites/gpu-control-sites/modal/owner_source_bundle.py sites/gpu-control-sites/modal/custom_training_source.py /opt/gpu-control/
RUN chmod 0444 /opt/gpu-control/owner_bootstrap.py

WORKDIR /opt/gpu-control
ENTRYPOINT ["/opt/gpu-control/venv/bin/python", "/opt/gpu-control/serverless_handler.py"]
