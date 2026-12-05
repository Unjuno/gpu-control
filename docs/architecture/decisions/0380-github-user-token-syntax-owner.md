# ADR 0380: Give GitHub user token syntax one owner

## Status

Accepted

## Context

GitHub App installation binding and the GitHub user OAuth exchange/refresh
paths independently validated the same `ghu_` access-token and `ghr_`
refresh-token formats. The encrypted token vault also accepted a broader token
shape independent of token kind. The anchored JavaScript expressions accepted
a final line terminator because `$` can match before it.

## Decision

`worker/github_user_token.js` owns the exact token prefix, alphabet, and
suffix-length checks. The OAuth flows and encrypted vault use the shared
predicates before sealing and after opening. The OAuth flows retain their respective client
authorization, scopes, expiry rules, identity binding, persistence, and stable
errors.

## Consequences

- Access and refresh tokens have one shared lexical authority across both
  GitHub connection flows and both encrypted-vault boundaries.
- Trailing line terminators are consistently rejected.
- Token lifecycle and flow policy remain separate from token syntax.
