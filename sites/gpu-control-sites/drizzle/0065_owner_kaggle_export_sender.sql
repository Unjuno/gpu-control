-- Sender evidence is distinct from whole-run cleanup. A missing Sandbox ID or
-- an ambiguous create is not proof that no sender exists.
ALTER TABLE owner_kaggle_checkpoint_exports ADD COLUMN sandbox_intent_at INTEGER;
ALTER TABLE owner_kaggle_checkpoint_exports ADD COLUMN sandbox_id TEXT;
ALTER TABLE owner_kaggle_checkpoint_exports ADD COLUMN sandbox_stopped_at INTEGER;
