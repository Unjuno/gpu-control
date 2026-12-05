# ADR 0450: Preserve the stable product-source pointer in the repository map

The repository map has two distinct source references: the stable product-code
source recorded in Project Status and the measured architecture candidate.
Refreshing the latter must preserve the former because status-contract checks
and readers use it to distinguish product baseline from PR source. Keep both
references explicit; neither indicates deployment or runtime acceptance.
