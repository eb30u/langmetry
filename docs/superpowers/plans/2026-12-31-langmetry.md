# Langmetry beta implementation plan

**Goal** — Turn the Milestone 100 snapshot into an interactive local research platform for developers and researchers. The user delegated all design and implementation decisions.

**Design and architecture** — A self-contained `website/langmetry/` with fragment navigation, local system type, an original calibrated L mark, a radial evidence plot, a searchable paged Atlas, aligned range plots and a two-implementation comparison. Use static HTML, CSS, JavaScript and a Python projection of v0.2. A hosted backend introduces unnecessary publication and privacy risks. Reusing the old explorer directly would couple the design to v0.1. Keep the playground adjacent for historical use. Package only named assets.

**Constraints** — No new benchmarks, registry additions, dataset changes, remote publication, history rewrites, fabricated licenses, rankings or metric promotions. Retain the local progress change and HEAD for evidence checks. Work inline on a new local branch with disk checkpoints in the Windows checkout. The audit ledger is `work/v351/langmetry-release-audit.md`.

## Review focus

Missing values stay absent. Experimental labels follow every comparison. Discovery cannot change measurement totals. Mobile controls remain keyboard accessible. Legacy files cannot leak into the site package.

## Tasks

- [x] 1. Build pinned projection and coverage chart. Projection parity and 2,100-record validation passed.
- [x] Capture desktop and mobile views. Verify share routes, exports and empty/error states.
- [x] 2. Build the reader and brand. Exercise Chrome, filters, charts, comparison, nulls, navigation and themes. Review fixes cover keyboard submission, invalid links, thermal warnings and empty scales.
- [x] 3. Update README, citation, registry introduction and website entry. Document provenance and packaging. Build allowlisted ZIP from tasks 1–2. Review changes and record checks in `docs/LANGMETRY_RELEASE.md`.
