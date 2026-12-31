# V3.5.1 Milestone-100 Final Benchmark — Campaign Results Summary

Status: benchmark campaign and dataset export completed locally on 2026-12-31.
**No push and no public release performed.** Frozen `datasets/v0.1-beta`, website
`explorer-data.js` and v0.1 ZIP are byte-for-byte unchanged.

## 1. Correctness unification (user brief §2)

- All 60 legacy implementations were run under the unchanged V3.5 runner
  (`tests/verify_v35.py`, 1,159 base assertions).
- All **102** implementations (100 distinct non-dialect languages + 2 dialects)
  now pass V3.5 with matching source/meta hashes (`102` records in
  `registry/correctness-v35.json`, all `current_evidence == True`; audit rescores
  **102 transcripts / 118,223 checks**).
- Provable manifest launcher defects fixed (source calculator logic untouched):
  12 compiled manifests had bare `calc.exe` or `./calc` first `run` entries which
  resolved to root assembly `calc.exe` or failed on `.exe` naming; set to
  `./calc.exe`. `powershell` gained `powershell.exe` (PS 5.1) run command because
  `pwsh` (PS 7) is not installed on this host. Minimal `PATH` fallback added to
  4 local tool wrappers (`arturo`, `factor`, `red`, `webassembly` build) and
  re-verified.

## 2. Benchmark execution (user brief §§3–5)

- Frozen collector 3.4.0 and `validation35.py` (policy 3.5.0 SHA-256
  `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879`) unchanged.
- Pre-registration frozen in commit `9c58667` **before** Standard timing;
  Smoke precheck passed 5/5 (`valid_calls=True`, numeric required pass).
- Panels: `A` = 5, `B` = 15, `C` = 30, `F` = all **72** native-sandbox-eligible
  implementations (30 non-eligible recorded `Unavailable` for native timed
  metrics with `screen_reason` in `implementations`). Strictly sequential
  execution, balanced rotation offsets `0/2/4`, 3 independent Standard sessions
  per stage slot (`samples=30`, `maximum=30`, `warmup=3`, `repeats=5`, `size=10000`,
  paired 20 ms tree-sampling replay pass separate from timed pass).
- Governance docs committed: `AMENDMENT_01_ENVIRONMENT.md` (windowed 5 s pre-session
  guard after 1 s Search/Defender spikes halted Stage B; timing gates untouched),
  `AMENDMENT_02_VARIANT_ALTERNATIVES.md` (fix for campaign `variant` dropping
  fallback `run` alternative `./calc` -> `calc.exe` for `c` and `cpp`, verified
  zero `cohort` change for already measured languages), and
  `AMENDMENT_03_RESTART_RESUME.md` (provenance of external Windows logoff/server
  restart exit `0x40010004` during F offset 4; resume from persisted checkpoints
  without re-running completed sessions or retrying failed slugs).

## 3. Final per-language validation (`datasets/v0.2-beta/validation`, policy 3.5.0)

| Metric | Stable | Experimental | Insufficient Evidence | Unavailable | Unsupported | Invalid |
|---|---:|---:|---:|---:|---:|---:|
| `cold_e2e_ms` | 0 | 0 | 65 | 37 | 0 | 0 |
| `warm_e2e_ms` | 5 | 59 | 1 | 37 | 0 | 0 |
| `persistent_ms` | 0 | 44 | 1 | 37 | 20 | 0 |
| `throughput` | 7 | 57 | 1 | 37 | 0 | 0 |
| `numeric` | 64 | 0 | 1 | 37 | 0 | 0 |
| `accuracy` | 64 | 0 | 1 | 37 | 0 | 0 |
| `peak_rss` | 0 | 65 | 0 | 37 | 0 | 0 |
| `average_rss` | 0 | 65 | 0 | 37 | 0 | 0 |
| `cpu_ms` | 0 | 65 | 0 | 37 | 0 | 0 |
| `clean_ms` | 0 | 0 | 36 | 37 | 29 | 0 |
| `core_bytes` | 64 | 0 | 1 | 37 | 0 | 0 |
| `executable_bytes` | 17 | 1 | 0 | 55 | 29 | 0 |
| `complexity` | 0 | 0 | 0 | 102 | 0 | 0 |

Stable metrics and counts:
- `warm_e2e_ms` Stable (5): `erlang`, `julia`, `koka`, `scheme`, `vbnet`.
- `throughput` Stable (7): `erlang`, `julia`, `koka`, `neko`, `nim`, `scheme`, `vbnet` —
  demonstrating metric-independent admission (Throughput exceeds Warm on its own).
- `accuracy`, `numeric`, `core_bytes` Stable: 64 each (65 languages produced 3
  complete Standard sessions; `groovy` had 2 complete sessions due to one
  `unpaired passes` failure and is `Insufficient Evidence`; 37 had `Unavailable`
  timed data because 30 were screen-ineligible and 7 failed integrity/replay
  checks once and were not retried: `autohotkey`, `autoit`, `powershell`,
  `purescript`, `red`, `rhai`, `squirrel`).
- `Verified` and `Independently Reproduced`: **0** (never auto-promoted).

## 4. Verification and deliverables

- `datasets/v0.2-beta/`: 11 tables in CSV/JSONL/Parquet with JSON Schemas,
  54 checksummed files, 20,256 total rows, dataset cards, dictionary, methodology,
  limitations, reproducibility and bundled pre-registration.
- `py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta` -> PASS.
- `py -3.12 -B -m unittest benchmarks.v351.test_v351` (17 tests) -> OK; legacy
  81 unittest suite -> OK; `validate_manifests.py` (102) -> PASS;
  `verify_v35.py --audit` (102 transcripts, 118,223 checks) -> PASS;
  dashboard test -> PASS.
- Full handoff for Astra: `RELEASE_HANDOFF.md` in repository root.
- DeepSeek review note: one single DeepSeek subagent review request for the
  pre-registration was attempted sequentially and rejected by provider frequency
  limit before starting; per anti-retry instructions it was not looped/retried
  (recorded transparently, not counted as a review).
