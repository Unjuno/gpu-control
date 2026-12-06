import {
  OWNER_TRAINING_READINESS_BLOCKERS,
  OWNER_TRAINING_READINESS_FIELDS,
} from "./owner_training_readiness_contract.js";
import { isLowercaseHex } from "./hex.js";

const BLOCKERS = new Set(OWNER_TRAINING_READINESS_BLOCKERS);
const FIELDS = [...OWNER_TRAINING_READINESS_FIELDS].sort();

/** Validate the adapter-owned readiness projection before Sites combines it with owner policy. */
export function isOwnerTrainingReadiness(value) {
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      Object.keys(value).sort().join(",") !== FIELDS.join(",") ||
      typeof value.profile_configured !== "boolean" ||
      typeof value.control_plane_configured !== "boolean" ||
      typeof value.admission_enabled !== "boolean" ||
      typeof value.ready !== "boolean" ||
      !(value.blocker === null || BLOCKERS.has(value.blocker)) ||
      !(value.profile_fingerprint === null ||
        isLowercaseHex(value.profile_fingerprint, 32))) {
    return false;
  }
  const ready = value.profile_configured && value.control_plane_configured && value.admission_enabled;
  const blocker = !value.profile_configured ? "OWNER_TRAINING_PROFILE_NOT_CONFIGURED"
    : !value.control_plane_configured ? "TRAINING_AUTHORIZATION_NOT_CONFIGURED"
      : !value.admission_enabled ? "OWNER_TRAINING_ADMISSION_DISABLED" : null;
  return value.ready === ready && value.blocker === blocker &&
    (value.profile_configured && value.control_plane_configured
      ? value.profile_fingerprint !== null : value.profile_fingerprint === null);
}
