-- Keep a ZeroGPU callback capability and its raw receipt on the existing
-- owner-visible delegated run row. The adapter normalizes the receipt into the
-- existing provider_response_json field; this extension is not another run
-- ledger.
ALTER TABLE gateway_delegated_plans ADD COLUMN zero_gpu_request_id TEXT
  CHECK (zero_gpu_request_id IS NULL OR
    (length(zero_gpu_request_id) BETWEEN 14 AND 141 AND
     zero_gpu_request_id NOT GLOB '*[^A-Za-z0-9_-]*'));
ALTER TABLE gateway_delegated_plans ADD COLUMN zero_gpu_capability_sha256 TEXT
  CHECK (zero_gpu_capability_sha256 IS NULL OR
    (length(zero_gpu_capability_sha256) = 64 AND
     zero_gpu_capability_sha256 NOT GLOB '*[^0-9a-f]*'));
ALTER TABLE gateway_delegated_plans ADD COLUMN zero_gpu_capability_expires_at INTEGER;
ALTER TABLE gateway_delegated_plans ADD COLUMN zero_gpu_receipt_sha256 TEXT
  CHECK (zero_gpu_receipt_sha256 IS NULL OR
    (length(zero_gpu_receipt_sha256) = 64 AND
     zero_gpu_receipt_sha256 NOT GLOB '*[^0-9a-f]*'));
ALTER TABLE gateway_delegated_plans ADD COLUMN zero_gpu_receipt_json TEXT
  CHECK (zero_gpu_receipt_json IS NULL OR
    (length(zero_gpu_receipt_json) <= 65536 AND json_valid(zero_gpu_receipt_json)));
ALTER TABLE gateway_delegated_plans ADD COLUMN zero_gpu_receipt_received_at INTEGER;

CREATE TRIGGER gateway_delegated_plans_zero_gpu_capability_complete
BEFORE UPDATE OF zero_gpu_request_id, zero_gpu_capability_sha256, zero_gpu_capability_expires_at
ON gateway_delegated_plans
WHEN (NEW.zero_gpu_request_id IS NULL OR NEW.zero_gpu_capability_sha256 IS NULL OR
      NEW.zero_gpu_capability_expires_at IS NULL) AND
     (NEW.zero_gpu_request_id IS NOT NULL OR NEW.zero_gpu_capability_sha256 IS NOT NULL OR
      NEW.zero_gpu_capability_expires_at IS NOT NULL)
BEGIN
  SELECT RAISE(ABORT, 'zero_gpu_capability_incomplete');
END;

CREATE TRIGGER gateway_delegated_plans_zero_gpu_receipt_complete
BEFORE UPDATE OF zero_gpu_receipt_sha256, zero_gpu_receipt_json, zero_gpu_receipt_received_at
ON gateway_delegated_plans
WHEN (NEW.zero_gpu_receipt_sha256 IS NULL OR NEW.zero_gpu_receipt_json IS NULL OR
      NEW.zero_gpu_receipt_received_at IS NULL) AND
     (NEW.zero_gpu_receipt_sha256 IS NOT NULL OR NEW.zero_gpu_receipt_json IS NOT NULL OR
      NEW.zero_gpu_receipt_received_at IS NOT NULL)
BEGIN
  SELECT RAISE(ABORT, 'zero_gpu_receipt_incomplete');
END;

CREATE TRIGGER gateway_delegated_plans_zero_gpu_receipt_identity_immutable
BEFORE UPDATE OF zero_gpu_request_id, zero_gpu_capability_sha256, zero_gpu_capability_expires_at
ON gateway_delegated_plans
WHEN OLD.zero_gpu_capability_sha256 IS NOT NULL AND (
  NEW.zero_gpu_request_id IS NOT OLD.zero_gpu_request_id OR
  NEW.zero_gpu_capability_sha256 IS NOT OLD.zero_gpu_capability_sha256 OR
  NEW.zero_gpu_capability_expires_at IS NOT OLD.zero_gpu_capability_expires_at)
BEGIN
  SELECT RAISE(ABORT, 'zero_gpu_capability_immutable');
END;

CREATE TRIGGER gateway_delegated_plans_zero_gpu_receipt_immutable
BEFORE UPDATE OF zero_gpu_receipt_sha256, zero_gpu_receipt_json, zero_gpu_receipt_received_at
ON gateway_delegated_plans
WHEN OLD.zero_gpu_receipt_json IS NOT NULL AND (
  NEW.zero_gpu_receipt_sha256 IS NOT OLD.zero_gpu_receipt_sha256 OR
  NEW.zero_gpu_receipt_json IS NOT OLD.zero_gpu_receipt_json OR
  NEW.zero_gpu_receipt_received_at IS NOT OLD.zero_gpu_receipt_received_at)
BEGIN
  SELECT RAISE(ABORT, 'zero_gpu_receipt_immutable');
END;

CREATE TRIGGER gateway_delegated_plans_zero_gpu_receipt_requires_capability
BEFORE UPDATE OF zero_gpu_receipt_sha256, zero_gpu_receipt_json, zero_gpu_receipt_received_at
ON gateway_delegated_plans
WHEN NEW.zero_gpu_receipt_json IS NOT NULL AND (
  NEW.zero_gpu_request_id IS NULL OR NEW.zero_gpu_capability_sha256 IS NULL OR
  NEW.zero_gpu_capability_expires_at IS NULL)
BEGIN
  SELECT RAISE(ABORT, 'zero_gpu_receipt_capability_missing');
END;
