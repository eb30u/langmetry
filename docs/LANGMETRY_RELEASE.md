# Langmetry · Milestone 100 beta release review

**31 December 2026 — Local candidate ready for review. Hold public distribution.**

The reader is complete and testable offline. The dataset and derived charts lack public distribution clearance. No push, deployment, new benchmark, registry addition or historical dataset edit was made.

## Deliverables

- [Research reader](../website/langmetry/index.html) and [build and catalog guide](../website/README.md)
- [English README](../README.md), [citation](../CITATION.cff), [mark](../website/langmetry/logo.svg), [GitHub banner](../website/langmetry/banner.svg) and [evidence chart](../website/langmetry/coverage.svg)
- Desktop captures of the [overview](images/overview-1440.png), [Atlas](images/atlas-1440.png), [Explorer](images/explorer-1440.png) and [comparison](images/comparison-1440.png)
- Mobile captures of the [overview](images/overview-390.png), [Atlas](images/atlas-390.png), [Explorer](images/explorer-390.png) and [comparison](images/comparison-390.png)
- [Visual quality review](TRANSIT_REVIEW.md) and [identity decisions](observatory-identities.json)
- Local archive `work/v351/langmetry-beta.zip` of 162,648 bytes. SHA-256 `6e45d66c08e434d3137afa3b8ba74aa05785a15c3d17223f3f1d05c7fbc969f8`. Extract to a new folder and open `index.html`. The 14 files contain the Transit Instrument reader, projected data including sorted sample values, graphics, two fonts and their OFL notices. The archive excludes original tables, implementation sources, historical pages, Git objects and operational files. The research checkout supplies direct links to those tables and sources.
- Recovery copy `work/v351/langmetry-before-observatory.zip` preserves the previous seven-file site, SHA-256 `39122a0a21351d189e08155976907e8dc98ab2638f007370b6ca5d14ac66f152`. Extract to a separate folder. `work/v351/langmetry-original-sources.zip` retains its builder, tests, screenshots and documentation. All three archives passed ZIP integrity checks.

## Provenance and scope

The starting checkout at `8ab0c4e` was 35 commits ahead of the locally recorded `origin/main` at `f901fe4`. No remote state was queried. Work is on local branch `langmetry-beta`. The existing unstaged `registry/progress.json` records the starting HEAD and was left alone. A separate directory isolates the reader while keeping the research environment available. The old playground moved to `website/playground.html`. Legacy reports, frozen bundles and the old explorer retain historical names and claims.

The older operational handoff describes a 42/60 correctness split. Later commit `502b05b` unified the suite. The original README’s five-entry timing pilot and progress registry’s 60 legacy benchmarks describe earlier work. Use [final validation](../datasets/v0.2-beta/jsonl/validation.jsonl) for the new reader. The measurement baseline is `289993f`, the export head is `f080a40` and the LF-normalized bundle was recorded in `5466697`. Preregistration bytes match commit `9c58667`. Three [amendments](v351/) record the environment guard, run alternatives and restart recovery.

Both snapshot checksum lists matched disk, covering 91 v0.1 and 54 v0.2 files. The v0.2 verifier checked 11 tables and 20,256 rows. The historical v0.1 live-source comparison is inappropriate after the Icon change. The ignored old ZIP is outside the Git comparison and excluded from delivery.

## Scientific interpretation

147 registry entries include 100 implemented languages and two implemented dialects. The other 45 have no implementation here. All 102 manifests passed schema validation. Offline rescoring of saved V3.5 transcripts yielded 118,223 passing checks. These tests establish observed conformance only.

72 implementations qualified for native screening. The archive records 259 sessions across panels, with 248 completions and 11 failures. **Correction to the historical results narrative, section 3** — 65 implementations have warm observations. Of these, 64 contributed three sessions and Groovy contributed two. The other 37 have no warm measurements. The original narrative remains intact.

The 1,326 final implementation–metric pairs contain 221 Stable, 356 Experimental, 107 Insufficient Evidence, 564 Unavailable and 78 Unsupported decisions. Every row has `publish=false`. No metric is Verified or independently reproduced. Warm latency and throughput have five and seven Stable results respectively. Both cold startup and clean build lack sufficient replication for stability. Thermal clearance is unknown even for some Stable rows. The reader preserves recorded warnings and evidence reasons. Memory and CPU are uncalibrated replay estimates. The one-host workload cannot establish language rankings or inferential confidence limits.

## Verification

- The offline Python suites passed 98 tests and the legacy dashboard passed synthetic assertions. Two unclosed-reader `ResourceWarning` messages appeared at `benchmarks/v351/screen.py:221`. The progress checker passed with a stale Rust V3.5 pilot metric warning. Neither warning changes the pinned final table. Maintenance of the historical probe and pilot is separate work.
- Five release tests checked the projection against every validation row, sample series, identity collisions, discovery validation, path screening and exact archive membership and bytes. The builder also checks sample extrema and medians. The orbital reader passed WebGL2 and forced Canvas camera tests, profile selection, collision checks and 35 local download target checks. The matrix and list views use the same records.
- Chrome exercised widths 1440, 390 and 320, theme persistence, profile dialogs, keyboard navigation, pagination, status filters, empty results, missing values, log scales, comparison links, invalid routes and chart downloads. No external requests or page exceptions occurred on the normal offline path. A 412-pixel touch simulation checked an additional 2,100 in-memory discovery fixtures, unchanged measurement totals, comparison isolation and missing-data recovery. No real discovery catalog was imported.
- Automated axe checks with WCAG 2.0 and 2.1 A/AA tags reported no violations on the seven initial views in both themes. These checks cover Chrome emulation. Physical devices, other browser engines, assistive technology and independent scientific replication remain untested.

## Publication gates

1. **Rights owner** — Record ownership and license decisions for code, data, figures, discovery metadata and documentation. No root license was present. 100 implementation manifests declare `unspecified`. Hy and ReScript declare MIT, which alone does not establish redistribution rights for dependencies. Resolve compiler, runtime, vendored code and binary provenance separately. The dataset manifest explicitly restricts distribution. The bundled Space Grotesk and IBM Plex Mono notices apply only to their respective fonts. Review the provisional PLDB fields and references before distribution.
2. **Privacy and packaging reviewer** — Confirm host consent and inspect the exact release bytes. At baseline, 60 tracked files matched local-path or key-name indicators, including 52 benchmark files. Some are documentation examples. Home-directory markers appear in historical benchmark results. A limited Git patch scan found no matches for selected token formats and private-key headers. This cannot exclude other secrets, personal metadata or content in binaries. The candidate ZIP scan found no such path or credential markers. `.tools` matches in the reader refer to a CSS class.
3. **Repository maintainer** — Keep the existing history private pending review. The tracked Squirrel executable already appears at `f901fe4`. Historical PureScript `.spago` content was removed in `aea2416` but remains in history. Also review tracked `CONERR$`, `err.txt`, raw results, the release handoff, old reports and scheduled CI. Exclude local logs, private sessions, tools, environment files and ignored archives. Use a separately reviewed source export if releasing code. The website ZIP is a reader-only candidate. Never upload the entire checkout.
4. **Research reviewer** — Retain the host limitation, metric-specific grades, methodological amendments, failed sessions and correction above. A public descriptive preview would still require a recorded decision on distribution of derived metrics. Preserve the frozen evidence and document any future release authorization separately.
5. **Project owner** — Authorize the specific repository and hosting actions only after the above reviews. The candidate retains `noindex` and a local-preview notice. Before any approved launch, update those notices and citation location, rebuild, rerun the checks and record the new digest.
