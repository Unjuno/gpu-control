# ADR 0430: Split GitHub installation access test ownership

`github_app_repository_access.integration.test.js` mixed exact repository-token
authorization with account/organization installation enumeration and recovery.
Those paths share GitHub fakes but exercise distinct ownership boundaries: one
proves a requested repository remains scoped to its selected installation; the
other composes multiple installations and handles renamed accounts, removed
installations, and disconnect.

Move the latter cases to
`github_app_multiple_installations.integration.test.js`. Keep the common
test-support owner and preserve both suites in the existing Worker test glob.
No production behavior or assertions change.
