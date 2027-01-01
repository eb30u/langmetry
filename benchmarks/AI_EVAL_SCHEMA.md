# AI Evaluation Results Schema (Proposed)

**Status: proposal only.** No AI evaluation harness or results exist yet. See
`docs/AI_BENCHMARK.md` for motivation and metrics. This file sketches the JSON
shape an AI evaluation run would emit, separate from language benchmark
results.

## Top-level file: `ai-results/<run_id>.json`

```json
{
  "schema_version": "1.0.0",
  "kind": "ai_evaluation",
  "run_id": "2026-12-29-example",
  "created_at": "2026-12-29T12:00:00Z",
  "mode": "dev",
  "run_manifest": {
    "model": {
      "provider": "example",
      "name": "example-model",
      "version": "2026-12-01",
      "parameters": { "temperature": 0.2, "top_p": 1.0, "max_tokens": 8192 }
    },
    "condition": "docs-assisted",
    "prompt_template_id": "spec-only-v1",
    "prompt_hash": "sha256:...",
    "repair": { "enabled": true, "max_attempts": 3, "feedback": "test-summary" },
    "timeouts": { "generation_seconds": 120, "build_seconds": 120, "test_seconds": 20 },
    "evaluator_version": "0.1.0",
    "spec_hash": "sha256:...",
    "vectors_hash": "sha256:...",
    "reference_hash": "sha256:..."
  },
  "environment": {
    "os": "Windows 11",
    "architecture": "AMD64",
    "python": "3.14",
    "isolation": "container"
  },
  "targets": [
    {
      "language": "Python",
      "slug": "python",
      "trial_count": 5,
      "summary": {
        "first_attempt_success_rate": 0.6,
        "compilation_success_rate": 1.0,
        "mean_repair_attempts": 0.8,
        "correctness_pass_rate": 0.97,
        "mean_tokens_in": 1200,
        "mean_tokens_out": 2400,
        "mean_generation_ms": 18500.0
      },
      "trials": [
        {
          "trial": 1,
          "status": "passed",
          "first_attempt_success": false,
          "compiled": true,
          "repair_attempts": 1,
          "repair_turns": [
            {
              "attempt": 2,
              "status": "passed",
              "feedback": "test-summary",
              "tokens_in": 400,
              "tokens_out": 900,
              "generation_ms": 7200.0
            }
          ],
          "correctness": {
            "static_passed": 135,
            "static_total": 135,
            "random_passed": 40,
            "random_total": 40,
            "categories": {
              "arithmetic": "passed",
              "trigonometry": "passed"
            }
          },
          "failure_kind": null,
          "tokens_in": 1600,
          "tokens_out": 3300,
          "generation_ms": 25700.0,
          "generated_files": [
            { "path": "calc.py", "sha256": "sha256:...", "loc": 210 }
          ]
        }
      ]
    }
  ]
}
```

## Field notes

- `kind` is always `ai_evaluation` so AI results cannot be confused with
  `benchmarks/results/latest.json` (language performance).
- `mode` follows the benchmark convention (`dev` or `official`); only
  official-mode runs on a documented setup may be cited as official.
- Statuses reuse the engine vocabulary where applicable: `passed`, `failed`,
  `unsupported`, `unavailable`, `timed_out`, `not_implemented`.
- `failure_kind` is one of `syntax`, `build`, `wrong_output`,
  `error_mismatch`, `timeout`, `runtime_error`, `no_output`, or `null`.
- `condition` is `docs-assisted` or `unassisted`; never aggregate the two.
- `tokens_*` and `generation_ms` include all repair turns unless a per-turn
  breakdown is present.
- `generated_files` records hashes for auditability; generated code is stored
  separately (if at all) and never auto-merged.
- Rates are in `[0, 1]`. Missing metrics use `null` with a status/reason rather
  than `0`.
- Trial-level records are the source of truth; summaries are derived.

## Proposed per-run manifest file: `ai-runs/<run_id>.json`

Same `run_manifest` object plus `targets` list, `trial_count`, `seed` (if
sampling is used), and `operator`/`hardware` metadata. Keep it separate from
implementation manifests (`implementations/<slug>/meta.json`); an optional
`ai` provenance object may be added to implementation manifests in a future
schema version.
