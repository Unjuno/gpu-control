# ADR 0436: Bind RunPod plans to one configuration snapshot

RunPod prepare previously normalized the environment while validating the
request, normalized it again for plan construction, and read it a third time
when constructing the operator-pinned offer. The prepare use case now parses
the configuration once and passes that immutable projection to validation and
offer construction.

The exported `validRunpodPrepare(input, env)` helper remains for the shared
input boundary and delegates to the same configuration-based predicate. Plan
fields, admission checks, errors, and public contracts remain unchanged.
