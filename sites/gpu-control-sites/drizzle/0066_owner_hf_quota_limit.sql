-- Independent workspace guard for optional HF quota observations. It limits
-- provider-call volume; it is not a provider-side dollar cap.
CREATE TABLE owner_hf_quota_limits (
  scope TEXT PRIMARY KEY CHECK (scope = 'workspace'),
  window_started_at INTEGER NOT NULL CHECK (window_started_at >= 0),
  last_checked_at INTEGER NOT NULL CHECK (last_checked_at >= 0),
  call_count INTEGER NOT NULL CHECK (call_count BETWEEN 1 AND 5)
);

PRAGMA foreign_key_check;
