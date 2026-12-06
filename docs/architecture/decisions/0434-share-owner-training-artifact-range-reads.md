# ADR 0434: Share owner-training artifact range reads

The owner-training Modal backend exposes a checkpoint and declared artifacts
through bounded byte-range reads. Both paths safely open a file, verify that it
is a regular file with the exact manifest size, and read no more than the
requested range. This common file invariant is now implemented by one private
reader on `CustomTrainingBackend`.

Checkpoint validation and artifact validation remain distinct: artifacts are
path-validated and rehashed before disclosure; checkpoints use their exact
checkpoint manifest and preserve the existing chunk response. Their external
contracts do not change.
