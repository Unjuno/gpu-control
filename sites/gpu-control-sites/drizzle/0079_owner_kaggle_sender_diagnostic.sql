-- Diagnostic only. Never evidence of submission, absence or cleanup.
ALTER TABLE owner_kaggle_sandboxes ADD COLUMN sender_stage TEXT
  CHECK(sender_stage IS NULL OR (operation='kaggle_kernel_push' AND stopped_at IS NOT NULL AND
    sender_stage IN ('validate','identity','list','construct','sending','responded','dataset_rejected',
      'metadata_rejected','provider_error','response_unverified','version_reported')));
ALTER TABLE owner_kaggle_sandboxes ADD COLUMN sender_http_status INTEGER
  CHECK(sender_http_status IS NULL OR (sender_stage IS NOT NULL AND sender_http_status IN (400,401,403,404,409,429)));
