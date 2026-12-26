-- Optional preview observations stay in 0066. A confirmed, funded submission
-- has one mandatory check per exact plan, independently limited per workspace.
CREATE TABLE owner_hf_submit_preflights (
    plan_id TEXT PRIMARY KEY NOT NULL REFERENCES training_plans(id),
    checked_at INTEGER NOT NULL CHECK(checked_at > 0)
);
CREATE INDEX owner_hf_preflight_time ON owner_hf_submit_preflights(checked_at);

-- Count previous authorizations, including attempts interrupted before a GPU
-- claim. Upgrading must never grant a retry on an already approved plan.
INSERT INTO owner_hf_submit_preflights(plan_id,checked_at)
SELECT p.id, max(a.authorized_at, coalesce(p.dispatch_claimed_at,0))
FROM training_plans p JOIN training_authorizations a
  ON a.plan_id=p.id AND a.owner_id=p.owner_id AND p.fingerprint=a.fingerprint
WHERE a.provider='huggingface_space' AND a.authorized_at>0;
PRAGMA foreign_key_check;
