# ADR 0437: Derive the provider runtime package boundary

Modal and the Gateway compatibility images copy the complete
`provider_runtime/` directory. The packaging test separately maintained a
partial list of module filenames, so newly added modules could escape its
legacy-service dependency check.

The test now discovers every Python module in the copied directory and applies
the boundary check to all of them. The filesystem copy remains the packaging
authority; no parallel module manifest is introduced.
