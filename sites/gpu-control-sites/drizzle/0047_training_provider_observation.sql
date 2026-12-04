-- Retain the last validated provider terminal state even when resource cleanup
-- cannot yet be confirmed. This is independent from the confirmed-result field.
ALTER TABLE training_plans ADD COLUMN provider_observation_json TEXT
  CHECK (provider_observation_json IS NULL OR
    (length(provider_observation_json) <= 65536 AND json_valid(provider_observation_json)));
