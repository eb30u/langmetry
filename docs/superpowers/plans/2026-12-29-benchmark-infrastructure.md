# Benchmark Infrastructure Upgrade — Implementation Plan

**Goal:** Turn Polycalc into a reproducible benchmark platform for independently
implemented calculators, preserving the 9 working implementations.

**Architecture:** Migrate to `implementations/`, `tests/`, `benchmarks/`,
`registry/`, `runtimes/`, `website/`, `scripts/`, `docs/`, `.github/workflows/`.
Central Python engines handle correctness testing, high-precision reference
validation, benchmarking, reporting, and progress tracking.

**Spec:** User brief "Project Architecture & Benchmark Infrastructure Upgrade"
(2026-12-29).

## Global constraints

- Preserve existing implementations and their build conventions.
- Never fabricate benchmark results; unavailable metrics are explicit statuses.
- High-precision independent reference implementation for expected values.
- Manifests versioned and validated.
- Dev measurements are clearly separated from official results.

## Milestones

- [x] M1: Migrate directories (`langs` → `implementations`, `spec/tests` → `tests/vectors`, `web` → `website`).
- [ ] M2: Manifest schema v1.0.0 + upgraded manifests + validator.
- [ ] M3: High-precision reference evaluator + deterministic randomized cases.
- [ ] M4: Universal correctness engine (`tests/engine.py`) + structured reports.
- [ ] M5: Workload generator + benchmark engine + CSV/JSON results.
- [ ] M6: Report generator (`benchmarks/README.md`, rankings, per-language).
- [ ] M7: Registry, progress tracker, runtime isolation policy, docs.
- [ ] M8: GitHub Actions workflows.
- [ ] M9: Run full correctness + dev benchmark on all 9 languages; verify reports; commit + PR.

## Interfaces

- `benchmarks.runner.reference.evaluate(expr, mode="rad", ans=0.0) -> float`, raises `RefError(kind)`.
- `tests.random_cases.generate_cases(n, seed) -> list[dict]`.
- `tests/engine.py` CLI: `--lang`, `--all`, `--no-gallery`, `--random N`, `--seed`, `--report`.
- `benchmarks/runner/bench.py` CLI: `--lang`, `--all`, `--mode dev|official`, `--quick`, `--workloads`, `--no-report`.
- `benchmarks/runner/report.py` reads `benchmarks/results/latest.json` + `benchmarks/results/correctness.json` + registry.
