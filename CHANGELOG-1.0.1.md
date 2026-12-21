# AI Designer 1.0.1 — repository review update

## Security and static analysis

- Retain deterministic seeded randomness for visual layouts only. Document five reviewed B311 findings at their individual call sites; these generators are not used for credentials, tokens, licenses or authorization.
- Replace three silent exception handlers with non-sensitive diagnostics. No generation retries or change in quota accounting.
- Preserve the original catalog and its asset-integrity verification. The supplied report's 926 distinct values are the public SHA-256 checksums in catalog.json (930 entries, four duplicates). The included .secrets.baseline records only these known false positives, using detect-secrets' finding-hash format. It does not exclude the entire file or disable future credential checks; the official scanner still needs to confirm acceptance.
- Migrate the 353 enum references and 21 dialog/event-loop calls listed in the Qt migration report. Also migrate 25 additional occurrences of equivalent legacy aliases. Handle the Qt5/Qt6 differences for QAction and string field types.

## Compatibility and retained functionality

The plugin remains a stable QGIS 3 release with its existing minimum version, GPL license, public source and issue links. All prior workflows remain: Catalog, Pro, Review, Hard Preserve, vector imports, measurements, Before/After, Edit Design, local history and Motion (including optional MP4 export).

No changes to Contabo, Polar, hosted API calls, credit limits, subscriptions, assets or area limits. The existing deployed backend remains required.

## Verification

- 42 existing automated tests passed on QGIS 3.40.6 with Qt5.
- Local Qt/QGIS smoke checks passed for plugin dock startup, Pro default, license state using a mock, target selection activation, area caps, deterministic catalog layout, masks, Motion route editing and synthetic-sprite rendering, and opening/closing Review and Before/After.
- All Python source files parse successfully. Archive contents and unchanged assets/catalog are verified against 1.0.0.
- Real Polar/API transactions, end-to-end video export, Windows/macOS, QGIS 3.28 and QGIS 4/Qt6 runtime were not tested in this release. The official QGIS repository static scanners could not be run locally; resubmit this version to verify their results before publishing.
