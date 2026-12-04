-- Serialize owner-driven execute_code recovery and fence expired request owners.
ALTER TABLE google_colab_run_operations
  ADD COLUMN execution_claimed_until INTEGER
  CHECK (execution_claimed_until IS NULL OR
    (typeof(execution_claimed_until) = 'integer' AND execution_claimed_until >= 0));

PRAGMA foreign_key_check;
