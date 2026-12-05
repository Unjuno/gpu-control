# ADR 0198: Confine Gateway process-environment access to the entry point

Status: accepted

## Context

ADR 0197 made `Settings.from_environment(mapping)` deterministic and left
`Settings.from_env()` as the process entry point. The existing environment
ownership test still assigned ownership at the file level, so a future second
reader added elsewhere in `config.py` could pass while remaining in the same
file.

## Decision

The Gateway configuration ownership test enumerates process-environment
accesses, including imported aliases and imports nested in functions, and
requires the only access in `config.py` to occur in `Settings.from_env()`. The
parser remains tested against explicit mappings and must contain no
process-environment read. The per-setting owner scanner uses the same imported
`os` aliases when locating `getenv`, `environ.get`, and subscript reads. It
recognizes `from os import *` as introducing both `environ` and `getenv` so a
wildcard import cannot hide a setting read.

## Consequences

- A second process-environment read in another method of `config.py` fails the
  ownership test even though the file-level owner remains the same.
- The regression fixture includes a function-local aliased `os` import, which
  would otherwise evade a module-body-only import scan.
- A second regression fixture requires the per-setting scanner to recognize
  local and imported `os` aliases, avoiding a false pass on unowned settings.
- The fixture also exercises wildcard-import access to `environ` and `getenv`.
- Existing Gateway service and deployment consumers are unchanged.
- Reflection such as `getattr(os, "environ")` and dynamic imports remain
  outside the static guard; it is not a general Python data-flow proof.
