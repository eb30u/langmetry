# V3.5.1 Protocol Amendment 02 — Runner Variant Must Not Drop Needed Run Alternatives

Recorded: 2026-12-31 before running Stage C Standard sessions, after Stage A
and Stage B completed. Frozen original `PRE_REGISTRATION_V351.md` and Amendment
01 remain unchanged.

## Observed defect (runner-configuration, not implementation logic)

Stage B completed 42/45 sessions with `valid=True` (`clock=True`). Only `c` and
`cpp` failed both at `row["error"] = "runtime unavailable"` after their
`clean` build succeeded (`code=0`). Their `records` and SQLite records are
preserved in `work/v351/private/` and their `session_index.json` entries remain
marked `status="failed"` (never counted as passing sessions).

Cause: `campaign.variant_for` placed a single argv command `v["run"] = meta["run"][0]`
into `variant`. In `runs.prepare`, `v["run"]` **replaces** `meta["run"]` with
that single alternative. For `c` and `cpp`, `meta["run"]` has two alternatives
`[["./calc"], ["calc.exe"]]`. Under MinGW on Windows `gcc -o calc` creates
`calc.exe`, so alternative `./calc` is absent while `calc.exe` exists. With only
`./calc` passed into `variant`, `pick_command` could not find a run command.

## Fix (prospective, deterministic, before C measurement)

In `campaign.variant_for`:
- Default `run` remains `meta["run"][0]` and `build` remains `meta["build"][0]`.
- Only when `meta["run"][0][0]` is a local extensionless binary path such as
  `./calc` (starts with `./`, no `.exe`/`.com`/`.bat`/`.cmd` extension) and another
  declared alternative in `meta["run"]` targets a `.exe` binary, that `.exe`
  alternative is selected for `variant["run"]`.

Checked properties:
- Every language that already has complete Standard sessions in stages A or B
  (`rust`, `python`, `java`, `javascript`, `haskell`, `csharp`, `go`, `lua`,
  `ruby`, `clojure`, `kotlin`, `php`, `perl`, etc.) keeps **byte-identical**
  `variant` and therefore unchanged `cohort` (`./calc.exe` already ends in `.exe`).
- `c` and `cpp` have **zero** complete Standard sessions so far; all of their
  new Standard sessions in stages C and F use the same new variant and share one
  `cohort`. Final per-language `select_latest_per_offset` selects only
  `status="complete"` sessions (never failed Stage B rows), so `c`/`cpp` final
  validation is formed purely from their three new valid Standard sessions.
- Stage B `stage_validation` for `c`/`cpp` reflects their uncompleted Stage B
  sessions honestly (fewer than 3 valid sessions → `Insufficient Evidence` for
  non-count metrics rather than Stable).
- Engine, policy 3.5.0 and `validation35.grade` are untouched.
