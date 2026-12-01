# ADR 0209: Give Gateway-owned run states one authority

Status: accepted

## Context

The Python Gateway repeated its terminal run-state vocabulary in the service,
MCP facade, list-input schema, storage slot release, artifact pruning, delegated
approval validation, and provider-account lease completion. Those checks all
describe states on Gateway-owned experiment rows. Provider observations and
cross-runtime provider lifecycle contracts use separate state machines, even
when some labels are spelled the same.

## Decision

`gpu_gateway.run_state` owns the stable Gateway run-state values, their typed
literal aliases, and the terminal-state set. Gateway consumers import that
owner. Public state meanings and accepted values remain unchanged. Provider
observation, provider lease, and Sites/Modal lifecycle vocabularies remain
separate where their transitions and evidence have different meanings.

## Consequences

- Terminal-state membership cannot silently drift between the listed Gateway
  run-row consumers.
- `experiment_list` derives its accepted-state schema from the same vocabulary.
- Existing API values, database rows, migrations, and provider behavior do not
  change.
- A schema-and-owner test guards the list contract and terminal-set consumers.
