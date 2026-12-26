# Kaggle resource-scoped token diagnostic

This is an observation about one account and one provider configuration, not
a general statement about Kaggle's authorization model. No GPU job was started.
The small trusted Modal CPU diagnostic can incur provider control charges.

The existing account credential introspected as the expected owner with
`resources.admin:*`. Generating tokens with the explicit per-operation scopes
required by the owner-selected Kaggle candidate returned HTTP 400. A generated
60-second token claiming `resources.admin:<notebook-resource-id>` was active,
identified the expected owner, and could read its targeted private notebook.

The same token also successfully read metadata and the file list of a different
private dataset created solely as a test fixture. Therefore this observed token
must **not** be treated as proof that its bearer is confined to the notebook or
that it has read-only access. The existing strict per-operation scope checks
remain in place. This finding does not establish what authorization would occur
for another account, operation, or token configuration.

The temporary dataset contained one non-sensitive marker file. The initial
creation response did not match the diagnostic's expected response shape, so
the first cleanup status was inaccurate. A follow-up inventory identified the
single matching private fixture by its generated name, title, and file; the
provider accepted its deletion. A subsequent owner listing no longer included
it, while a direct lookup returned HTTP 403. Because the provider did not
return an unambiguous not-found response, physical deletion is **uncertain**;
do not conflate the accepted delete request and inaccessibility with independent
proof that every copy has been removed.

This experiment did not enable the candidate Kaggle lane, change production
admission, or expose an account credential to a notebook. A future execution
route needs a separately validated credential boundary rather than assuming
that the resource ID in this role scope confines access.
