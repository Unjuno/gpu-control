// The list and individual status must interpret the same ledger row alike.
// Keep the full observation private to status. List callers project fields.
export function readProviderResult(value) {
  if (typeof value !== "string" || value.length > 65536) return null;
  try {
    const result = JSON.parse(value);
    return result && ["succeeded", "completed_gpu_unverified", "failed", "cancelled"].includes(result.state) ? result : null;
  } catch { return null; }
}

export function readProviderObservation(value) {
  if (typeof value !== "string" || value.length > 32768) return null;
  try {
    const observation = JSON.parse(value);
    return observation && ["staging", "running", "cleanup_pending", "cancel_requested", "cancelled",
      "succeeded", "completed_gpu_unverified", "failed", "uncertain"].includes(observation.state) &&
      Number.isInteger(observation.observed_at) ? observation : null;
  } catch { return null; }
}
