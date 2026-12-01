# ADR 0168: Give the MAP corpus volume one identity owner

Status: superseded by ADR 0169

Context: `map_training_configuration.py` initially owned the MAP Modal app,
training and checkpoint function names, provider resource ID, and checkpoint
volume name. `map_training_app.py` embedded the corpus volume's Modal resource
name directly in its deployment declaration.

Decision: superseded by ADR 0169. The cross-runtime contract now owns all MAP
resource names, including the corpus volume.

Consequences: no hosted Modal resource state is implied; see ADR 0169 for the
current source contract. Other provider-adapter resource declarations remain
outside this bounded decision.
