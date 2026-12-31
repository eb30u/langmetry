# Langmetry research reader

Open `langmetry/index.html` directly. The parent `index.html` forwards fragment links. Only `langmetry/` contains the new reader. The historical calculator is at `playground.html`. Its scripts, old research dashboards, `explorer-data.js` and the local v0.1 ZIP remain separate. Never serve the repository root or the entire parent website directory as a release.

## Build and verify

From the repository root with Python 3.12, run the following offline steps. The builder pins the v0.2 checksum manifest and checks its files before writing. The ZIP contains 14 named files, uses fixed timestamps and excludes the full dataset, legacy site and private session records. It includes sorted sample values. Use the checkout for source links and direct downloads of the complete research tables.

```powershell
py -3.12 -B scripts/langmetry.py --package
py -3.12 -B -m unittest discover -s tests -p test_langmetry.py
```

The archive is `work/v351/langmetry-beta.zip`. It contains derived data and remains subject to the same release restrictions. The package marker scan only checks selected strings. Review the exact bytes and rights before any distribution.

The browser checks use installed Chrome, Node 24 and temporary QA packages. The reader has no runtime dependencies or remote fonts. Omit `CAPTURE` to leave existing screenshots alone.

```powershell
$qa = Join-Path $env:TEMP 'opencode\langmetry-qa'
npm.cmd install --prefix $qa --ignore-scripts --no-audit --no-fund playwright-core@1.56.1 @axe-core/playwright@4.11.0
$env:NODE_PATH = Join-Path $qa 'node_modules'
$env:CAPTURE = '1'
node tests/langmetry.cjs
node tests/langmetry-catalog.cjs
node tests/langmetry-spatial.cjs
node tests/langmetry-access.cjs
```

## Design and data

The Transit Instrument shows one point per canonical ID. The three implemented tracks use `implementations.compiler_kind` (52 compiler, 48 interpreter, two runtime). They include the two dialects. The other tracks contain 42 awaiting-runtime and three planned registry entries. A future catalog is split alphabetically into tracks of up to 96 names. Each track begins at noon in 2D and proceeds clockwise. Inclination, radius, lighting and depth are visual aids. No distance or crossing denotes influence, chronology, quality or performance.

`instrument.js` projects camera coordinates into a single WebGL2 instanced draw and uses those same coordinates for the Canvas fallback, picking and label placement. Drag, pinch, use the zoom buttons or Ctrl-wheel. Arrow keys cycle records and Enter opens a profile. Select a legend item to isolate that track. Timeline years are provisional first-release fields, not dates of invention. Unknown dates have their own section. The Index pages 36 names at a time and includes an accessible evidence matrix.

`scripts/langmetry.py` builds `data.js`, `coverage.svg` and `banner.svg`. `plots.js` derives type 7 quartiles and 32-bin histograms from the retained sample series. Histogram heights scale independently per row. Scatter plots require both medians. Hover for the two validation labels. Heatmap intensity is relative to each column's highest selected median. The colored edge gives the validation status. Missing medians never become zero observations. On narrow screens, scroll wide matrices and long plots within their frame. The URL `#compare/<id>/<id>` stores the pair. A local copy action omits the filesystem path. An HTTP(S) view copies the URL.

The reader bundles Latin WOFF2 files from `@fontsource-variable/space-grotesk` and `@fontsource/ibm-plex-mono`, both version 6.0.2. Keep `Space-OFL.txt` and `Plex-OFL.txt` with the corresponding fonts. No external font requests are required.

## Discovery adapter

The existing local `registry/candidates.json` supplies provisional history only for records matched by slug and name, or by the explicit [identity rules](../docs/observatory-identities.json) checked against registry aliases and source URLs. The canonical `c-minus-minus` record receives the C-- reference. C stays undated. LabVIEW G and the architecture-specific Assembly lead remain outside the join. Raw leads are untouched. Classification audit notes and registry tags supplement family and lineage fields. The builder never guesses families from backend or tag similarity.

No external catalog is included. After independent review, pass `--catalog <reviewed-file.json>` to the builder. Expect a UTF-8 JSON array of objects with exactly `id` (unique lowercase letters, digits and hyphens), `name` (display text) and `source` (HTTPS attribution without credentials or query). Resolve aliases and overlaps with registry IDs before import. Maintain the review record, rights, provenance and input checksum separately. Validation checks structure, never the authenticity of an audit.

New IDs appear only as discovery entries. They cannot supply tests, timings or classifications to the frozen campaign. An ordinary build without the flag restores the shipped snapshot. The baseline parity test deliberately requires an empty external catalog. A future integrated version will need a separate pinned input and updated release tests.
