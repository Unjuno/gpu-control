# ADR 0306: guard architecture decision references

## Status

Accepted

## Context

Architecture decisions are referenced by number from the repository map,
backlog, and progress ledger. A typo or file rename could leave those records
pointing to a nonexistent decision without failing CI. The decision directory
also has a small historical difference in heading syntax, though filenames
already provide unique numeric identities.

## Decision

Treat the four-digit filename prefix as the decision identity. Require each
decision number to be unique, require its first-level heading to contain the
same number using either established heading form, and check every four-digit
`ADR NNNN` reference under `docs/architecture/` against the existing decision
set. Keep the established historical heading forms intact; new records use
`# ADR NNNN: ...`.

## Consequences

- Renames, missing records, and broken numeric references fail in the root
  Python test suite with file and line context.
- Existing references remain stable without rewriting the decision history.
- The check validates references and identity only; it does not judge whether
  an ADR still reflects current implementation or release state.
