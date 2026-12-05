# ADR 0413: Share staged payload digest folding

The trusted Orbitune staging code has two payload-specific file-selection
functions: one for the Kaggle training bundle and one for the Hugging Face
ZeroGPU Space. Each validates its own root entries and symlink rules, chooses
the files covered by its digest, and previously duplicated the byte-framing
and SHA-256 loop.

Keep those provider-specific validation and file-selection rules separate.
Route the selected ordered paths through one private digest helper that hashes
the UTF-8 relative path length, path bytes, content length, and content bytes
for every file, and returns the existing `sha256:<hex>` representation.
Fixed vectors guard both payload contracts so this refactor cannot silently
change the manifest or Space identity digest.

This is a local implementation owner, not a new provider abstraction: no
provider behavior, file ordering, validation boundary, digest format, manifest,
or external interface changes.
