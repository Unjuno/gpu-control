# ADR 0159: Project legacy terminal results as cleanup pending

Status: accepted

Context: older Modal training rows can contain a terminal provider result in
`provider_result_json` without the newer `provider_observation_json` or an
independent `cleanup_confirmed_at` marker. The previous projection ignored
that terminal evidence unless cleanup had already been confirmed, then fell
back to `dispatching` and `cleanup_state=unknown`. This made `training_list`
disagree with a status refresh and obscured that provider execution had
already reached a terminal state.

Decision: parse a schema-valid terminal result as lifecycle evidence even when
cleanup is not confirmed. When the separate cleanup marker and result's cleanup
evidence are not both confirmed, project the run as `cleanup_pending`, retain
its execution state and cleanup state, and withhold the result payload. A
provider payload that claims cleanup is confirmed without the database's
independent confirmation marker projects cleanup as `unknown`. Use the same
shared projection for list and exact status. Keep existing database rows and
migrations unchanged.

Consequences: a legacy success remains recoverable under its existing run ID,
without making checkpoints, metrics, or artifacts readable before cleanup is
independently confirmed. Invalid lifecycle evidence continues to fail closed.
No provider operation or data migration is required.
