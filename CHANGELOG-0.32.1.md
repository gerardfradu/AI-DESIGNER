# AI Designer 0.32.1 — onboarding polish

Base: AI Designer 0.32.0. No Contabo/backend update is needed.

- Hide the remaining AI request count from chat and Settings; image, AI Catalog and manual import balances remain visible. Actual request accounting, quotas and disclosure in Full instructions are unchanged.
- AI Designer Pro is the default when starting or clearing chat, including before license activation. A successfully activated license enables Pro. Refreshing existing license/usage does not interrupt a deliberately selected Catalog workflow. Unlicensed editing remains disabled; catalog browsing remains available.
- The welcome, three chat workflow messages and Full instructions now give numbered steps with existing control names. Retain the original quota, privacy, FFmpeg and precision disclosures.
- A valid Free selection exceeding the existing 50 × 50 m / 2,500 m² cap now raises an Upgrade to Pro warning with the paid extent, measured extent, Settings guidance and no-credit message. The selection is still rejected. Invalid polygon/CRS and paid-plan limit messages retain their normal behavior. No geometry tolerance or cap changed.

Validation: 34 existing unit tests passed on QGIS 3.40.6/Linux. Offscreen native Qt/QGIS dock smoke test passed for initial locked Pro, activation, refresh preserving Catalog, reset, numbered messages, usage labels and Free/Pro size-warning behavior (mocked license response and dialog). No production API/Polar calls or Windows live test performed.
