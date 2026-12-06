-- Store lifecycle observations separately from validated results and cleanup proof.
ALTER TABLE training_plans ADD COLUMN provider_observation_json TEXT
  CHECK (provider_observation_json IS NULL OR
    (length(provider_observation_json) <= 4096 AND json_valid(provider_observation_json)));
