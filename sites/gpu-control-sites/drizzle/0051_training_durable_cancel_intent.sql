-- Persist cancellation separately from confirmed termination/cleanup.
ALTER TABLE training_plans ADD COLUMN cancel_requested_at INTEGER;
