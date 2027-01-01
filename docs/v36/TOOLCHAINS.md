# V3.6 Toolchain Offline Candidate Metadata and Version Pins (`runtimes/toolchains.lock.json`)

- **Mission:** A06 + D01 (corrected to disable all untested real installation paths in the default lock).
- **Authoring gate:** E01R (`work/v36/E01R/REVIEW.md`) lifted the offline authoring hold **only** for offline lock/tests/docs and dry-run checks. This correction applies the user requirement that **untested real installation paths stay disabled in the default lock** until real installation is verified.
- **A05R compatibility:** Uses only A05R's existing lock contract (`tools/v36/toolchain/` untouched; A05R remediated source SHA-256s verified unchanged). No edits to `catalog.json`, `policy.json`, `implementations/`, or shared engines.

## 1. Correction outcome: default lock authorizes ZERO real installs

`fresh_archive_install_validated_under_a05r` is **`false`**. The earlier revision of this lock placed 12 entries in `targets` as `install: "archive"` despite no fresh A05R real install having been run. That is **corrected**:

- `runtimes/toolchains.lock.json` `targets` contains **0 `archive` entries** and **20 explicit `system-only` entries** (`8` in `windows-x86_64`, `6` in `linux-x86_64`, `3` in `linux-arm64`, `3` in `macos-arm64`).
- Every entry in `targets.*.tools` is **exactly** `{"install": "system-only"}` — it has **no `version` pin** and **none** of the archive fields (`url`, `local_path`, `sha256`, `size`, `archive`, `strip_components`, `executables`).
- Machine-checkable flags in lock `provenance`:
  - `fresh_archive_install_validated_under_a05r: false`
  - `default_lock_archive_entries_enabled: 0`
  - `default_lock_authorizes_archive_install: false`
  - `default_lock_authorizes_cached_real_install_from_lock: false`
  - `real_archive_binaries_executed: false` and `real_cache_installs_performed_by_a06_final: false`
- **All candidate data is retained offline in `candidate_archives`** (44 records, every one with `enabled_in_lock: false`, `default_lock_install_authorized: false`, and `fresh_a05r_archive_install_validated: false`):
  - All 16 historically layout-verified archive records (12 non-Fantom + 4 Fantom) keep their verified `sha256`, byte `size`, upstream `url`, `archive` kind, `version` and `normalized_version`, `strip_components` (0), post-strip `executables` map, and historical symlink/member counts.
  - `candidate_archives` also retains official-checksum-only candidates (Node `26.15.1` LTS Lithium, Go `1.27.5`, Zig `0.17.1`, Temurin JDK `17.0.21.1+2`, Nushell `0.118.0`, PowerShell `7.6.11`), packaging-incompatible raw downloads (Rebol3 `.exe`/`.gz`), and disabled npm packages (SRI `sha512`, dependencies, `elm` `install` script). Candidate records are **ignored** by `load_lock` target selection, `plan_install`, `install`, and `prepare` — they are metadata for human/offline review only.

## 2. Evidence classes: historical vs simulation vs real host (strict separation)

1. **Historical verification (pre-A05R, real archives — no binaries executed):**
   - Source: `work/v36/A06/evidence/asset_verification.json` (SHA-256 `f2b8c5e325df001bcfab0b0ba6c5e9bde8180e6e5a1ef53a67fb18b513e86936`, pinned directly in `build_lock.py`) and `asset_pipeline.py`.
   - Before A05R, A06 downloaded 16 official archives over HTTPS, computed SHA-256 and size, listed members (0 symlinks/special files), ran **pre-A05R** `install_archive(dry_run=False)` and `resolve_tool` in temporary caches, then **deleted the archives and temp caches**. No downloaded binary or script was ever executed.
   - **14 of 16** matched GitHub `asset.digest` SHA-256 (`independent_upstream_checksum_matched: true`, `candidate_sha256_basis: "github_asset_digest_sha256_matched"`).
   - **OpenEuphoria `eui` (`eui|windows-x86_64`, `eui|linux-x86_64`) did NOT:** GitHub `asset.digest` is `null` for all OpenEuphoria 4.1.0 assets. Their `sha256` is **only A06's self-computed download hash** over an HTTPS URL whose byte size matched `asset.size` (`14,701,617` and `21,387,614` bytes). Both records carry:
     - `upstream_published_checksum_matched: false`
     - `independent_upstream_checksum_matched: false`
     - `candidate_sha256_basis: "local_computed_download_sha256_only_not_upstream_verified"`
   - **Rule:** `eui`'s self-computed SHA-256 is **never** independent upstream checksum verification and must never be cited or promoted as an upstream-published digest. Its candidate sha is only A06-observed byte provenance for the immutable URL.
   - Pre-A05R `a05_install_dest_label` strings (`<CACHE>/<tool>/<version>/<target>/<sha12>`) omit A05R's `--<environment>` tag and are **not** current A05R layout.

2. **Simulation (offline unit tests — no real archives, no installs, no binaries, no probes):**
   - `tests/v36/test_pins.py` (18 tests) uses two separate suites:
     - **`DefaultLockDisablesUnverifiedInstallTests`** tests the **real default lock file** with all network, fetch (`_fetch_source`, `_default_fetcher`), `subprocess.run`, and `probe_version` functions hard-blocked via mocks raising `AssertionError`, and `tearDown` asserts `call_count == 0` on every guard mock (so even internally caught exceptions cannot hide attempted side-effects).
     - **`SyntheticA05RFixtureCoverageTests`** tests A05R's receipt/layout/executable mechanics **separately** using an in-memory **synthetic test-only `TargetLock`** constructed from candidate metadata and hand-written tiny cache fixture files + hand-written `receipt.json` (never `install_archive` extraction, never real archives, never executing fixture binaries). Default lock `targets` never contain these archive entries.
   - Sample banners in candidate metadata (`sample_banner_is_synthetic: true`) are **synthetic strings for pure `normalize_version` / `verify_pins` math only**, never captured real tool output and never run through `probe_version` in tests (`version.probe_version` and `cli.probe_version` are both globally blocked and verified uncalled).

3. **Real host evidence (pre-existing host tools only — none from lock candidates):**
   - Real host probes/inventory exist only for tools already installed on host PATH or in `.tools` (A01, E01, E01R reports). There is **no** real host evidence of installing or launching any candidate archive from this lock.
   - A prior read-only `probe=False` 102-manifest comparison (`work/v36/A06/evidence/integration_102_with_lock.json` showing 83/102) was measured on the **superseded pre-correction lock** (which had 12 archive entries); it was **not** re-run during this correction to avoid touching live host tool paths. Supported system checks under the corrected lock are verified hermetically on synthetic PATH fixtures in `test_pins.py` (§5).

## 3. Why the default lock cannot authorize installs or cached real-install paths (verified by tests)

### `plan_install` and CLI `install` (dry-run AND `--apply`)

- In `plan_install` (`cache.py`), `mode == "system-only"` short-circuits to `item["action"] = "manual-system-only"` with a manual-install hint. No sha/URL checks or cache `find_cached_install` runs for `system-only` mode.
- In CLI `_cmd_install` (`cli.py:303–306`), `entry["action"] == "manual-system-only"` appends a result row `{"status": "manual-system-only"}` and `continue`s **before** `install_archive` is ever reached — regardless of whether `--dry-run` was passed or `--apply` was passed.
- **Tests prove on the real default lock:**
  - CLI `install --apply` (verified `env["data"]["dry_run"] is False` — the real non-dry-run branch executed) returns exit code `0`, envelope `ok: true`, all results `manual-system-only`, with `cli.install_archive` and `cache.install_archive` both mocked and verified **0 calls**, and the `--cache` directory **never created** on disk (with `PATH=""` and `subprocess.run`/fetchers/probes blocked).
  - CLI `install --apply --tools node java go zig rebol3` (tools present only in `candidate_archives`) fails cleanly (`rc != 0`, `ok: false`) via `LOCK_ENTRY_MISSING` (`action: "blocked"`) with **0 calls** to `install_archive` and **no cache directory created**. Candidate metadata cannot be selected by name through `install --apply`.
  - `plan_install` on default lock for all 4 targets returns only `action == "manual-system-only"` entries and `plan.diagnostics == []`, creating no cache directory.

### Non-dry-run `cache.prepare`

- In `cache.prepare`, `mode != "archive"` only calls `resolve_tool` on the supplied `env` (system lookup) — it never calls `install_archive`. `install_archive` is reached only in the `else:` (`mode == "archive"`) branch.
- Test proof: `cache.prepare(..., offline=True, probe=False, env={"PATH": ""}, state_path=<temp>/state/state.json)` with `cache.install_archive` and `resolve.resolve_tool` mocked: `install_archive` **0 calls**, all results failed with system `TOOL_NOT_FOUND` (no binary found on empty PATH, nothing auto-installed), and every written file is confined to the auto-deleted temp `state` directory.

### Direct `install_archive` on lock entries

- Feeding a default lock `{"install": "system-only"}` entry into `install_archive` raises `ToolchainError` with `CONFIG_INVALID` (missing `version`) immediately; even if a caller injected a `version` field manually, it raises `CHECKSUM_REQUIRED` (no `sha256`) — both raised at `cache.py:654–661` **before** `_fetch_source`, staging `mkdir`, or extraction. Test asserts `cdir.exists()` remains `False` and all global fetch/process mocks remain at `call_count == 0`.

### No lock-authorized cache hits from `system-only` entries

- In `resolve.py`, `resolve_command` (`line 346`) and `resolve_tool` (`line 490`) only call `find_cached_install` when `lock_entry.get("version") and lock_entry.get("sha256")` are both truthy. Default lock `system-only` entries have neither, so `lock` entries never select `source == "cache"` paths and never emit `expected_version` pins.
- Test proof: populate synthetic cache fixtures on disk using the 12 candidate layouts; on those **exact same fixture caches**:
  - a **synthetic test-only archive lock** resolves `resolve_tool(...).source == "cache"` (positive control proving the fixture cache layout is valid under A05R);
  - the **real default lock** returns `resolve_tool` with `source != "cache"` and `executable is None`, `resolve_command` with `ok=False`, `select_alternative` `ok=False`, and `check_requirements` with `TOOL_NOT_FOUND` on an empty PATH (default lock refuses to authorize even a pre-populated unverified cache tree).

## 4. Version pin normalization and candidate pin rules (pure math, zero probes)

- Candidate `normalized_version` values are exact strings satisfying:
  - `normalize_version(sample_probe_banner, tool, catalog) == normalized_version` (for synthetic banners, used only for normalization design/testing);
  - `normalize_version(normalized_version, tool, catalog) == normalized_version` (idempotent under `verify_pins`, which normalizes both expected and observed inputs);
  - `verify_pins({tool: nv}, {tool: nv}, catalog=catalog)` returns `[]`, and wrong versions yield `PIN_MISMATCH`.
- Tests verify these using **pure functions only** (`probe_version` is globally mocked to raise and asserted never called).
- **Two-component versions** like `umka` `"2.0"` and `ring` `"1.28"` are valid normalized strings, kept in candidate metadata (`version` / `normalized_version`) and **not** imposed on system PATH tools in default lock `targets`.
- **Temurin `+2` rule (E01R blocker 2):** upstream build string `"17.0.21.1+2"` is stored in `upstream_version`/`release_tag` only. `normalized_version` is `"17.0.21.1"` (from the synthetic `openjdk version "17.0.21.1" ...` banner). `verify_pins({"java": "17.0.21.1+2"}, {"java": "17.0.21.1"})` returns `PIN_MISMATCH` — never place `+2` into a version pin. And bare `normalize_version("17.0.21.1+2", "java")` is `None` because the `java` catalog pattern requires `version "..."` anchor — pins derive from normalized probe output, not raw build strings.
- **Real probe caveat for future promotion:** `eui`, `purs`, `ring`, `tl`, `umka` are not in bundled `catalog.json`, so `probe_version` would use `DEFAULT_PROBE` (`--version`, `-version`, `version`) and generic normalization. Their real banners/flags were never executed here. Real probe matching must be verified on real binaries during any future approved install verification before any candidate is promoted to an `archive` lock entry.

## 5. Supported system checks preserved (unpinned PATH resolution)

Keeping real installs disabled does **not** disable supported system checks. Because default lock `system-only` entries have no `version` or `sha256`:

- `resolve_tool` and `resolve_command` fall through to explicit `search_roots` and the caller-supplied `env["PATH"]` (never auto-populated from lock or `candidate_archives`), returning `source == "path"` (or `search_root`/`local`), `version = None`, and `expected_version = None` (no lock pin forced onto host tools).
- `check_requirements(..., probe=False)` with system tools present on the supplied `env["PATH"]` resolves run/build alternatives with **no `TOOL_NOT_FOUND` errors** and **no `PIN_UNVERIFIED` warnings from lock pins** (`lock.pins` is `{}` for every target in default lock).
- Hermetic test proof: synthetic dummy `tl.exe`, `lua.exe`, `umka.exe` files (non-empty markers, **never executed** — `subprocess.run` blocked and verified uncalled) placed in a synthetic `PATH` directory resolve via `resolve_command`/`resolve_tool` with default lock (`source == "path"`), and a `teal`-like manifest (`run: lua calc.lua`, `build: tl gen calc.tl`, `toolchain: [tl]`) passes `check_requirements(probe=False)` with zero error diagnostics and zero `PIN_UNVERIFIED` warnings.

### Caller PATH profile rule (unchanged)

`tools/v36/toolchain/` never dot-sources `env.ps1` and never mutates OS/user PATH. Real callers who want project `.tools` or `env.ps1` tools on PATH must activate `. .\env.ps1` in their own interactive PowerShell shell (or pass an explicit `env={"PATH": ...}` profile in scripts). Default `runtimes/policy.json` `env_allowlist` strips variables such as `FAN_HOME` and `POLYCALC_TOOLCHAIN_CACHE` from policy-built subprocess environments — never bypass policy; adapter/policy changes require owner review.

## 6. Offline candidate reference table (historical pre-A05R layout-verified — ALL disabled in lock)

All 16 historical candidates below are **offline metadata only** (`enabled_in_lock: false`). None is installable via default lock `targets` or authorized from cache by default lock. SHA-256 column shows first 16 hex for readability (full 64-hex in `candidate_archives`); `strip_components` is `0` for all 16 (chosen post-strip layout — note `requested_strip_components` was `1` for `umka`/`fantom`/`ring` originally, but only `strip=0` matched actual members and passed A06's historical check).

| Candidate key | Pin-equivalent (`normalized_version`) | Archive | Size (bytes) | SHA-256 prefix | Post-strip `executables` path | Hash provenance |
| --- | --- | --- | ---: | --- | --- | --- |
| `autohotkey\|windows-x86_64` | `2.0.36` | `zip` | 3,024,902 | `1ee596f7ea09bef2` | `AutoHotkey64.exe` | GitHub `asset.digest` matched |
| `eui\|linux-x86_64` | `4.1.0` | `tar.gz` | 14,701,617 | `ffefa1a8592dd956` | `euphoria-4.1.0-Linux-x64/bin/eui` | **Self-computed only — NOT upstream verified** |
| `eui\|windows-x86_64` | `4.1.0` | `zip` | 21,387,614 | `445d39666b3b1bff` | `euphoria-4.1.0-Windows-x64/bin/eui.exe` | **Self-computed only — NOT upstream verified** |
| `fantom\|linux-arm64` | `1.0.84` | `zip` | 8,466,205 | `3ea9f6728a43cca9` | `fantom-1.0.84/bin/fan` | GitHub `asset.digest` matched (+ extra Fantom blockers below) |
| `fantom\|linux-x86_64` | `1.0.84` | `zip` | 8,466,205 | `3ea9f6728a43cca9` | `fantom-1.0.84/bin/fan` | Same (+ extra Fantom blockers) |
| `fantom\|macos-arm64` | `1.0.84` | `zip` | 8,466,205 | `3ea9f6728a43cca9` | `fantom-1.0.84/bin/fan` | Same (+ extra Fantom blockers) |
| `fantom\|windows-x86_64` | `1.0.84` | `zip` | 8,466,205 | `3ea9f6728a43cca9` | `fantom-1.0.84/bin/fan` | Same (+ extra Fantom blockers: extensionless Windows script) |
| `purs\|linux-arm64` | `0.15.17` | `tar.gz` | 23,131,704 | `6a2ab4b2750d37ef` | `purescript/purs` | GitHub `asset.digest` matched (`.sha` sidecar is SHA-1 only) |
| `purs\|linux-x86_64` | `0.15.17` | `tar.gz` | 20,780,968 | `f4e59f915efeeaa1` | `purescript/purs` | GitHub `asset.digest` matched |
| `purs\|macos-arm64` | `0.15.17` | `tar.gz` | 24,853,745 | `733162f2169aa132` | `purescript/purs` | GitHub `asset.digest` matched |
| `purs\|windows-x86_64` | `0.15.17` | `tar.gz` | 20,759,849 | `18fb8fd181edc420` | `purescript/purs.exe` | GitHub `asset.digest` matched |
| `ring\|windows-x86_64` | `1.28` | `zip` | 9,412,871 | `790e1741e635b2a8` | `ring/bin/ring.exe` | GitHub `asset.digest` matched |
| `tl\|linux-x86_64` | `0.24.8` | `tar.gz` | 467,478 | `84630ccdcd6c6380` | `tl-0.24.8-linux-x86_64/tl` | GitHub `asset.digest` matched (Linux `tl` also needs `lua`) |
| `tl\|windows-x86_64` | `0.24.8` | `zip` | 614,509 | `2c12fe595ce6cd47` | `tl-0.24.8-windows-x86_64/tl.exe` | GitHub `asset.digest` matched |
| `umka\|linux-x86_64` | `2.0` | `zip` | 464,560 | `8ecfbf7c59846fa3` | `umka_2.0_linux/umka` | GitHub `asset.digest` matched |
| `umka\|windows-x86_64` | `2.0` | `zip` | 810,952 | `cb67c5f049bc7e96` | `umka_2.0_windows_msvc/umka.exe` | GitHub `asset.digest` matched |

Additional candidate-specific blockers recorded in `disabled_reason`:
- **All 12 non-Fantom historical candidates:** real A05R archive installation is unvalidated (`fresh_archive_install_validated_under_a05r: false`); pre-A05R check ran in a temporary cache now deleted, with no binary execution, before A05R's `--<environment>` cache layout and `environment`/`environment_id` receipt fields. Must be re-verified end-to-end under current A05R before any promotion to an `archive` lock entry.
- **Fantom (4 targets):** all of the above PLUS `FAN_HOME` requirement (`catalog.json` `required_env` and `manifest_requirements`, `implementations/fantom/run.py` reads `os.environ['FAN_HOME']`) not set by cache resolution, extensionless `bin/fan` script on Windows (`fan.bat` also present), and JVM dependency.
- **PureScript `purs`:** manifest `purescript` `build` uses `cmd /c spago build` and `run` uses `node run.js` — `purs` binary alone cannot build/run PureScript without system `spago` and `node` (and dependencies). Also LGPL-3.0 static GMP redistribution caveat (§7).

## 7. Checksum/packaging traps and license review (retained unchanged)

### Checksum and packaging invariants (`candidate_archives`)

- **npm SRI vs sha256:** npm candidates store `integrity_sri` (`sha512-...`) and `shasum_sha1` (40-hex SHA-1 from `dist.shasum`) and always have `sha256: null` — SRI sha512 and SHA-1 must never populate A05's 64-hex `sha256` field. `spago` 1.0.6 (`engines.node` `>=22.5.0`, 19 dependencies, `bin/bundle.js`, 0 GitHub release binary assets) and `coffeescript`, `livescript`, `rescript`, `elm` all stay disabled from archive installs; `elm` `0.19.3-0` has `has_install_lifecycle_script: true` (`scripts.install` hook strictly forbidden) and its version string normalizes to `0.19.3` (do not equate npm pre-release tag strings with normalized probe versions).
- **PureScript sidecars:** `ps_*.sha` are SHA-1 (`sidecar_sha1_not_sha256`, 40 hex) — never equal to and never substituted for the 64-hex `sha256`.
- **Cross-source checksum cross-checks (offline candidate facts):** Nushell `nu_SHA256SUMS.decoded.txt` == GitHub `asset.digest` (4 assets); PowerShell `pwsh_hashes.sha256.decoded.txt` == GitHub tag `v7.6.11` `asset.digest` for the 3 recorded assets (`win-x64.zip`, `linux-x64.tar.gz`, `linux-arm64.tar.gz` — builder selects tag `v7.6.11` explicitly, not list index 0 which is `v7.7.1`); Node from official `SHASUMS256.txt` (hashes only, `size: null` — not invented); Go from `go_dl.json` (`sha256` + `size`); Zig from `zig_index.json` (`shasum` + int `size`); Temurin from Adoptium `binary.package.checksum` + `size` (Windows also matched `adoptium17_win_x64.sha256.txt`, URLs use `%2B`). All remain disabled for layout/symlink unverified.

### Licenses (`licenses`, 19 entries)

Lock and candidate metadata store URLs and hashes only — **no binaries are bundled or redistributed**. Owner license review is required before any binary redistribution.

- **12 tools with cached license text hashed and matched** (`license_text_verified: true`, local files `work/v36/A06/evidence/licenses/<tool>_LICENSE.txt`, `license_text_sha256` verified against file bytes):
  - MIT clean text: `tl` (`fd719757…`), `ring` (`7cac9a53…`), `nu` (`ff5dcaab…`), `pwsh` (`7c77a44a…`).
  - BSD-2-Clause: `umka` (`de0602aa…`).
  - `fantom` AFL-3.0 (`c5de9fc4…`).
  - `autohotkey` GPL-2.0 (`2f37ec8a…`) — copyleft terms apply to redistributing AutoHotkey binaries.
  - Text-verified where GitHub API said `NOASSERTION`: `eui` MIT permission text (`d8e828fb…`); `go` BSD-3-Clause with all 3 clauses including non-endorsement (`911f8f57…`); `node` MIT Node.js header plus bundled third-party licenses (`1566d3e4…` — review full LICENSE); `java` Temurin GPLv2 with Classpath Exception verified present (`4b9abebc…`).
  - `purs` (`81996392…`): BSD-3-Clause compiler header + bundled third-party Haskell/dependency licenses (266 KB file; API `NOASSERTION`) plus explicit verified notice that PureScript binaries *"may be statically-linked to a version of GMP, licensed under the GNU Lesser General Public License Version 3"* — source/relink obligations apply to binary redistribution.
- **7 tools flagged `license_text_verified: false`** (never claim text-verified license):
  - `zig`: A06 license fetch failed `HTTPError: HTTP Error 404: Not Found` (`fetch_error` recorded; upstream MIT commonly cited but unverified locally).
  - `rebol3`: no license text fetched in A06 cached evidence.
  - npm `spago`, `coffeescript`, `livescript`, `rescript` (`(LGPL-3.0-or-later AND MIT)` packument field), `elm`: values come from cached npm packument `license` field only; tarball `LICENSE` text not fetched.

## 8. Offline / dry-run commands and A05R synthetic cache contract reference

All A06 tests use `py -3.12 -B` and run **only** the module-scoped pin test suite — **never** full test discovery, live tool probes, REBOL, WSL, builds, or network:

```powershell
# From . — ONLY offline test module (18 tests, all guards active):
py -3.12 -B -m unittest tests.v36.test_pins -v

# Deterministic offline lock regeneration from local cached evidence (writes only lock + optional preview temp):
py -3.12 -B work\v36\A06\build_lock.py

# CLI dry-run / list on the default lock: all tools are manual-system-only now (never writes cache):
py -3.12 -B -m tools.v36.toolchain install --dry-run --target windows-x86_64 --lock runtimes/toolchains.lock.json --cache work/v36/A06/tmp/dry_cache --json
py -3.12 -B -m tools.v36.toolchain prepare --dry-run --offline --target windows-x86_64 --lock runtimes/toolchains.lock.json --cache work/v36/A06/tmp/dry_cache --json
py -3.12 -B -m tools.v36.toolchain list --target windows-x86_64 --lock runtimes/toolchains.lock.json --cache work/v36/A06/tmp/dry_cache --json
```

Expected: exit `0`, envelope `ok: true`, all plan `entries` have `action: "manual-system-only"`, and `work/v36/A06/tmp/dry_cache` is **not** created. Do not run `install --apply`, `prepare` (non-dry-run), `smoke`, `check --probe`, or full `tests/v36` discovery as part of A06 — those are outside offline lock authoring scope.

### A05R cache/receipt reference (used ONLY by separate synthetic fixture tests and future verified promotion)

Even though default lock entries are `system-only` today, the retained synthetic fixture tests verify A05R's contract for any future reviewed promotion:
- Install dir: `<cache>/<tool>/<version>/<target_id>--<environment>/<sha256_lowercase[:12]>/` (default `<cache>` is `--cache` CLI arg, else `POLYCALC_TOOLCHAIN_CACHE`, else `.tools/v36`).
- Receipt fields: `schema_version`, `tool`, `version`, `target`, `environment`, `environment_id` (`<target_id>/<environment>`), `archive`, `sha256`, `size`, `url` (sanitized), `executables`, `files` (`rel -> {size, sha256}` for every non-receipt file). Root `receipt.json` from upstream archives is never extracted.
- `find_cached_install` always calls `verify_cached_install(..., expected={tool, version, target, environment, environment_id, sha256}, verify_files=True)` — full inventory hashes, no extra files, no symlinks — and checks lock `executables` as a key-by-key exact relative-path subset of `receipt.executables` (a path in `files` but not in `receipt.executables` fails). `_choose_rel_for_tool` prefers exact `tool`/`token` key, case-insensitive key, path stem match, then single-entry fallback.
- Cache hits on an archive lock entry return `ToolResolution` with `version=None`, `expected_version=pin`, `verified_sha256` = executable file SHA-256, `archive_sha256` = source archive SHA-256, and `source="cache"`; `ResolvedCommand.argv[0]` is an absolute path. Environments (`--native` vs `--wsl2` vs `--container-linux`) never cross-hit.
- `{tool:<id>}` placeholders expand to verified cache root (or `tool_paths`) and enforce containment (`TOOL_PLACEHOLDER_ESCAPE` on `../` escapes, `TOOL_PLACEHOLDER_TARGET_MISSING` on nonexistent paths). With `strip_components=0`, executables live under their top-level archive folder (e.g. `{tool:tl}/tl-0.24.8-windows-x86_64/tl.exe`).

## 9. Remaining blockers before enabling any candidate in default lock

No candidate may be promoted from `candidate_archives` (`system-only` in `targets`) to an `archive` lock entry until all of the following hold:
1. **Owner lock review** approves the specific candidate and its license/hash provenance (with `eui` explicitly flagged as self-computed hash, never upstream-verified, unless an independent upstream checksum is obtained).
2. **Approved download window (or verified local archives)** and an **isolated `--cache` directory** under B06 slot coordination — real `install_archive` runs under current A05R (producing `<target>--<environment>` dirs and `environment`/`environment_id` receipts), `find_cached_install`/`verify_cached_install` pass on real extracted trees, and real binary probes (`probe_version` + `check --probe`) confirm the normalized version equals the pin (adjusting catalog `probe`/`version_pattern` via separate review if `DEFAULT_PROBE` mismatches real tools).
3. **Post-install real launch smoke** on the target's actual execution environment (and separate environment cohorts — never mix `native` and `wsl2`), plus runtime dependencies (`lua` for `tl` on Linux, `node`/`spago` for `purescript`, `FAN_HOME` + JVM + launcher wrapper policy for `fantom`) resolved through reviewed mechanisms.
4. For checksum-only candidates (`node`, `go`, `zig`, `java`, `nu`, `pwsh`): member/symlink inspection proving compatibility with A05's strict symlink/special-file rejection before promotion.
5. **Shared engine/benchmark integration HOLD remains unchanged** (`tests/engine.py`, `benchmarks/runner/bench.py`, `benchmarks/v351/*` must not consume this lock until owner-reviewed adapter + Gate-3 preregistration).
