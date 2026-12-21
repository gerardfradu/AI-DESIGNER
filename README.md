# AI Designer for QGIS — 1.0.2

Bring your ideas to life. Turn a single prompt into a georeferenced aerial design, refine it in Review, and bring it to life with AI Designer Motion.

AI Designer provides three workflows in QGIS:

- **AI Designer Pro:** Generate or edit an aerial design from a selected region and a prompt, guide changes with polygons, lines or points, and refine previous versions.
- **AI Designer Catalog:** Browse and place landscape and urban elements manually, or describe a layout using AI.
- **AI Designer Motion:** Animate people, cars, bicycles, buses and trucks along routes on a generated design. Rendering is local.

## Requirements

- QGIS 3.28 or later (minimum carried over from earlier versions; this release was tested on QGIS 3.40.6).
- Internet connection to the LinkGeo service.
- A LinkGeo Designer license (Free, Pro or Pro Plus), validated with Polar.
- A visible aerial raster and a project with an appropriate coordinate reference system for design generation.
- Optional MP4 export: independently install FFmpeg with libx264. No encoder is included in the plugin. On Windows, the in-app instructions provide the command `winget install --id Gyan.FFmpeg -e`; restart QGIS afterwards. Alternatively select the executable in Motion > More > Configure FFmpeg. For Linux and macOS, use a trusted installation that includes libx264.

## Quick start

1. Install the ZIP using QGIS's Plugins > Manage and Install Plugins > Install from ZIP.
2. Open AI Designer from the toolbar or the LinkGeo plugin menu.
3. Choose Start editing. Click **Get your free license** if needed, or enter your existing Polar license key. See Settings for plan details and the LinkGeo website.
4. Open Selections, draw or import a polygon, and save it.
5. Write your prompt in AI Designer Pro, then review the crop. Draw or import any additional spatial instructions and choose an action for each.
6. Generate Design. Use Before / After to inspect it, Edit Design to refine it, or History to restore previous versions.
7. For animation, open AI Designer Motion, add or import a route, configure its objects, save the route and preview. Export to MP4 if FFmpeg is installed.

Try: "Create a landscaped urban square with pedestrian paths, shade trees and seating."

## Limits and privacy

| Monthly allowance | Free | Pro | Pro Plus |
|---|---:|---:|---:|
| Generated images | 1 | 50 | 100 |
| AI Catalog tasks | 3 | 200 | 400 |
| Manual Catalog imports | 3 | 50 | 100 |
| AI requests | 10 | 500 | 1,000 |
| Maximum design extent | 100 × 100 m | 500 × 500 m | 500 × 500 m |
| Resolution | 2K | 2K | 2K / 4K |

All plans include Review, comparison, local design history and local Motion on eligible generated designs. An image generation uses one image credit; chat/clarification and site-analysis requests can use their own allowance. Spatial instructions improve placement but cannot guarantee exact generative geometry. Hard Preserve restores original protected pixels locally.

License validation, generation and Catalog retrieval use the LinkGeo service over HTTPS. Polar verifies your license. Image generation and optional site analysis send selected map imagery, masks/guides and relevant prompts to LinkGeo and OpenAI. You must have authorization to use and share that data. Keep your local AI_Designer_outputs folder with your project. Motion rendering and export run locally; authorization and asset retrieval require the service.

AI Designer previews and generated imagery are conceptual illustrations, not engineering or surveying deliverables. Ensure the source imagery and any imported data can be used and transmitted under their respective licenses.

## License and support

The QGIS client software is released under GNU GPL version 2 or (at your option) any later version. See [LICENSE](LICENSE). The license does not grant access to the separately operated LinkGeo hosted service or its private assets; online operations require a valid subscription or free license within the plan allowance. See [ASSETS.md](ASSETS.md) for bundled media information.

- Website and plans: https://linkgeo.netlify.app/ai-designer/
- Source code: https://github.com/gerardfradu/AI-DESIGNER
- Issue tracker: https://github.com/gerardfradu/AI-DESIGNER/issues

Release notes: [CHANGELOG-1.0.2.md](CHANGELOG-1.0.2.md). See [SECURITY.md](SECURITY.md) for the documented catalog-checksum and deterministic-layout scanner findings. QGIS 4/Qt6 runtime compatibility has not yet been verified.
