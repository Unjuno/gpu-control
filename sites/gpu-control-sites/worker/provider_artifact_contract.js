// Generated from contracts/provider-artifact-reference.json.
import { lowercaseHexFragment, lowercaseHexPattern } from "./hex.js";
export const PROVIDER_ARTIFACT_PARAMETER_FIELDS = Object.freeze(["artifact_repo_id","artifact_revision","artifact_path","artifact_sha256"]);
export const PROVIDER_ARTIFACT_ID = "orbitune-output.zip";
export const PROVIDER_ARTIFACT_PATH_PREFIX = "runs";
export const providerArtifactPath = (runId) => `runs/${runId}/${PROVIDER_ARTIFACT_ID}`;
export const PROVIDER_ARTIFACT_REPOSITORY_ID_PATTERN = "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?![\\s\\S])";
export const PROVIDER_ARTIFACT_REVISION_PATTERN = lowercaseHexPattern(20);
export const PROVIDER_ARTIFACT_PATH_PATTERN = "^runs/" + lowercaseHexFragment(16) + "/orbitune-output\\.zip(?![\\s\\S])";
export const PROVIDER_ARTIFACT_SHA256_PATTERN = lowercaseHexPattern(32);
