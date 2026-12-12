-- Verifier process evidence is distinct from whole-run cleanup.
ALTER TABLE owner_kaggle_dataset_verifications ADD COLUMN sandbox_id TEXT;
ALTER TABLE owner_kaggle_dataset_verifications ADD COLUMN sandbox_stopped_at INTEGER;
ALTER TABLE owner_kaggle_dataset_verifications ADD COLUMN verified_at INTEGER;
ALTER TABLE owner_kaggle_dataset_verifications ADD COLUMN not_created_at INTEGER;
