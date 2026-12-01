# ADR 0158: Classify public run terminal states separately

Status: accepted

Context: delegated-response fallback classified `succeeded`, `failed`,
`cancelled`, and `expired` as terminal using an inline list. The provider
terminal contract intentionally excludes `expired`, because that is a local
plan/run lifecycle state rather than a provider observation. Treating these as
the same concept would blur the provider/public lifecycle boundary.

Decision: add explicit, exhaustive `public_terminal_states` and
`public_nonterminal_states` to the canonical lifecycle JSON and generate both
Worker and Modal bindings. The generator requires a disjoint partition of all
public run states, and training terminal states must remain a subset of the
public terminal states. The delegated fallback consumes the public terminal
set. The architecture guard rejects duplicate public terminal arrays and SQL
`IN` lists as well as provider terminal lists.

Consequences: `expired` remains terminal for a public run response without
becoming a provider observation. Existing public state values and provider
transition semantics remain unchanged. No migration or provider operation is
required.
