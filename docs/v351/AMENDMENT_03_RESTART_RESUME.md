# V3.5.1 Provenance Note 03 — Resume After External Host/Server Restart

Recorded on resuming Stage F after the host OpenCode/server process was restarted
while Stage F `offset=4` was running. Exit status observed for the interrupted
background shell: `1073807364` (`0x40010004`, Windows logoff/console session event).

## State verified on disk before resuming

- No `run_stage.py` Python process remained alive.
- All completed Standard sessions were intact in `records/<slug>.json` with
  `complete.json` and `session_index.json` entries (`status="complete"`).
- One entry `('koka', 'F', offset=4)` had `status="running"` with `run_id=None`
  (interrupted immediately after `runs.execute` allocated folder
  `94eb022ddbf8401899ca8ef9d5c64326`). Its partial directory remains preserved on
  disk for audit, is **not** resumed or admitted as complete, and `koka` offset 4
  is run once as a fresh Standard session in Stage F resume. (This is recovery
  from an external OS/server shutdown mid-execution, not re-running a completed
  or measured-timing result.)
- File-lock `.writer` uses `msvcrt.locking` OS locks released by the kernel on
  process exit — no stale lock files block resume.

## Anti-retry preservation rule enforced in resume script

`run_stage.py` now seeds its in-memory `failed_in_stage` set at startup from the
persisted `session_index.json` (`stage == current stage` and `status == "failed"`).
Thus implementations that already failed once in Stage F (and `powershell` in
stages C and F) are **not** retried on resume, while implementations whose
remaining rotation was simply skipped earlier due to a sibling failure are
handled per the persisted completed-offset checkpoint skip (`has_complete_any_prior`).

No collector, `validation35` policy, sample sizes, or predeclared gates change.
