# Contributing to Langmetry (historical name: Polycalc)

Langmetry implements one scientific calculator contract independently across many programming languages and studies correctness and measurement behavior with explicit provenance and status labels. Long-term ambition (`work/v36/BRIEF.txt` §4) is broad language diversity, **not** unverified metric claims: during V3.6 the implementation count is **not** expanded toward 200 (`work/v36/BRIEF.txt` §5).

This guide describes repository contribution rules and safe offline validation. It selects no license, grants no redistribution rights and does not authorize benchmark publication.

## 1. Ground rules and non-negotiable boundaries

1. **Independent implementations.** Each `implementations/<slug>/` calculator implements the language's own logic against `spec/SPEC.md` and `spec/manifest.schema.json`. Never delegate a calculator's semantics to another language's calculator, a shared cross-language evaluator, or an external online execution service (`docs/SECURITY.md`, `spec/SPEC.md`).
2. **Correctness is never weakened.** Do not relax tolerances, reduce vector/random-case counts, change seeds or remove named language regressions in `tests/verify_v35.py` to make a run pass. Expected V3.5 acceptance counts are read from `registry/correctness-v35.json`: `1,159` base checks, or `1,160` for `fantom`, `fish`, `nickle`, `pike` and `ring` (with the `fish` regression issuing two subprocess calls for one check counter). See `docs/v36/REPRODUCTION.md` §4.2 for exact counts.
3. **Preserve history and owner edits.** Never modify or delete frozen datasets (`datasets/v0.1-beta`, `datasets/v0.2-beta`), historical evidence, failed attempts, orphan folders or V3.5.1 decisions to make new results look cleaner. Never overwrite another contributor's or owner's uncommitted working-tree changes (`git status --short` first). When coordinating changes on already-dirty shared files, prepare unified diffs and full candidate copies in an isolated staging location instead of editing them in place.
4. **Quarantine and shell restrictions:**
   - **Windows live REBOL is quarantined** and must never be run, probed, screened or benchmarked on Windows without a separate explicit owner authorization in an approved isolated non-interactive environment (`docs/v36/PREREGISTRATION.md`).
   - **Never invoke a bare `bash` token on Windows.** On Windows it resolves to the WSL relay (whose default distribution may lack `/bin/bash`) and can start VM utility processes as a side effect. Do not add bare-Bash launch commands to scripts, CI or docs.
5. **No unauthorized OS or network changes.** Never change OS power, security, firewall, IPv6/registry, App Execution Alias or global `PATH` settings without explicit owner authorization. Never auto-execute untrusted upstream install scripts (`docs/v36/TOOLCHAINS.md`).
6. **Timing requires Gate 3.** Do not run benchmarks or performance measurements in routine development, CI or parallel agent sessions for publication or metric recovery. BRIEF §8 and `work/v36/DECISIONS.md` require exclusive host access and Gate-3 approval; B01 `engine.measure` runs under concurrent activity are excluded from measurement and acceptance decisions. Historical benchmark/CI smoke commands in older workflows produce indicative output only — never label them `Stable` or `Verified`.

## 2. Toolchain and cache provenance (no local-only public prerequisites)

- Gitignored `.tools/`, `.env/` trees, local build outputs (`purescript/output`, `rhai/target`, local `.exe`/ELF artifacts) and untracked `work/` fixtures are **local-only caches**, not part of a clean clone. Never make them prerequisites for a public script or test.
- Provision compilers, interpreters, SDKs and packages independently from verified upstream sources with recorded SHA-256 and license evidence. Keep version strings pure numeric normalized tokens where V3.6 pin validation applies (`^\d+(?:\.\d+){1,3}(?:_\d+)?$`) and record resolved executable SHA-256.
- Default `runtimes/toolchains.lock.json` authorizes **only `system-only` resolution** (0 archive entries, 44 disabled candidate records). Read `docs/v36/TOOLCHAINS.md` and `docs/v36/DEPENDENCIES.md` before proposing lock changes; never enable a candidate archive without owner review of checksums, layout, real version probe and license terms.
- On Windows, `tools/v36/toolchain/` never dot-sources `env.ps1` or mutates OS/user PATH. For local workflows that use project caches, the caller must explicitly activate a PATH profile in their own shell or pass a per-process `PATH` — see `tools/v36/windows_profile.ps1` and `docs/v36/PORTABILITY.md` (note `ring` and `umka` version-probe traps and `windows_profile.ps1` being Windows-specific).
- Manifest command narrowing: V3 campaign `variant_for` keeps only `meta["build"][0]` and `meta["run"][0]` (`benchmarks/v351/campaign.py`). Putting a working fallback at index 1 does **not** make V3 jobs run it (B03 vs C04I Sibilant evidence). Prefer one cross-platform `build[0]`/`run[0]` command (for example a direct `node` wrapper when `node` is the compiler runtime) that is directly spawnable without `.cmd` shims on Windows and without a Windows-only `py` launcher on POSIX hosts.

## 3. Adding or repairing an implementation

1. Create or inspect `implementations/<slug>/meta.json` against `docs/MANIFEST.md` and `spec/manifest.schema.json`. Every file needed to build and run inside a `source_files`-only sandbox must be listed in `source_files`; non-listed prebuilt binaries are not copied by clean sandbox builders.
2. Avoid `../../.tools/...` or fixed-depth `parents[2]` repository paths inside wrappers — clean sandboxes run from a temporary directory, so those resolve outside the checkout (`docs/v36/PORTABILITY.md` §3.2). Discover relative to the wrapper's own script directory and pass required runtime variables explicitly for the child environment (default `runtimes/policy.json` allowlist strips custom variables such as `FAN_HOME` or module/library path overrides).
3. Preserve original failing evidence and source hashes before any fix. Make the smallest semantic correction needed, add a targeted regression for the defect, and verify source provenance (BRIEF §12).
4. Run offline static checks first (§5). Then run untimed correctness in a **fresh isolated fixture copy** with an approved toolchain (never concurrently with any timing window, never on Windows for REBOL or via bare `bash`):
   - Build using the declared `build[0]` command beforehand — `tests/verify_v35.py` itself never builds and inherits the caller's environment (see `docs/v36/REPRODUCTION.md` §6 for exact sandbox/environment caveats).
   - Run `tests/verify_v35.py` for the reviewed slug and check `exit 0`, `passed=true`, empty `failures`, and exact expected `tests` count (`1,159` or `1,160`).
   - Report **tolerance correctness pass** and **external `calls.json` SHA-256 equality with `transcript_sha256`** separately. A different runtime/awk/stdlib can pass all checks with a 1-ULP formatting difference (observed for Git MSYS Bash/awk); never claim byte-identical transcript when hashes differ.
5. Only the owner-approved registry gate updates `registry/correctness-v35.json` `meta_sha256`/`sources`/`transcript_sha256` after review. Never hand-edit frozen historical datasets or relabel `Experimental` as `Stable`/`Verified`. Metric statuses follow `benchmarks/v3/validation35.py` policy `3.5.0` (`grade` sets `publish=False`); `Verified` and `Independently Reproduced` require separate evidence-backed review.

## 4. Python and test dependencies

`benchmarks/v3/requirements.lock` pins only four direct packages (`numpy`, `scipy`, `pyarrow`, `psutil`); other Python imports (`radon` for optional static complexity, `pyyaml` for some existing CI scripts, `pygments` optionally for static metrics) are not all pinned there. For offline zero-install checks in §5, use the **stdlib-only** test modules listed there — they were verified to pass with third-party imports blocked and with no `work/` or `.tools/` directories present. Tests requiring `psutil`/`numpy`/`scipy` (such as `tests/v36/test_measurement_guard.py`) must be run in a separately provisioned Python 3.12 environment per `docs/v36/REPRODUCTION.md` §5 — never claim they ran when they were not run.

## 5. Safe offline checks before submitting a change

Run from the repository root in Windows PowerShell (no calculator runs, no benchmarks, no probes, no network installs, no `work/` or `.tools/` requirement). These are the same offline test targets selected by `.github/workflows/offline-validation.yml`:

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONHASHSEED = '0'

# 1. Manifest schema and cross-field validation (102 manifests, stdlib only)
py -3.12 -B scripts/validate_manifests.py
if ($LASTEXITCODE -ne 0) { throw "Manifest validation failed" }

# 2. Stdlib-only offline unit suite (65 tests; no calculators, builds, network or installs)
py -3.12 -B -m unittest -v tests.v36.test_toolchain_cache_cli tests.v36.test_pins tests.v36.test_toolchain_remediation tests.v36.test_static_metrics
if ($LASTEXITCODE -ne 0) { throw "Offline unit tests failed" }

# 3. Frozen policy and lock content hashes (LF-normalized content check — portable across checkout EOLs;
#    policy raw-byte hash also printed because validation35.POLICY hashes raw file bytes at runtime)
$pyHashes = @'
import hashlib
expected = {
    "docs/v3/METRIC_VALIDATION.md": "6f7b78af4855584f759f586761130faa9d6ce0e40da13039097c09202a754b75",
    "runtimes/toolchains.lock.json": "3db31407d2791c3e2dc44d48ad6f70ae514575583997775f6f936ede40e83750",
}
for rel, want in expected.items():
    b = open(rel, "rb").read()
    raw_h = hashlib.sha256(b).hexdigest()
    lf_h = hashlib.sha256(b.replace(b"\r\n", b"\n")).hexdigest()
    print(rel, "raw=", raw_h, "lf_norm=", lf_h)
    assert lf_h == want, f"frozen content hash mismatch: {rel}"
'@
$pyHashes | py -3.12 -B -
if ($LASTEXITCODE -ne 0) { throw "Frozen policy/lock content hash check failed" }
```

Optional untimed single-slug acceptance check (**RESTRICTED — launches a calculator subprocess**, never run alongside benchmarks; example uses the Python implementation only and excludes quarantined slugs):

```powershell
$Slug = 'python'
if ($Slug -notmatch '^[a-z0-9][a-z0-9._-]*$' -or $Slug -eq 'rebol' -or $Slug -eq 'bash') {
  throw 'Rejected or quarantined slug'
}
py -3.12 -B tests/verify_v35.py $Slug
# New private evidence is written under work/v35/evidence/<slug>/<timestamp>/ — keep it local and private.
```

For frozen bundle checks, use `scripts/check_beta02.py datasets/v0.2-beta` (checkout-EOL portable) and the portable `v0.1-beta` internal validator in `docs/v36/REPRODUCTION.md` §5.4 — not upstream `scripts/check_beta35.py` line-20/line-47 raw-byte checks on a clean checkout (§5.4 explains why and preserves the original checker unchanged). Datasets are `LOCAL ONLY` pending rights authorization; never upload them or private logs as public CI artifacts.

## 6. Commit, CI and review hygiene

- Keep commits scoped to authorized files. Never use destructive git operations or push/publish without explicit owner permission (BRIEF §19).
- Several V3.6 deliverables (`tools/v36/`, `tests/v36/`, `runtimes/toolchains.lock.json`, `docs/v36/`) are currently **untracked** in the campaign working tree at pre-freeze HEAD. CI and clean-clone instructions that reference them require the owner to **commit them** in the freeze commit first.
- `.github/workflows/offline-validation.yml` is a narrow, read-only offline workflow (`permissions: contents: read`): no package installs, no benchmark/build/calculator execution, no network calls in test steps, no artifact uploads and no `work/`/`.tools/` dependencies. Existing historical workflows (`correctness.yml`, `benchmark-smoke.yml`, `reports.yml`, etc.) remain unchanged and are not V3.6 timing authorization.
- Pull requests / handoff reports must state: exact files changed, tests actually run and their exit results, tests **not** run, platforms actually verified (vs staged/unverified), source/meta/transcript hash status, and any rights/privacy blockers. Follow the compact BRIEF §3 completion format where applicable.

## 7. Documentation map

- Start using the repository and run offline checks: `docs/QUICKSTART.md`
- Active component and data-flow architecture (legacy V1/V2 vs V3/V3.5.1/V3.6): `docs/ARCHITECTURE.md`
- Reproduction protocol and `1,159`/`1,160` + bundle rules: `docs/v36/REPRODUCTION.md`
- Cross-platform tested vs staged vs unverified matrix: `docs/v36/PORTABILITY.md`
- Toolchain lock and pins: `docs/v36/TOOLCHAINS.md`
- Dependencies and licensing/privacy boundaries: `docs/v36/DEPENDENCIES.md`, `docs/v36/LICENSING.md`
- Metric admission policy (frozen) and V3.6 draft preregistration (not in force): `docs/v3/METRIC_VALIDATION.md`, `docs/v36/PREREGISTRATION.md`
- Changelog and forward gates: `CHANGELOG.md`, `ROADMAP.md`
