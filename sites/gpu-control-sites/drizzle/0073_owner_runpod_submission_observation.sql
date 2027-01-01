-- The submission fence and its user-visible uncertainty must commit together.
-- If the sender crashes immediately after this insert, the owner can still
-- discover that the outcome is unknown without submitting a duplicate job.
CREATE TRIGGER owner_runpod_submission_observation
AFTER INSERT ON owner_runpod_submissions
WHEN NEW.state='sending'
BEGIN
  UPDATE training_plans
    SET provider_observation_json=json_object('state','uncertain','observed_at',NEW.created_at)
    WHERE id=NEW.plan_id AND owner_id=NEW.owner_id AND fingerprint=NEW.plan_fingerprint
      AND dispatch_claimed_at IS NOT NULL AND provider_result_json IS NULL
      AND cleanup_confirmed_at IS NULL AND json_valid(plan_json)
      AND json_extract(plan_json,'$.provider')='runpod_gpu'
      AND json_extract(plan_json,'$.execution_kind')='owner_selected_python';
END;
