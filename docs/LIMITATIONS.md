# Known Limitations

This document lists what Polycalc does **not** do yet. It is intentionally
blunt: the project prefers explicit gaps over misleading numbers.

## Language coverage

- 60 languages are implemented (Python, Rust, C, C++, C#, Java, JavaScript,
  TypeScript, PowerShell, Go, Ruby, Lua, PHP, Perl, Groovy, F#, VB.NET, Julia,
  Dart, Scala, Pascal, Fortran, Elixir, Gleam, Clojure/Babashka, Kotlin, Zig,
  Odin, CoffeeScript, Erlang, VBScript, Nim, V, Prolog, R, Raku, D, Wren,
  Janet, Haxe, Fennel, FreeBASIC, Tcl, AutoIt, J, JScript, AutoHotkey,
  Racket, Crystal, Neko, COBOL (GnuCOBOL), Ada, LiveScript, Elm, ReScript,
  PureScript, Hy, Haskell, AWK, Civet). The 1,500-language goal is long-term.
- Coverage is only the v1 spec subset. Complex numbers, arbitrary precision,
  matrices, units, variables/user-defined functions, hexadecimal/octal input,
  and multi-argument functions are not part of the spec or any implementation.
- Implementations use IEEE-754 double precision (or language equivalents) and
  are not arbitrary-precision calculators. Randomized tests compare against a
  high-precision reference with tolerance; edge cases with large rounding
  differences can be sensitive.
- `%` is percent postfix and `mod` is remainder, pinned by tests; calculators
  expecting `%` as modulo will differ.
- C, C++, and Rust build via Windows `build.cmd`/MSVC conventions with Linux
  `gcc`/`g++`/`rustc` alternatives in manifests; some other toolchains
  (Groovy, Elixir, Kotlin) need launchers on Windows to avoid batch-argument
  mangling. CI installs extra toolchains on a best-effort basis; missing
  runtimes are reported as `unavailable` rather than failures.

## Measurement limitations

- For CLI implementations, parsing and computation happen inside a spawned
  process. The benchmark engine measures end-to-end process time (cold
  startup, warm single-expression e2e, batch throughput); in-process
  computation and parsing latency are **not separately measurable** and are
  reported as `unavailable`.
- Peak memory is sampled with `psutil` polling while the process runs. Short
  processes can exit between samples; Windows sampling granularity and polling
  interval mean the reported peak is a lower bound, not an exact peak. Some
  memory metrics may be `unavailable`.
- Build time is measured around manifest build commands and depends on warm
  caches and toolchains; it is environment-specific.
- Shared CI runners are noisy and shared. CI benchmark numbers are indicative
  only and never official records.
- Dev-mode sample counts are small (and `--quick` smaller still) for fast local
  feedback. Official records require dedicated hardware, full sample counts,
  and documented environment metadata; see `docs/BENCHMARK_METHODOLOGY.md`.
- Not every language supports every metric. Unsupported or unimplemented
  measurements appear as `unsupported`, `unavailable`, `timed_out`, or
  `not_implemented` with a reason, not as zero.

## Web playground

- Execution relies on third-party services: Piston's public instance is
  whitelist-only (HTTP 401), so the site typically falls back to TIO, which is
  a third-party public API with CORS, rate-limit, availability, and latency
  constraints. There is no SLA.
- The `local` adapter requires an operator-deployed server implementing
  `POST <apiBase>/run`; no such backend ships in this repository.
- The site is static and uses inline/generated JS data; restrictive preview
  environments or Content-Security-Policy headers (for example in sandboxed
  previews/iframes) can block external requests to Piston/TIO or a local API.
  Host on a normal static host with appropriate CSP/CORS configuration.
- Browser WASM execution (`browser` adapter) is planned in the design but not
  implemented in the current runner.
- No authentication, accounts, or telemetry. The playground is not an
  untrusted-code execution service.

## Runtime isolation and security

- On Windows, the default engine enforces subprocess timeouts, output caps,
  working-directory isolation, and a sanitized environment allowlist/denylist.
  It does **not** provide OS-level filesystem or network sandboxing by default;
  `network_access: false` in `runtimes/policy.json` is policy intent, not
  kernel enforcement.
- `memory_limit_mb` is `null` by default; memory is monitored, not hard-capped.
- The optional Docker image in `runtimes/docker/` is a convenience baseline and
  is not automatically used by the engines; running untrusted code in
  containers/VM with network disabled is an operator responsibility.
- Repository implementations are reviewed source code, not adversarial
  submissions; there is no fuzzing-based sandbox validation yet.

## Process and tooling

- The registry tracks implemented languages and verified results, but the
  planned-language catalog toward 1,500 entries is still early; progress counts
  reflect only what is recorded.
- Workloads are versioned (`v1`); changing workloads requires a new version to
  keep results comparable.
- Randomized correctness tests use a fixed default seed for reproducibility;
  different seeds must be requested explicitly and are not part of the default
  gate.
- The AI benchmark is a design proposal only (`docs/AI_BENCHMARK.md`); no
  evaluation harness, dataset, or results exist yet.
- Windows-specific scripts mean full local runs on macOS/Linux are untested for
  compiled languages until portable build commands are added.
