# V3.5.1 Protocol Amendment 01 — Pre-Session Environment Guard Sampling

Recorded: 2026-12-31 (before resuming Stage B Standard sessions, after Stage A
and partial Stage B had been measured). The original frozen pre-registration
`PRE_REGISTRATION_V351.md` (SHA-256 `6dcd63c414e57512e893685aae359a27c0179d310680ec7bd39a3234300f7d7f`,
frozen commit `9c58667000ef92cb96d3f916dfb7e46ce1a56894`) remains unchanged and
immutable.

## Observed event (reason for amendment)

- Stage A (`A`, 15 Standard sessions) completed in 263.5 s with all 15 sessions
  `valid=True` and `clock=True`. Metric admission under `validation35` policy
  3.5.0 graded `accuracy` and `numeric` `Stable` (5/5) and timed warm/throughput
  `Experimental` (5/5) due to recorded endpoint `frequency drift` and/or
  `background load` warnings.
- Early in Stage B (`offset=0`), after `rust`, `python`, `java` completed
  `valid=True`, `env_guard` halted the stage before `javascript` because two
  **1-second** `psutil.cpu_percent` samples read `26.3%` then `21.6%`.
- Read-only 3-second diagnostic snapshot (`work/v351/diag_cpu.py`) showed total
  machine CPU load at **12.4%**, with transient bursts from Windows Search
  indexing (`SearchIndexer.exe`, `SearchProtocolHost.exe`), Windows Defender
  (`MsMpEng.exe` scanning newly built temporary binaries), and a harness
  `pwsh.exe` background task.
- Session `cohort` digests were checked offline and verified **identical** across
  stages A and B for the same language (`mixed cohorts: {}`).

## Predeclared change (prospective only)

Only the **pre-session environment guard** policy (when to start or halt a
session) is adjusted; collector, admission grader `validation35`, sample sizes
and thresholds are untouched:

1. Pre-session load check uses a **5-second windowed** CPU load sample instead of
   a single 1-second sample, with a **40% hard-hold threshold** (replaces the
   20% 1-second hard halt). At most **one 20-second settle pause** is allowed per
   session start. If the 5-second load is still > 40% after that single pause,
   **halt the stage immediately** (exit 42, `halt_flag.json`) with no benchmark
   retries.
2. Runs that execute under moderate transient load (between 20% and 40% windowed
   or brief spikes flagged by the engine's endpoint sampling) are allowed to
   run **once** and are graded by `validation35.grade` **strictly as it already
   works**: `background load` (>20% endpoints) and `frequency drift` (>1.15 MHz
   ratio) warnings automatically prevent `Stable` and produce `Experimental`.
   No retries are ever made to chase a better timing result.
3. Hard halt conditions that remain **unchanged**:
   - available RAM < 512 MiB;
   - competing measurement processes detected;
   - calibration precondition failure (`calibration.json` monotone/timeout).
   `clock_ok` failures remain graded `Invalid` for timed metrics by `validation35`.
4. Checkpoints already completed in Stage A and partial Stage B are retained
   (`cohort` identity verified unchanged). Stage B resumes from its own
   per-language checkpoint records (`has_complete`); prior `halt_flag.json` is
   archived as `halt_flag_stageB_attempt1.json`.

## Justification

Reducing false stage-halts from 1-second Windows indexing/AV spikes while
preserving the automatic `Experimental` classification on any timing pass with
>20% endpoint load or >1.15 frequency ratio keeps the experiment conservative on
metric claims (never upgrading Experimental to Stable) and avoids both aimless
repetition and wasted completed sessions. Recording this amendment and committing
it **before** resuming Stage B keeps the audit trail explicit and timestamped.
