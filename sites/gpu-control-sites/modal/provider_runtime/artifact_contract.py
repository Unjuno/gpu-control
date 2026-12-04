# Generated from contracts/provider-artifact-reference.json.
PROVIDER_ARTIFACT_PARAMETER_FIELDS = tuple(["artifact_repo_id","artifact_revision","artifact_path","artifact_sha256"])
PROVIDER_ARTIFACT_ID = "orbitune-output.zip"
PROVIDER_ARTIFACT_PATH_PREFIX = "runs"
def provider_artifact_path(run_id: str) -> str:
    return f"{PROVIDER_ARTIFACT_PATH_PREFIX}/{run_id}/{PROVIDER_ARTIFACT_ID}"
PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN = "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?![\\s\\S])"
PROVIDER_ARTIFACT_REVISION_PATTERN = "^(?:[0-9a-f]{40})(?![\\s\\S])"
PROVIDER_ARTIFACT_PATH_PATTERN = "^(?:runs/[0-9a-f]{32}/orbitune-output\\.zip)(?![\\s\\S])"
PROVIDER_ARTIFACT_SHA256_PATTERN = "^(?:[0-9a-f]{64})(?![\\s\\S])"
