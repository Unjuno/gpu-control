"""Explicit files allowed in the provider adapter image.

Do not add secrets or runtime state here. New runtime dependencies need a
reviewed manifest change and the import-closure test must keep passing.
"""
from pathlib import Path, PurePosixPath

ROOT_MODULES = (
    'owner_hf_channel.py', 'owner_hf_capacity.py', 'owner_hf_billing.py', 'owner_hf_review.py',
    'canonical_json.py', 'custom_training_backend.py', 'custom_training_dependencies.py',
    'custom_training_fetch.py', 'custom_training_job.py', 'custom_training_lifecycle.py', 'custom_training_plan.py',
    'custom_training_process.py',
    'custom_training_sandbox.py', 'custom_training_source.py', 'custom_training_stage.py',
    'custom_training_stage_entrypoint.py', 'custom_training_tool_args.py', 'map_checkpoint.py',
    'map_training_backend.py', 'map_training_configuration.py', 'map_training_job.py',
    'modal_gpu_backend.py', 'owner_hf_checkpoint.py', 'owner_hf_checkpoint_download.py', 'owner_hf_checkpoint_download_entrypoint.py', 'owner_hf_input.py', 'owner_hf_source.py', 'owner_kaggle_adapter_readback.py', 'owner_kaggle_archive_verify.py', 'owner_kaggle_assembly.py', 'owner_kaggle_checkpoint_export.py', 'owner_kaggle_chunk_readback.py', 'owner_kaggle_dataset_stage.py', 'owner_kaggle_export_sender.py', 'owner_kaggle_input.py', 'owner_kaggle_kernel_entrypoint.py', 'owner_kaggle_kernel_stage.py', 'owner_kaggle_kernel_verify.py',
    'owner_kaggle_live_readback.py', 'owner_kaggle_metadata.py', 'owner_kaggle_operations.py', 'owner_kaggle_output_readback.py', 'owner_kaggle_output_verify.py', 'owner_kaggle_provider.py', 'owner_kaggle_readback_entrypoint.py', 'owner_kaggle_readback_runner.py', 'owner_kaggle_readback_sandbox_entrypoint.py', 'owner_kaggle_sandbox_readback.py', 'owner_kaggle_stage.py', 'owner_kaggle_stage_backend.py', 'owner_kaggle_stage_contract.py', 'owner_kaggle_stage_entrypoint.py', 'owner_kaggle_stage_lifecycle.py', 'owner_kaggle_submit.py', 'owner_kaggle_token_cache.py', 'owner_kaggle_token_guard.py', 'owner_kaggle_upload.py', 'owner_kaggle_upload_entrypoint.py', 'owner_source_bundle.py', 'owner_source_runner.py',
    'owner_kaggle_verify_entrypoint.py', 'owner_kaggle_export_control.py', 'owner_kaggle_export_entrypoint.py', 'owner_kaggle_export_sandbox.py', 'owner_hf_plan_binding.py', 'owner_hf_recovery.py', 'owner_hf_sender.py', 'owner_hf_dispatch.py', 'owner_hf_stage.py', 'owner_hf_output_verify.py', 'owner_runpod_continuation.py', 'owner_runpod_describe_lifecycle.py', 'owner_runpod_input_backend.py', 'owner_runpod_source.py', 'owner_runpod_source_contract.py', 'owner_runpod_source_lifecycle.py', 'owner_runpod_source_stage.py', 'owner_runpod_stage_bridge.py', 'owner_runpod_stage_entrypoint.py', 'owner_runpod_stage_transport.py', 'owner_runpod_upload_lifecycle.py', 'provider_adapter.py', 'provider_adapter_core.py',
    'provider_image_manifest.py', 'runpod_relay.py', 'workload_registry.py',
)
PROVIDER_MODULES = (
    '__init__.py', 'contracts.py', 'huggingface_artifacts.py', 'huggingface_space_backend.py',
    'kaggle_backend.py', 'kaggle_bridge.py', 'orbitune_workload.py', 'settings.py',
)
WORKLOAD_FILES = (
    'provider_runtime/workloads/orbitune-kaggle-100/train.py',
    'provider_runtime/workloads/orbitune-zero-gpu-eval/README.md',
    'provider_runtime/workloads/orbitune-zero-gpu-eval/app.py',
    'provider_runtime/workloads/orbitune-zero-gpu-eval/requirements.txt',
)
PROVIDER_IMAGE_FILES = frozenset((*ROOT_MODULES, *(f'provider_runtime/{x}' for x in PROVIDER_MODULES),
                                   *WORKLOAD_FILES))


def ignore_provider_image_path(path):
    """Modal passes relative paths; allow exact, explicitly reviewed files only."""
    return PurePosixPath(path).as_posix() not in PROVIDER_IMAGE_FILES


def provider_source_root(entrypoint, *, fallback=Path('/root/site-modal')):
    """Locate the reviewed checkout locally or its copied files in Modal."""
    for parent in Path(entrypoint).resolve().parents:
        candidate = parent / 'sites' / 'gpu-control-sites' / 'modal'
        if candidate.is_dir():
            return candidate
    return fallback
