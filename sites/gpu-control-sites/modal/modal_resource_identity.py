"""Names that bind the owner-training route to persistent Modal resources."""

OWNER_TRAINING_PROVIDER_RESOURCE_ID = "gpu-control-provider-adapter/owner_training"
OWNER_TRAINING_APP_NAME = OWNER_TRAINING_PROVIDER_RESOURCE_ID.split("/", 1)[0]

PROVIDER_ADAPTER_DATA_VOLUME_NAME = "gpu-control-provider-adapter-data"
OWNER_TRAINING_SOURCE_VOLUME_NAME = "gpu-control-owner-training-source"
OWNER_TRAINING_CHECKPOINT_VOLUME_NAME = "gpu-control-owner-training-checkpoints"
PROVIDER_ADAPTER_NONCE_STORE_NAME = "gpu-control-provider-adapter-nonces"
PROVIDER_ADAPTER_SUBMISSION_STORE_NAME = "gpu-control-provider-adapter-submissions"
PROVIDER_WORKER_SECRET_NAME = "gpu-control-worker"
PROVIDER_ADAPTER_AUTH_SECRET_NAME = "gpu-control-provider-adapter-auth"
