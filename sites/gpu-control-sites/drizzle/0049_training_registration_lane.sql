-- Existing and old-worker rows retain a sentinel interpreted from the
-- historical repository-based routing rule at read time. No row is rewritten.
ALTER TABLE training_registrations ADD COLUMN execution_kind TEXT NOT NULL DEFAULT 'legacy_unclassified'
  CHECK (execution_kind IN ('legacy_unclassified', 'map_training', 'owner_selected_python'));
