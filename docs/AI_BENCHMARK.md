# AI Benchmark Compatibility (Future, Lower Priority)

**Status: proposal only.** No AI evaluation harness, dataset, or results exist
in this repository yet. This document records the intended direction so that
manifests and result schemas do not need breaking changes later.

## Separation from language performance benchmarking

Polycalc's core benchmark measures how fast and correct **existing**
implementations are. The AI benchmark would measure how well a **model**
implements the calculator from the specification. They answer different
questions and must not share rankings:

- Language performance: runtime, memory, build time, coverage of committed
  implementations.
- AI evaluation: quality of generated implementations under controlled
  conditions.

Results live in separate files/directories and reports, with separate schemas
and clearly distinct labels. An AI-generated implementation is not a regular
`implementations/<slug>/` entry until reviewed and merged like any other
contribution.

## Proposed metrics

Per model, per target language, per run (multiple attempts/trials):

- **First-attempt success rate**: share of trials where the first generated
  implementation passes all required correctness tests (static vectors and
  deterministic randomized cases) without human or model edits.
- **Compilation success rate**: share of generated programs that build/start
  under the manifest toolchain (for interpreted languages, "runs at all").
- **Number of repair attempts**: how many feedback iterations were needed
  before passing, or before a cap was reached.
- **Generated code correctness**: pass rate by category, coverage, and failure
  classification (syntax, build, wrong output, error mismatch, timeout).
- **Token consumption**: input and output tokens per trial (and cumulative),
  including repair turns; pricing is out of scope.
- **Generation latency**: wall-clock model time per trial, separate from
  execution time.
- **Docs-assisted vs unassisted**: condition where the model receives
  `spec/SPEC.md` (and optionally test examples) versus minimal prompt only.

Secondary: code size/LOC, dependency usage (should be stdlib-only where
possible), determinism across repeated trials, and whether the model follows
the manifest/CLI/stdin contract.

## Proposed manifest fields

AI evaluation runs would be described by a run manifest (not part of the
implementation manifest v1.0.0). Proposed fields:

```json
{
  "schema_version": "1.0.0",
  "run_id": "2026-12-29-example",
  "model": {
    "provider": "example",
    "name": "example-model",
    "version": "2026-12-01",
    "parameters": { "temperature": 0.2, "top_p": 1.0, "max_tokens": 8192 }
  },
  "condition": "docs-assisted",
  "prompt": { "template_id": "spec-only-v1", "hash": "sha256:..." },
  "targets": ["python", "rust"],
  "trial_count": 5,
  "repair": { "enabled": true, "max_attempts": 3, "feedback": "test-summary" },
  "timeouts": { "generation_seconds": 120, "build_seconds": 120, "test_seconds": 20 },
  "evaluator_version": "0.1.0",
  "spec_hash": "sha256:...",
  "vectors_hash": "sha256:...",
  "reference_hash": "sha256:..."
}
```

The existing `implementations/<slug>/meta.json` (schema v1.0.0) may later gain
an optional `ai` object (e.g., `generated`, `model`, `run_id`, `repair_turns`)
to record provenance for AI-assisted contributions, but this is not part of
the current schema.

## Proposed workflow

1. Freeze prompt template, spec hash, vectors hash, and reference version.
2. For each model/target/trial: generate code in a fresh context (no test
   vectors unless the condition explicitly provides docs).
3. Validate/build/run in the same isolated runner and timeouts used for normal
   implementations; evaluate with the independent reference.
4. If repair is enabled, return only structured test feedback (not reference
   solutions) up to `max_attempts`.
5. Record raw outcomes and metrics in a results JSON matching
   `benchmarks/AI_EVAL_SCHEMA.md`.
6. Report per-model and per-language tables with confidence intervals, keeping
   conditions (docs-assisted vs unassisted) separate.

## Non-goals and guardrails

- Not a leaderboard of "best model"; small trial counts and prompt sensitivity
  limit conclusions.
- Generated code must never be auto-merged or executed outside the sandbox
  policy (`runtimes/policy.json`, container/VM for untrusted code).
- AI evaluation results are never mixed into official language performance
  rankings.

## Priority

Lower priority than completing the language benchmark platform, portable
builds, runtime isolation, and growing the implementation set. Nothing here
is implemented yet.
