# AI Designer 1.0.2

- Correct the single Qt6 checker finding reported for 1.0.1 in the string field type compatibility helper. The Qt5 branch uses QVariant.String; the Qt6 branch retains QMetaType.Type.QString.
- No changes to the hosted service, licensing, plans, Catalog, imagery, Review, history, Motion or the security baseline.
- Stable release; the official Qt6 checker and full Qt6 runtime still need confirmation. Local Qt5 regression tests were run on QGIS 3.40.6.
