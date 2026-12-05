# ADR 0432: Reject zero-length canonical lowercase hex

The shared Worker and Python core lowercase-hex contracts require a positive
byte length. Modal's packaged `provider_runtime.lowercase_hex.is_lowercase_hex`
was the only runtime helper that accepted an empty string for length zero. No
production caller uses that case, but it made the same helper name mean a
different validation contract.

Require at least one byte in the Modal helper and add an explicit negative test
for empty/zero-length input. Keep the implementation packaged with Modal; the
change normalizes semantic behavior without introducing a runtime dependency
across deployment boundaries.
