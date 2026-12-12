-- A verified adapter tombstone means this exact sender Sandbox was never
-- created. It does not prove source-stage, Dataset, or GPU cleanup.
ALTER TABLE owner_kaggle_sandboxes ADD COLUMN not_created_at INTEGER
  CHECK (not_created_at IS NULL OR not_created_at >= 0);
