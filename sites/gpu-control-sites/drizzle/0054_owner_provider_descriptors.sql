-- Existing rows remain readable but cannot be restored without a descriptor.
-- The canonical descriptor contains only run-bound resource IDs and digests.
ALTER TABLE owner_provider_operation_claims ADD COLUMN descriptor_json TEXT
  CHECK (descriptor_json IS NULL OR length(descriptor_json) <= 2048);
