# ADR 0293: run Gateway backup contracts in their owning CI jobs

**Status:** Accepted for the source candidate

## Context

The repository already had offline backup-generation and archive-validation
tests plus a PostgreSQL-backed artifact/backup-integrity test, but none were
selected by Gateway CI. Changes to backup atomicity, artifact archive
validation, and database-manifest queries could therefore pass CI without
exercising their contracts. Pure archive-security tests were also mixed into
the generation workflow test module.

## Decision

Move live/archive artifact verification and unsafe archive member tests into
`test_backup_artifact_archive.py`. Run the generation workflow and artifact
archive contracts in the Gateway contract job, and run
`test_postgresql_backup_integrity.py` in the PostgreSQL-backed contract job.
Keep the real database test in the job that provides PostgreSQL.

## Consequences

Backup creation, artifact archive safety, and database-backed integrity are
automatically exercised in their appropriate CI environments. Existing test
names and bodies are preserved; no runtime code, schema, or backup format is
changed.
