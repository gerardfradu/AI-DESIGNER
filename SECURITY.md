# Security review notes

The QGIS client authenticates hosted requests with the user's own LinkGeo license. Keep license keys and other credentials private; do not include them in bug reports. Report security issues through the maintainer contact in metadata.txt.

## Known static-analysis findings

- B311: the five annotated calls to random.Random(seed) are solely for repeatable arrangement of visual design elements. Cryptographic randomness is not needed for those operations.
- The catalog contains public content-integrity hashes, not authentication secrets. The client checks downloaded asset data against these hashes. The .secrets.baseline is scoped to the individual previously identified catalog hash findings; neither the catalog nor all hexadecimal strings are excluded. The baseline was constructed from the verified catalog values and still requires confirmation by the repository's detect-secrets run.
- Error diagnostics added in this release contain fixed text rather than license values, request bodies or raw exceptions.

This is not a claim that the entire plugin or hosted service has undergone a comprehensive penetration test. The complete official scanner output and real service integration still require verification.
