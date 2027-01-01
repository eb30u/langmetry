![Langmetry — The science of programming languages.](website/langmetry/banner.svg)

> **Temporarily paused by the owner.** Development and measurement are suspended. This is a preservation snapshot. Start with [HANDOFF.md](HANDOFF.md) for the repository history, known gaps, backup inventory and restart procedure.

<p align="center">
  <a href="implementations/"><strong>Browse the calculators</strong></a> ·
  <a href="spec/SPEC.md">Read the specification</a> ·
  <a href="PROJECT_STATUS.md">Explore the results</a>
</p>

## One calculator, 100 programming languages

What should `2^3^2` return? A calculator that reads the powers from the left gets `64`. Langmetry's specification groups them from the right, so every implementation must return **512**.

Langmetry uses thousands of checks like this to study how different languages solve the same problem. Once the answers agree, we can ask how much time and memory each implementation needs.

### Try it in Python

From the repository root, run this with Python 3.12.

```sh
python implementations/python/calc.py "2^3^2"
```

Now try `-2^2` and `(-2)^2`. The first gives `-4`, the second `4`. Follow the same expression through the [Python](implementations/python/calc.py), [Rust](implementations/rust/calc.rs) and [Haskell](implementations/haskell/calc.hs) parsers, or browse the [shared test cases](tests/vectors/).

## Language Atlas

[![Language Atlas showing 147 registry entries grouped by toolchain and implementation status](docs/images/atlas-1440.png)](docs/TRANSIT_REVIEW.md)

Each point represents one registry entry. Three orbits group the 102 implementations by toolchain. Two more show the 42 entries awaiting a runtime and the three still in planning. Distance between points has no bearing on performance or ancestry.

[Atlas on mobile](docs/images/atlas-390.png) · [Benchmark Explorer](docs/images/scatter-1440.png) · [Side-by-side comparison](docs/images/comparison-1440.png)

## What the measurements tell us

**118,223 historical V3.5 correctness checks passed** across 102 implementations (100 languages and two dialects). V3.5.1 measured 65 implementations covering 63 distinct languages on one Windows host. Of 1,326 metric decisions, 221 were Stable, 356 Experimental, 107 Insufficient Evidence, 564 Unavailable and 78 Unsupported.

V3.6 revisited the 37 implementations missing measurements. The last [reconciled correctness inventory](preservation/E03C/v36_overlay_e03c.csv) records 17 exact transcript matches and one tolerance-only Git Bash match across 20,864 repeat checks. Squirrel’s separately tested Windows fix awaits a rerun after integration. **No new performance measurements were accepted.**

Only **five** met the stability criteria for warm latency and **seven** for throughput. A single implementation can earn different grades for each metric. No result has been independently reproduced, and the measurements cannot establish a general language ranking.

- [Language-by-language results](PROJECT_STATUS.md) explain missing measurements and failed sessions.
- [Machine-readable results](registry/project-status.json) include medians, sample counts, grades and warnings.
- [Study protocol](docs/v351/PRE_REGISTRATION_V351.md) describes how the experiments were planned.

## About this snapshot

The repository includes calculator sources, tests, benchmark engines and the [Atlas source](website/langmetry/). The full interactive reader requires a local data file that contains raw observations. The frozen datasets, private session logs and some build dependencies are excluded. See the [review handoff](REVIEW_HANDOFF.md) for provenance and omissions. Older records use the name *Polycalc*.

No project-wide license has been granted. Check individual files and dependency notices before reuse.
