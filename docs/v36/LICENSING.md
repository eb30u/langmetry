# V3.6 Licensing and Redistribution Inventory

- **Mission:** D06 (licensing inventory and redistribution/privacy review gates, BRIEF §15–§16).
- **Non-negotiable boundaries:** This document **selects no license**, relicenses nothing, grants no redistribution permission, and provides no legal advice. No files outside `docs/v36/DEPENDENCIES.md`, `docs/v36/LICENSING.md`, and `work/v36/D06/` were modified. No network, probes, builds, calculators, timing measurements, or third-party binaries were executed.
- **Companion document:** `docs/v36/DEPENDENCIES.md` details dependency locations, versions, lockfiles and local-only caches.
- **Evidence basis:** `work/v36/D06/evidence/d06_complete_inventory.json`, `work/v36/D06/evidence/d06_supplemental.json`, and prior D06 partial JSONs (retained unchanged), plus A06 corrected lock `runtimes/toolchains.lock.json` and its cached upstream evidence. Tracked status was verified by reading `.git/index` (737 entries, version 2) directly in Python.
- **Path hygiene:** Only repository-relative paths appear below. Host user-profile paths, machine identifiers and absolute checkout paths found during the privacy scan are deliberately redacted/not reproduced.

## 1. Official upstream vs local metadata vs unknown (evidence rules)

This inventory never equates "a license string in a local file" with "verified redistribution rights":

1. **Official upstream text-verified (Class A):** Upstream `LICENSE` text was fetched in prior authorized A06 work from an immutable release/tag URL; its SHA-256 and byte size are recorded in `runtimes/toolchains.lock.json` `licenses` and in `work/v36/A06/evidence/upstream/license_summary.json`. **D06 re-verified that all 12 cached text files under `work/v36/A06/evidence/licenses/` still match the lock's `license_text_sha256` (12/12 match).** GitHub API SPDX IDs (`github_api_spdx_id`) are registry classifier output — for 5 of the 12 text-verified tools the GitHub API returned `NOASSERTION` even though A06's text inspection identified standard terms. Text inspection of hash-verified text is the stronger evidence here.
2. **Local manifest/registry metadata only (Class B/C):** `meta.json` `license` values, `package.json` `license` fields, npm packument `license` fields, and `registry/candidates.json` `license` strings. They are claims in metadata, not license grants, and some explicitly come from unverified upstream clues.
3. **Source-file license headers (local upstream notice text):** Header text physically present inside tracked source files (e.g. GPL-3.0+ / GCC Runtime Library Exception notice in `libc.def`, SPDX MIT tag in `fennel.lua`). Reliable as to what the header says locally, subject to verifying provenance of the copy.
4. **Unknown / unverified (Class D):** Missing license text, `unspecified` fields, `null` license fields, fetch errors, or upstream terms not present in local evidence. Marked unknown — never guessed or silently upgraded.

## 2. Project-wide licensing status: NO project-wide license granted

Verified facts:

- **No root license file:** `LICENSE` does not exist on disk and is not tracked. In the entire git index (737 files), **0 files** are named `LICENSE`, `LICENCE`, `COPYING` or `NOTICE` (or dotted variants). The only license text files found by D06's earlier walk are inside gitignored local build caches (`implementations/gleam/build/.../LICENCE`, `implementations/purescript/.spago/p/.../LICENSE`) — untracked and not redistributed via git.
- **Citation metadata has no license:** `CITATION.cff` has no top-level `license:` field.
- **Explicit README disclaimer (`README.md`):** `"No project-wide license has been granted. Check individual files and dependency notices before reuse."`
- **Manifest schema (`spec/manifest.schema.json`):** `license` is `"SPDX identifier or short license name; \"unspecified\" when unknown."` `spec/SPEC.md` contains **0 mentions** of `license`/`licence` — the schema never defines whether `license` refers to the calculator source code written for this repo, the target programming language's license, or the toolchain's license. `scripts/validate_manifests.py` checks only that `license` is a non-empty string (explicitly allowing `'unspecified'`), not that it is valid SPDX or supported by evidence.
- **Per-implementation `meta.json.license` distribution across 102 manifests:**
  - `unspecified`: **100**
  - `MIT`: **2** — `hy` and `rescript`.
  - Neither `hy` nor `rescript` has any license text file in its directory or copyright/license header evidence recorded here; their `meta.json` `notes` state only runtime facts (`hy`: "Runs on Python 3.14 via Hy 1.3.1; uses only Python's standard math library."; `rescript`: ReScript 12.3.1 build and Node shim notes). There is no recorded license-grant provenance for why these two calculator manifests say `MIT` while the other 100 say `unspecified`.
- **Consequence:** Code written in this repository has **no explicit license grant to reuse, modify, or redistribute** unless rights are granted by the owner/rights-holder. The two `MIT` manifest fields are unverified local metadata (Class B/C) and must not be treated as a repo-wide default. D06 did **not** change any `meta.json` license field or add a license file.

## 3. Toolchain license evidence from A06's corrected lock

`runtimes/toolchains.lock.json` (SHA-256 `3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750`, verified current by D06) contains a `licenses` table with **19 entries** — the same 19 distinct tools appearing in its 44 disabled `candidate_archives` records. The lock's default `targets` authorize **only `system-only` resolution (20 entries; 0 archive installs)** and the lock caveats repeatedly state: `"Lock stores upstream URLs and hashes only; binaries are not redistributed by this repository."` That statement holds **only while binaries are not redistributed** — bundling archives, caching install trees into releases, or shipping SDK binaries triggers each upstream license.

### 3.1 Breakdown of the 19 lock license entries

| Tool (lock key) | `reviewed_license` (verbatim from lock) | Evidence basis (`license_text_verified` etc.) | Key caveats from lock (summarized) |
|---|---|---|---|
| `autohotkey` | `GPL-2.0` | Text verified (hash matches lock); GitHub API `GPL-2.0` | GPL-2.0 copyleft terms apply to redistributing unmodified/modified AutoHotkey binaries. |
| `eui` (OpenEuphoria) | `MIT (text-verified; GitHub API reported NOASSERTION)` | Text verified (hash matches lock); GitHub API `NOASSERTION` | License terms verified from text; separate checksum caveat: `eui` archive SHA-256 is A06's local-computed hash only, **not** upstream-published checksum verification (cross-ref `docs/v36/TOOLCHAINS.md`). |
| `fantom` | `AFL-3.0` | Text verified (hash matches lock); GitHub API `AFL-3.0` | Academic Free License v3.0 verified from license text. |
| `go` | `BSD-3-Clause (text-verified: all three clauses including non-endorsement present; API NOASSERTION)` | Text verified (hash matches lock); GitHub API `NOASSERTION` | All 3 BSD clauses verified from cached text. |
| `java` (Temurin JDK 17) | `GPL-2.0 with Classpath Exception (text-verified Classpath terms present)` | Text verified (hash matches lock); GitHub API `NOASSERTION` | JDK itself under GPLv2; Classpath Exception links application classes. Redistribution of JDK vs application classes differs. |
| `node` (Node.js) | `MIT (Node.js license text) with bundled third-party licenses (API NOASSERTION)` | Text verified (hash matches lock); GitHub API `NOASSERTION` | Cached `LICENSE` text is 156,381 bytes — includes bundled third-party component licenses that must accompany binary redistribution. |
| `nu` (Nushell) | `MIT` | Text verified (hash matches lock); GitHub API `MIT` | MIT terms from license text. |
| `purs` (PureScript compiler) | `BSD-3-Clause compiler header with bundled third-party notices; static GMP under LGPL-3.0 on Linux binaries` | Text verified (hash matches lock); GitHub API `NOASSERTION` | Compiler header BSD-3-Clause, large bundled third-party notice collection (266,251-byte LICENSE file), plus **static GMP under LGPL-3.0 on Linux binaries** — LGPL static-linking/redistribution obligations are platform-specific and require review before bundling Linux `purs` binaries. |
| `pwsh` (PowerShell) | `MIT` | Text verified (hash matches lock); GitHub API `MIT` | MIT terms from license text. |
| `ring` | `MIT` | Text verified (hash matches lock); GitHub API `MIT` | MIT terms from license text. |
| `tl` (Teal for Lua) | `MIT` | Text verified (hash matches lock); GitHub API `MIT` | MIT terms from license text. |
| `umka` | `BSD-2-Clause` | Text verified (hash matches lock); GitHub API `BSD-2-Clause` | BSD-2-Clause terms from license text. |
| `coffeescript` | `MIT (npm packument metadata field only; license text NOT verified locally)` | **Not text-verified** (`license_text_verified: false`); npm packument field `MIT` | Registry metadata field only; tarball LICENSE text not verified locally. |
| `elm` (npm compiler package) | `BSD-3-Clause (npm packument metadata field only; license text NOT verified locally)` | **Not text-verified**; npm packument field `BSD-3-Clause` | npm packument field only (compiler wrapper package; distinct from Elm library packages `elm/core`, `elm/json`). |
| `livescript` | `MIT (npm packument metadata field only; license text NOT verified locally)` | **Not text-verified**; npm packument field `MIT` | npm packument field only. |
| `spago` | `BSD-3-Clause (npm packument metadata field only; license text NOT verified locally)` | **Not text-verified**; npm packument field `BSD-3-Clause` | npm packument field only. |
| `rescript` (compiler npm package) | `(LGPL-3.0-or-later AND MIT) (npm packument metadata field only; license text NOT verified locally)` | **Not text-verified**; npm packument field `(LGPL-3.0-or-later AND MIT)` | Note contrast: ReScript compiler npm metadata reports `(LGPL-3.0-or-later AND MIT)` whereas `implementations/rescript/meta.json` declares calculator `license: "MIT"`. Confirms `meta.json.license` cannot be assumed to describe the toolchain. |
| `rebol3` | `Not verified from cached license text in A06 evidence` | **Not verified** (`license_text_verified: false`) | Upstream license text not cached/verified. Unknown here — do not guess. REBOL execution also remains under separate B06 safety hold. |
| `zig` | `Not verified from cached license text (upstream commonly MIT — owner must confirm)` | **Not verified** (`license_text_verified: false`); `work/v36/A06/evidence/upstream/license_summary.json` records a `404` fetch error for its LICENSE URL | Lock itself explicitly says "upstream commonly MIT — owner must confirm". Treated as **unconfirmed** in this inventory. |

### 3.2 What A06's evidence does and does not cover

- It covers **19 selected tools** out of the 102 implementation runtimes/compilers (52 compilers, 48 interpreters, 2 runtime kinds in current manifests). For the majority of toolchains on host PATH or in `.tools/`, **license texts are not inventoried or verified locally** — their licenses are **unknown from this inventory** (not "free to redistribute").
- Local caches (`.tools/` SDKs, jars such as `bsh-2.0b6.jar`, LPeg `lpeg.dll`, Octave-bundled SymPy, `.env/npm` node_modules, PureScript `.spago/`, Gleam `build/`) contain upstream software under their own licenses. Because `.tools/` and `.env/` and those build folders are gitignored/absent from the git index, they are **not redistributed by git push of tracked files**. They **are** redistribution surfaces if anyone publishes prebuilt release bundles, Docker images containing caches, or A06 archive candidates.

## 4. Local package/cache license metadata (Class C — local only, not tracked)

- **PureScript `.spago/` (gitignored):** `effect-4.0.1` and `prelude-6.0.4` local `package.json` both state `"license": "BSD-3-Clause"`, and both local `LICENSE` files (1,455 bytes, SHA-256 `d1ceeb89b7cce8e527167e969128601a80628f229f29db8a1f0111a9dd35375f`) contain the BSD redistribution notice text (`Copyright 2018 PureScript`, three-clause text). Tracked `spago.lock` records versions and sha256 integrity hashes but does not store license fields. Packages are untracked locally; compiled JS output under `output/` is also gitignored.
- **Gleam `build/` (gitignored):** `gleam_stdlib` local `LICENCE` (10,777 bytes) begins with Apache License Version 2.0 header (`Apache License, Version 2.0, January 2004`). Package is untracked; if Gleam compiles/bundles stdlib into distributable artifacts, the Apache-2.0 terms apply to that component.
- **Local `.env/npm` tree (gitignored, 159 top-level packages installed):** `license` fields read from local `package.json` files (metadata fields only, **not** verified license text):
  - `MIT`: 107
  - `ISC`: 18
  - `BlueOak-1.0.0`: 14
  - `BSD-3-Clause`: 6
  - `None` (missing or null license field): **4** — packages lacking a local license field; would require upstream review before bundling
  - `(LGPL-3.0-or-later AND MIT)`: 2
  - `BSD-2-Clause`: 2
  - `Python-2.0`: 1, `Apache-2.0`: 1, `CC-BY-3.0`: 1, `CC0-1.0`: 1, `Unlicense`: 1, `(MIT OR CC0-1.0)`: 1
  - None of these 159 packages is tracked in git. License metadata is relevant only if the local npm tree is bundled or redistributed.

## 5. Vendored third-party source files inside tracked implementation sources

Two implementations include **upstream third-party source files tracked in git and listed in `meta.json.source_files`** while their `meta.json.license` is `"unspecified"` and the repository contains **zero tracked license text files**:

### 5.1 Fennel — `implementations/fennel/fennel.lua`

- **Status:** Tracked in git index; listed in `implementations/fennel/meta.json` `source_files` (`["calc.fnl", "fennel.lua"]`); used by the build step to compile `calc.fnl` to `calc.lua`.
- **Size & hash:** 302,186 bytes, SHA-256 `e8cc76d1de750d7f9d2023c3f2ea4525ec13a19e8e806e96d5159bcd2d3c0520`. (`calc.fnl` itself is ~20 KB; most of the Fennel source byte total is this vendored compiler — Fennel accounts for the large majority of Fennel's `source_total_bytes` of 322,634 in the frozen dataset snapshot.)
- **License notices present in file:** Line 1 `-- SPDX-License-Identifier: MIT` and line 2 `-- SPDX-FileCopyrightText: Calvin Rose and contributors` (only SPDX occurrence in the file).
- **License text missing locally:** The full MIT permission grant text (`"Permission is hereby granted..."`) is **absent** from `fennel.lua`, and no Fennel `LICENSE` file exists anywhere in tracked files. SPDX short identifiers are a tagging convention; MIT terms require including the copyright notice and permission notice with copies/substantial portions. Compliance of redistributing this vendored file as-is is therefore an **open owner review item** (obtain and include the upstream Fennel 1.6.0 MIT LICENSE text — action not taken by D06).
- **Version provenance:** Embedded version string `"1.6.0"` appears once in the vendored file (local source string), while `meta.json` `compiler.version` is `null` (unpinned). Exact upstream tag byte-equivalence of `fennel.lua` against official Fennel 1.6.0 release was not verified offline by D06 (Class B local metadata).

### 5.2 GNU Modula-2 definition files — `implementations/modula-2/libc.def` and `libm.def`

- **Status:** Both tracked in git index and both listed in `meta.json.source_files` (`["calc.mod", "libm.def", "libc.def", "build.sh", "mapmods.py", "run.py"]`). `meta.json.license` is `"unspecified"`, `compiler` is `GNU Modula-2 (gm2)` `13.3.0`.
- **Hashes and notices (verified from full file headers):**
  - `libc.def`: SHA-256 `ffb330f18b2033b217c997bd5a664c720e96ac488bcc6ba5d82dcf195788c43d`. Header: `Copyright (C) 2001-2023 Free Software Foundation, Inc.`, contributed by Gaius Mulley, `"This file is part of GNU Modula-2"`, licensed under **GNU GPL either version 3 or (at your option) any later version** (`GPL-3.0-or-later`), with additional permissions under the **GCC Runtime Library Exception, version 3.1**.
  - `libm.def`: SHA-256 `fdcc1867ec6c0a4e6fa3bc699ea118b17d26d8f53c7a88c2e0210a9b1dbf0ee2`. Header: `Copyright (C) 2003-2023 Free Software Foundation, Inc.`, same GNU Modula-2 **GPL-3.0-or-later** notice; full header also includes the **GCC Runtime Library Exception 3.1** grant (verified in complete header text).
- **Redistribution implications for owner review (no decision made):** These are copied upstream FSF files inside the repository with no accompanying GPL-3.0 license text or `COPYING` file. GPL distribution obligations (and scope of the Runtime Library Exception when compiling/linking `calc.mod` into binaries) require owner/legal review before redistributing source bundles or compiled Modula-2 binaries. Exact byte correspondence of these two local copies to official `gm2` 13.3.0 source headers was not verified offline (no gm2 source tarball in local lock evidence) — Class B/C local header evidence.
- **Local-only `.m2defs/`:** `implementations/modula-2/.m2defs/` is ignored by `implementations/modula-2/.gitignore` and holds additional local GM2 definition files/links (4 inaccessible reparse-point files on this host). Local only — exclude from any release archive.

## 6. Tracked compiled binaries, local binaries, and website assets

### 6.1 Tracked compiled binaries in git (2 found via content/binary scan of git index)

| Path | Bytes | SHA-256 | What it is (evidence) | Licensing / redistribution concern |
|---|---:|---|---|---|
| `implementations/squirrel/sq-double.exe` | 774,184 | `deb36195b7204deabf134b5b03f654096d1db9ce89375d761077b3b475c6d011` | Prebuilt Squirrel executable; **not** in `meta.json` `source_files` (`["calc.nut", "run.py"]`). Intentionally un-ignored by `implementations/squirrel/.gitignore` (`!sq-double.exe` overrides root `*.exe`). | `README.md` says: `"Use Python 3 and Squirrel 3.1 built with SQUSEDOUBLE. Supply sq-double.exe locally or a matching sq on PATH."` This contradicts intentionally committing the binary. Squirrel license text is **not present in tracked files**, binary build provenance/source correspondence is unverified, and no license notice accompanies the binary. **High-priority owner redistribution decision.** |
| `implementations/objective-c/calc` | 51,656 | `02e520dbf806aeb31617aae48f8b06bd3d7e7f564c74d52f6688bcad9def9756` | **64-bit ELF Linux executable** (magic bytes `7f 45 4c 46`, little-endian ELF class 2), **not** in `meta.json` `source_files` (`["calc.m", "build.sh", "run.sh"]`). No `implementations/objective-c/.gitignore` exists and root `.gitignore` does not ignore extensionless `calc`. | Compiled ELF binary committed to git with no license notice, no build provenance note, and unknown static/dynamic runtime linkage terms (Objective-C runtime / Foundation or GNUstep libraries). Platform is Linux while current host/repo is Windows. `meta.json.license` is `unspecified`. **High-priority owner redistribution decision.** |

*(Note: prior D06 `git_probe.py` reported only 1 tracked binary because its extension list omitted extensionless executables; D06's content/magic check found both.)*

### 6.2 Local-only untracked/ignored binaries and archives (not in git index)

- `website/polycalc-beta.zip` (2,571,486 bytes) is **ignored_untracked** (root `.gitignore` line 20 explicitly ignores it). Its contents and licensing provenance were not unpacked by D06 (no untrusted archive extraction needed). Must remain excluded from releases unless separately reviewed.
- `implementations/scala/calc.jar` and `implementations/kotlin/calc.jar` are **ignored_untracked** via per-implementation `.gitignore` rules.
- 31 local `.exe` and 36 local `.dll` files under `implementations/` (local compiler outputs and runtime DLLs such as GnuCOBOL `libcob-4.dll`, Crystal `gc.dll`/`iconv-2.dll`, COBOL GMP/libiconv/libintl/pdcurses DLLs) are untracked/ignored local build outputs, not committed source. If someone creates a source zip by copying the directory tree instead of exporting git tracked files, **these unreviewed third-party DLLs/binaries would be redistributed accidentally**. Use `git archive` (tracked files only) or explicit filters for any release archive, and review the tracked binaries above first.

### 6.3 Website fonts and new Observatory site (`website/langmetry/`)

- **All 14 files in `website/langmetry/` are currently untracked in the git index** (`untracked_not_ignored` — neither tracked nor covered by gitignore). They are working-tree files of the new site that `website/index.html` now redirects to.
- Two bundled font files with matching SIL Open Font License 1.1 texts locally present:
  - `website/langmetry/plex.woff2` (14,672 bytes) with `website/langmetry/Plex-OFL.txt` (4,363 bytes): header `"Copyright © 2017 IBM Corp. with Reserved Font Name \"Plex\""`, SIL Open Font License Version 1.1 (26 February 2007).
  - `website/langmetry/space.woff2` (24,924 bytes) with `website/langmetry/Space-OFL.txt` (4,402 bytes): header `"Copyright 2020 The Space Grotesk Project Authors"`, SIL Open Font License Version 1.1.
- **Assessment:** Keeping each OFL text file alongside its font in the same directory is good bundling practice. OFL-1.1 redistribution conditions (license text inclusion, copyright notices, Reserved Font Name rules for modified fonts — modification status of `.woff2` files unverified by D06) appear supported by the local pairings, **but** because both fonts and their OFL files are untracked, committing/publishing `website/langmetry/` must include the OFL files or the fonts will lose their accompanying license text. Whether font files are unmodified upstream releases is unverified offline (Class C).

## 7. Datasets, registry metadata, and third-party data sources

### 7.1 Dataset licensing and release status

Both dataset bundles (`datasets/v0.1-beta` 92 tracked files, `datasets/v0.2-beta` 55 tracked files — 147 tracked files total) are **tracked in git**, yet their own cards/limitations explicitly prohibit or defer public release/licensing:

- `datasets/v0.2-beta/DATASET_CARD.md` line 7: ``Release status: `LOCAL ONLY - PENDING RIGHTS AND USER RELEASE AUTHORIZATION` ``
- `datasets/v0.2-beta/DATASET_CARD.md` lines 41–42: scientific publication, public rankings and public release are `No-Go` without separate review and explicit user authorization. Line 52: `"Runtime/compiler licenses are mostly unspecified; rights review is open."`
- `datasets/v0.2-beta/LIMITATIONS.md` line 24: `"Unlicensed or unspecified implementation licenses require rights review"`
- `datasets/v0.1-beta/LIMITATIONS.md` line 5 (verbatim): `"Review ownership, per-implementation licensing, dependency and toolchain terms and consent for host fingerprints before publication. No public dataset license is granted. No binaries or raw host plans are included."`
- Dataset `DATASET_CARD.md` / `schemas` contain `license` as an implementation table column (copied from `meta.json` — 100 `unspecified`), not a license granted for the dataset as a whole.

**Tension to resolve by owner (not by D06):** Files marked `LOCAL ONLY` and "No public dataset license is granted" are committed in the git index of a repository associated with `https://github.com/eb30u/langmetry`. D06 does not know whether the remote repository is currently private or public, and performed no network checks. Before pushing or making any repository public, the owner must explicitly decide dataset licensing/redistribution rights and whether these tracked dataset bundles belong in the public release — keeping frozen historical files immutable (do not rewrite historical datasets in place to change their status without a documented owner-approved policy record).

### 7.2 PLDB-derived candidate metadata (`registry/candidates.json`)

- `registry/candidates.json` contains **503 candidate records**; **25** carry non-null `license` strings (e.g. `"Apache License"`, `"BSD license"`, `"GNU General Public License"`). Each candidate's `source` field is a `https://pldb.io/concepts/...` URL.
- `registry/POLICY.md` line 157 explicitly states that candidate names, dates, links and **license clues derive from PLDB** (`https://pldb.io/readme.html`), that summaries "supply unverified word matches for ... license names", and: **"These are research leads only."**
- Therefore candidate `license` strings are **unverified third-party-derived research metadata (Class D)**, not authoritative license determinations. PLDB's own data license/attribution terms are **not present in local license files** (unknown in this inventory) — owner should confirm PLDB attribution/license compliance before redistributing derived candidate metadata publicly.

## 8. Privacy, host fingerprints and sensitive local paths

D06 scanned tracked text/JSON/CSV/MD/Python/HTML/JS/CSS/YAML/TOML/CFF files and untracked `website/langmetry` text assets for absolute user-profile paths, absolute checkout paths under drive `D:`, and the local machine brand token (counts recorded with redacted samples in `d06_complete_inventory.json`):

### 8.1 Findings in tracked public-facing / result files (require owner review)

| Location (repo-relative, tracked) | What the scan found | Category |
|---|---|---|
| `website/languages.js` and `website/languages.json` | 17 occurrences **each** of absolute checkout paths (`<DRIVE-D>:\Polycalc\implementations\...`) | Public website data embedding local absolute machine paths. Not historical benchmark evidence — candidate for owner-approved sanitization (not done by D06). |
| `benchmarks/results/latest.json` | 405 absolute drive-`D:` path occurrences + 7 local machine-brand token occurrences | Benchmark result artifact containing local host identifiers. |
| `benchmarks/results/correctness.json` | 17 absolute checkout path occurrences | Correctness result artifact containing local absolute paths. |
| 12 files matching `benchmarks/results/raw/bench-20261229T*.json` | **1,029 total occurrences** of the local machine-brand token across those 12 raw benchmark files | Raw measurement host metadata (hardware/machine strings). Preserve frozen/raw evidence immutability — control public release scope rather than rewriting history. |
| `ENVIRONMENT.md`, `implementations/angelscript/README.md`, `implementations/koka/build.cmd` | 1, 1, and 3 occurrences respectively of hardcoded local checkout path `<DRIVE-D>:\Polycalc` | Documentation / active build script portability issue and local path disclosure (`koka/build.cmd` hardcoding is also a build portability defect). |
| `docs/v3/RELEASE_READINESS_100.md` | 2 occurrences of a local backup archive path under a drive-`D:` backup folder | Historical documentation (preserve unchanged per BRIEF; exclude from public export or disclose knowingly). |

### 8.2 False positives and non-findings (important context)

- **Synthetic test fixtures and sanitizer regexes:** Matches for Windows user-profile path prefixes and POSIX user-home prefixes inside `benchmarks/v3/test_metrics35.py`, `benchmarks/v3/test_unit.py`, `benchmarks/v351/test_v351.py`, `benchmarks/v3/beta35.py`, and `scripts/check_beta35.py` are **deliberate synthetic redaction test inputs** (dummy placeholder paths such as an example user-profile folder named `PRIVATE_SECRET` or `example`, plus a synthetic home-directory path containing the local machine-brand token, used to test path redaction) and regex patterns (`beta35.py` already includes a path/secret redaction regex). They are **not** real user-profile leaks and must not be "cleaned up" in ways that weaken secret/path redaction tests.
- **New Observatory untracked files:** The scan found **0** sensitive host path or machine-token hits in any of the untracked `website/langmetry/` files (`data.js`, `app.js`, etc.).
- **Datasets:** D06 found **0** user-profile paths, drive-`D:` paths, or machine-brand strings in `datasets/` files. However, `datasets/v0.2-beta` includes `jsonl/environments.jsonl` and `schemas/environments.json` containing a **`cpu_model` field** (1 environment row, 1 occurrence in `.jsonl` and 1 in schema), and v0.2 `DATASET_CARD.md` describes single-machine Windows sessions with raw measurement samples retained (`raw_samples` 15,404 rows per card). Host hardware fingerprints and single-machine identifiability are explicitly subject to owner consent/rights review per v0.1/v0.2 `LIMITATIONS.md` and BRIEF §16 ("Keep restricted datasets, raw private logs and sensitive machine information local").

## 9. Summary of decisions reserved for the owner (nothing selected or executed by D06)

| # | Decision area | Current state (evidence) | Options / review required from owner |
|---|---|---|---|
| 1 | **Project-wide code & documentation license** | No `LICENSE` file, no `CITATION.cff` `license` field, README explicitly grants no project-wide license | Owner alone may choose/grant a license (or keep private/all-rights-reserved). Do not assume MIT. BRIEF §15 requires owner approval for unresolved distribution rights. |
| 2 | **`meta.json` `license` semantics & values** | 100 `unspecified`, 2 `MIT` (`hy`, `rescript`) with no provenance; field meaning undefined in `SPEC.md` | Define whether field describes calculator source or toolchain; verify authorship/provenance of calculator code; only then correct manifest fields under policy rules (do not rewrite frozen correctness registry hashes silently). |
| 3 | **Vendored Fennel compiler (`fennel.lua`)** | Tracked, MIT SPDX tag only; full MIT permission notice text absent; embedded version `1.6.0` vs `compiler.version: null` | If redistributing: include upstream Fennel MIT LICENSE text with copyright/permission notice and verify version/provenance against official release (or stop vendoring and declare Fennel toolchain requirement — owner decision). |
| 4 | **Vendored GM2 `.def` headers (`libc.def`, `libm.def`)** | Tracked FSF files under GPL-3.0-or-later with GCC Runtime Library Exception 3.1; no GPL license text in repo | Owner/legal review of source and compiled-binary redistribution obligations, exception scope, and inclusion of GPL license text; or replace vendored copies with system gm2 include-path lookup (engineering change outside D06 scope). |
| 5 | **Tracked prebuilt binaries (`sq-double.exe`, `objective-c/calc`)** | Prebuilt Windows Squirrel exe (contradicts "supply locally" README) and Linux ELF binary committed to git without license/provenance notices | Decide whether to keep in git/public releases; verify upstream binary/source license terms (Squirrel 3.1 SQUSEDOUBLE build, Objective-C runtime linkage) and include license texts, or remove from public distribution while keeping local copies if needed. |
| 6 | **Toolchain binary bundling vs `system-only` policy** | A06 default lock authorizes 0 archive installs; 12 license texts verified, 5 npm-only, 2 unknown (`rebol3`, `zig`); `purs` Linux static GMP LGPL-3.0 caveat; `autohotkey` GPL-2.0; `java` GPLv2+CE; `node` bundled third-party notices | Keep default lock `system-only` and unbundled (current posture); if ever distributing toolchains/archives, complete license-text verification for unknown/npm-only tools, honor copyleft/notice terms and resolve `eui` checksum provenance (non-code integrity gate). |
| 7 | **Datasets release & licensing** | 147 dataset files tracked in git while cards say `LOCAL ONLY` / `No public dataset license is granted`; `cpu_model` and raw samples included | Explicit owner release authorization and dataset license choice (or public exclusion). Preserve frozen dataset immutability; publish separate release manifest rather than editing frozen bundles in place. |
| 8 | **Website publication & local path hygiene** | `website/langmetry/` (incl. OFL font pairs) untracked; tracked `website/languages.js`/`.json` contain 17 local absolute checkout paths each | Commit `website/langmetry/` only together with its OFL text files if publishing; owner approves sanitizing non-historical website `languages.js`/`.json` path fields. Keep raw historical benchmark results out of public export scope (or knowingly disclose) rather than rewriting frozen evidence. |
| 9 | **CI / supply-chain pinning** | GitHub Actions on mutable tags (`@v4`, `@stable`), unpinned `pyyaml`/`hy` pip installs, `hy` failure masked by `|| true` | Owner-approved pinning policy (SHA-pinned actions, pinned Python dependency constraints) prior to release; no pins chosen by D06. |
