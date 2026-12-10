-- Preserve the execution lane of every existing registration independently
-- from future changes to the configured MAP image or commit.
ALTER TABLE training_registrations ADD COLUMN execution_kind TEXT NOT NULL DEFAULT 'legacy_unclassified'
  CHECK (execution_kind IN ('legacy_unclassified', 'map_training', 'owner_selected_python'));
UPDATE training_registrations SET execution_kind = CASE
  WHEN repository = 'unjuno/model-as-a-paper' THEN 'map_training' ELSE 'owner_selected_python' END;
-- Older workers may insert without the new column during the rollout window.
CREATE TRIGGER training_registrations_classify_legacy_insert
AFTER INSERT ON training_registrations WHEN NEW.execution_kind = 'legacy_unclassified'
BEGIN
  UPDATE training_registrations SET execution_kind = CASE
    WHEN NEW.repository = 'unjuno/model-as-a-paper' THEN 'map_training' ELSE 'owner_selected_python' END
  WHERE id = NEW.id;
END;
