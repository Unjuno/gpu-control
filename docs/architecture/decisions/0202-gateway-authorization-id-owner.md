# ADR 0202: Give Gateway authorization IDs one lexical owner

Status: accepted

## Context

Paid authorization persistence, RunPod account-lease coordination, and seven
provider-account-lease storage paths repeated the same 1–128 character
authorization ID rule. Lease release had drifted further: it checked only for
a nonempty string although the corresponding reservation and transition paths
required the bounded grammar.

## Decision

Add `gpu_gateway.authorization_id.is_authorization_id` as the Gateway owner of
the ASCII authorization-ID grammar. Route paid authorization persistence,
RunPod submission coordination, and provider account-lease reserve, bind,
transition, finish, and release paths through it. Keep Sites one-use
delegation IDs separate; those are lowercase-hex capabilities with a distinct
source and lifecycle.

## Consequences

- Accepted authorization ID syntax has one implementation and one tested
  length/character boundary.
- Lease release now rejects malformed IDs at the same boundary as lease
  reservation; valid persisted IDs and transition behavior are unchanged.
- A regression test requires each Gateway consumer to use the owner and
  rejects another local copy of the grammar.
