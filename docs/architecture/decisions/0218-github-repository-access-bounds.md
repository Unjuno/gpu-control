# ADR 0218: Give GitHub repository listing bounds one policy owner

Status: accepted

## Context

GitHub repository discovery is bounded in three related places: App-token
installation listing, linked-user installation access, and the union exposed to
one Sites owner. Each implementation repeated page-size or repository-count
limits. Independent literals could drift, making one endpoint truncate or
reject a repository set that another endpoint considered complete.

## Decision

Define the repository page size, per-installation ceiling, per-owner union
ceiling, and derived page count in
`worker/github_repository_access_policy.js`. All three listing boundaries
consume that policy. Retain separate per-installation and per-owner names
because they bound distinct sets, even though their current ceilings match.
Incomplete or over-limit provider listings continue to fail closed; callers do
not return a partial repository set.

## Consequences

- A future bound change has one production owner, and an architecture test
  rejects reintroduced local limit definitions in the three consumers.
- Provider pagination remains bounded by the same page size and complete-set
  ceiling used for validation.
- The numeric ceilings remain intentional product/runtime limits and require
  a deliberate policy and regression-test update to change.
