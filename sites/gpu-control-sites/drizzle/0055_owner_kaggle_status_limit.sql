-- Separate workspace-level guard for billable adapter calls. This limits
-- request volume; it is not a provider-side dollar cap.
CREATE TABLE owner_kaggle_status_limits (
  scope TEXT PRIMARY KEY CHECK (scope = 'workspace'),
  window_started_at INTEGER NOT NULL CHECK (window_started_at >= 0),
  last_checked_at INTEGER NOT NULL CHECK (last_checked_at >= 0),
  call_count INTEGER NOT NULL CHECK (call_count BETWEEN 1 AND 60)
);

PRAGMA foreign_key_check;
