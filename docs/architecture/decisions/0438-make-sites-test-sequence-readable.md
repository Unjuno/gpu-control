# ADR 0438: Keep the Sites test sequence readable

The Sites package exposed the full validation and test sequence as one long
`package.json` command. This made the canonical test entry point difficult to
review and edit safely.

Keep `npm test` as the stable entry point, but move its ordered commands into
`scripts/test.sh`, one command per line. Preserve the existing order and stop
on the first failure with strict shell settings. CI continues to call `npm
test`; no second test runner or changed test semantics are introduced.
