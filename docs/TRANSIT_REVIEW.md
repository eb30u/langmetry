# Transit Instrument · visual quality review

**Local review, 31 December 2026.** The [concept study](superpowers/plans/2026-12-31-observatory.md) documents three directions. The transit instrument uses the most complete classification in the archive and keeps provisional chronology optional. The orbital mark, [GitHub banner](../website/langmetry/banner.svg) and reader repeat the same geometry.

## Composition and interaction

![Dark desktop overview](images/overview-1440.png)

The graphite view uses chartreuse for the primary track and action. The [light Atlas](images/atlas-1440.png) uses dark green, teal and copper on warm paper. In both, track colors refer to registry or toolchain categories. In benchmark views the legend changes explicitly to evidence grades. Filters separate coincident points, and typed search, keyboard selection and the alphabetical index provide direct access independently of overlap.

- [Mobile overview](images/overview-390.png) and [mobile Atlas](images/atlas-390.png) — The first render placed controls before the instrument. Moving them down brought the full geometry into view earlier. Screen-space packing reserves space around the reticle and zoom controls and caps simultaneous labels at five on narrow screens and ten on larger screens.
- [Evidence index](images/matrix-1440.png) — A flat alternative for row-by-row research. The profile shows source, runtime, classifications and warnings. Search and keyboard tests check the dialog stays open after Enter.
- [Scatter plot](images/scatter-1440.png) and [phone layout](images/scatter-390.png) — An inherited fill rule originally hid SVG text. Scoping the rule to the index restored contrast. The narrow plot now has a compact coordinate system. Scatter domains follow the displayed medians. Other wide figures retain horizontal scrolling for readable text.
- [Measurement intervals](images/explorer-1440.png) and [paired comparison](images/comparison-1440.png) — Checked units, warning disclosure, missing-value dashes and matched axes. The full-size box, heatmap and scatter renders were also inspected separately. Status remains independent for each metric.

## Data and scale

A final interaction pass caught two issues with transitions. The current selection now follows pointer, search and keyboard changes across projections. Zoom during a switch to 2D retains the destination orientation. The final Canvas guide image after an interrupted switch matched a clean 2D reset at the same zoom.

The baseline has 147 registry points and 102 implementations. The Atlas provides first-release dates for 117 matching records and family metadata for 16. The date field is provisional. Unknowns remain unassigned. Only the classification audit supplies the displayed lineage or dialect-parent notes. A historical influence network would need additional reviewed evidence.

An in-memory test added 2,100 discovery fixtures without touching the registry. The first render made the outer catalog tracks too prominent. Reducing point size, track opacity and tick density leaves implemented records legible. Track isolation, exact-ID search and 36-entry pagination kept the synthetic records selectable. Measurement selectors remained at 102. This exercise checks layout and separation, not the quality of the forthcoming catalog.

Chrome exercised 1440, 390 and 320 pixel widths, a 412-pixel touch layout, and 1366-pixel camera tests with WebGL2 enabled and disabled. Screenshot heights were extended to show more of each page. Automated checks covered both palettes. Mobile testing used browser emulation. Physical devices, Safari, Firefox and formal assistive-technology testing remain outside this review.
