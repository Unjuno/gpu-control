/** Maximum bytes returned by one paginated MCP artifact response. */
export const MAX_EXPERIMENT_ARTIFACT_CHUNK_BYTES = 24 * 1024;

/** Original 50 MiB ceiling on a historical R2 object, checked before buffering. */
export const MAX_RUN_ARTIFACT_BYTES = 50 * 1024 * 1024;
