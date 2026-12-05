import { isLowercaseHex } from "./hex.js";
import { parseJsonTextOrNull } from "./json_codec.js";
export function executionOrigin(row) {
  if (typeof row.lease_id === "string" && /^sb-[A-Za-z0-9]+$/.test(row.lease_id)) return "modal_sandbox";
  if (typeof row.cleanup_receipt_json === "string") {
    const receipt = parseJsonTextOrNull(row.cleanup_receipt_json);
    if (receipt && typeof receipt === "object" && !Array.isArray(receipt) &&
        receipt.absent === true && receipt.run_id === row.id &&
        receipt.container_name === `gpu-control-${row.id}` &&
        typeof receipt.container_id === "string" && isLowercaseHex(receipt.container_id, 32) &&
        receipt.image_digest === row.image_digest &&
        typeof receipt.lease_id === "string" && isLowercaseHex(receipt.lease_id, 16)) {
      return "retired_local_runner";
    }
  }
  return "unknown";
}
