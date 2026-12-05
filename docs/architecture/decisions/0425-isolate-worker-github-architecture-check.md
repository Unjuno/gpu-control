# ADR 0425: Isolate Worker GitHub ownership checks

The Worker architecture script combined many unrelated source rules. Its
GitHub-specific checks cover OAuth persistence ownership, App configuration
and installation storage, exact-repository token minting, installation API
access, and repository identity parsing.

Move those checks to `worker-github-architecture-check.mjs` behind
`checkWorkerGithubArchitecture`. The existing architecture script invokes this
check with its discovered runtime inventory, so all assertions remain in the
same CI path. GitHub runtime code and authentication behavior do not change.
The split gives contributors a coherent place to extend and review GitHub
identity and App boundaries without mixing them with provider lifecycle or
storage checks.
