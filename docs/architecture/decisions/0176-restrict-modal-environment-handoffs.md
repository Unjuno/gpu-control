# ADR 0176: Restrict full Modal environment handoffs to domain parsers

**Status:** Accepted; source implemented
**Date:** 2026-12-01

## Context

The Modal adapter uses one process environment containing credentials and
settings for several providers. Static key ownership tests identify named
reads and exact projection tests constrain parser results, but passing the
whole environment to a new helper could silently expand the set of consumers.

## Decision

Permit full-environment handoffs only from the Modal adapter composition module
to the existing MAP and owner-training profile readers. Track `os` aliases,
direct imports of `os.environ`, and assigned environment aliases in the AST
contract. Reject new receiving functions until their ownership is deliberately
reviewed and added. Keep direct single-setting credential reads governed by
the existing `SETTING_OWNERS` registry.

## Consequences

- New helpers cannot receive unrelated provider credentials through an
  unreviewed whole-environment argument.
- The domain readers continue to own validation and exact projection.
- The contract covers source-level Python patterns; it does not establish
  hosted environment values or provider account state.
- CI and deployment-variable inventory remains open under A11.
