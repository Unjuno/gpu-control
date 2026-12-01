# ADR 0168: Give the MAP corpus volume one identity owner

Status: accepted; source implemented

Context: `map_training_configuration.py` already owned the MAP Modal app,
training and checkpoint function names, provider resource ID, and checkpoint
volume name. `map_training_app.py` still embedded the corpus volume's Modal
resource name directly in its deployment declaration. That made this external
resource identity the exception to the MAP profile's existing authority and
left the architecture map incomplete.

Decision: `MAP_CORPUS_VOLUME_NAME` in `map_training_configuration.py` is the
authoritative name for the MAP corpus volume. The app declaration consumes
that constant. Keep runtime profile values separate from Modal object
declaration; this decision does not imply that the volume currently exists,
contains data, or is attached in a hosted account.

Consequences: MAP resource names have one source-level owner, and the focused
Modal contract test rejects reintroducing the corpus name in the app module.
Other provider-adapter resource declarations remain outside this bounded
decision and must be inventoried before a broader Modal resource manifest is
considered.
