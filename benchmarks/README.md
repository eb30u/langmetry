# Polycalc Benchmarks

> **Development-mode results (indicative only).** This run used dev-mode sample counts and is **not an official record**. Rankings in dev mode are development indicators only. Only official-mode runs on documented, dedicated hardware may be cited as official results.

Run `2026-12-29T18:31:30Z` · mode `dev` · engine `1.1.0` · schema `1.0.0` · workloads `workloads.v1` · git `c297b116d1a3`

## Overview

This directory is the generated home of the Polycalc benchmark platform. Deterministic workloads (`workloads.v1`) are evaluated by the centralized engine (`benchmarks/runner/bench.py`) against the independent high-precision reference (`benchmarks/runner/reference.py`), with reporting in `benchmarks/runner/report.py`.

Every timing is an end-to-end subprocess measurement. Unavailable metrics are shown as `—` here and carry an explicit status and reason in the per-language reports; values are never fabricated. Only verified results (overall status `passed` and metric status `passed`) are ranked.

## Methodology

- [Benchmark methodology](../docs/BENCHMARK_METHODOLOGY.md)
- [Known limitations](../docs/LIMITATIONS.md)
- [Security model](../docs/SECURITY.md)
- [Workload manifest](workloads/v1/manifest.json) — version `workloads.v1`, deterministic seed and sizes
- [Benchmark engine source](runner/bench.py) · [workload generator](workloads/generate.py) · [report generator](runner/report.py)

The original generated report and machine details remain in the private checkout. See [the historical recount](../PROJECT_STATUS.md) and [the pause handoff](../HANDOFF.md).
