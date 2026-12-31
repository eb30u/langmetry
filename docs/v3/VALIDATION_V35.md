# V3.5 research validation

**No-Go for scientific publication and ranking.** Go for local descriptive exploration and further correctness work. The 100-language development milestone is open. The [count audit](CLASSIFICATION_V35.md) and [metric protocol](METRIC_VALIDATION.md) answer different questions.

## Snapshot

The initial inventory had 67 implementation manifests, 60 passing execution records, 60 development benchmarks and 47 eligible languages. Reconciliation recovered 11 eligible entries. Two dialects stayed outside the target. The seven previously unrecorded passes brought the subtotal to 65. The baseline of 47 relies on earlier decisions. The independent audit concentrated on the 13 exclusions and seven subsequent additions.

The [current registry](../../registry/progress.json) separates implementation, test and language counts. Historical correctness is not evidence of a fresh V3.5 run. Old toolchain records describe prior executions, without guaranteeing a currently installed tool. The [milestones](../../registry/milestones.json) use Stable Stage A metrics only, excluding correction series, from [linked hashes](../../registry/metrics-v35.json). An empty list grants no validation. A null build flag means no separate build evidence was registered.

The isolated correctness suite used 135 nonempty fixed vectors plus the empty CLI vector, 13 additional boundary cases, 1,000 distinct valid expressions with seed 1500, nine other CLI invocations and one stateful stdin test. Successful sessions retain checksums for source, manifest and call transcript. A common session has 1,159 assertions. Language-specific regressions add separate checks. One state test covers multiple lines. These are deterministic regression checks, without a population model. Source validation does not prove binary provenance. WSL and Windows executions have no pooled performance estimate.

## Timing evidence

A frozen [3.5.0 policy](METRIC_VALIDATION.md) with digest `35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879` wraps collector 3.4.0. V3.4 stays No-Go. Historical replay returned 54 Experimental, 6 Unavailable and 5 Unsupported decisions with no promotions. New measurements were serial. One Smoke batch preceded three Standard batches on one Windows host. The five implementations used Rust 1.98.0, Python 3.12.10, JDK 17.0.20.1, Node 24.13.0 and GHC 9.10.1. Smoke is excluded from admission.

|Language|Warm maximum within CV|Warm between CV|Throughput maximum within CV|Throughput between CV|Timed pass MHz drift by session|
|---|---:|---:|---:|---:|---|
|Rust|10.88%|3.75%|3.78%|8.92%|None flagged|
|Python|4.71%|1.52%|17.71%|3.09%|1|
|Java|8.85%|4.01%|9.86%|4.21%|3|
|JavaScript|5.71%|0.65%|14.31%|5.26%|1 and 2|
|Haskell|11.66%|2.79%|10.15%|9.11%|None flagged|

The sampled endpoints moved between 2,200 and 1,466 MHz in four timed passes, a ratio of 1.50 above 1.15. This explains the policy block. It cannot establish the cause of the observed latency variation. All warm and throughput CVs met the 20% within and 15% between limits. Both metrics independently stayed Experimental for the three affected implementations. Neither qualified for expansion across all five. No sample was discarded. Missing thermal data prevents thermal clearance. Each host process shares OS scheduling and caches. There is no second-machine reproduction.

The 65 decisions include 21 Stable, 25 Experimental, 8 Insufficient Evidence, 6 Unavailable and 5 Unsupported. All five met the deterministic requirements for correctness, numerical probes and core size. Only Rust and Haskell also had stable executable size, warm latency and throughput. The cold and clean-build estimates lack replication within a session. Persistent latency failed convergence or lacked support. Polling cannot bound short peaks and tree resource accuracy is uncalibrated. Complexity has no validated instrument. Empirical ranges have no confidence coverage guarantee. See [all decisions](../../datasets/v0.1-beta/csv/validation.csv) and [session evidence](../../datasets/v0.1-beta/csv/sessions.csv).

## Untimed expansion and corrections

1. Under the [supplement](STATIC_STAGES_V35.md), 14 of 15 passed the fixed and numerical checks in all three sessions. The absolute Scheme launcher printed the Petite Chez Scheme banner and ignored the expected CLI behavior. Running the bare manifest command with 2+2 produced 4.0. Original Scheme accuracy and numerical rows remain Invalid. No timing, CPU or memory expansion was run.
2. The [separate launcher diagnostic](STATIC_FIX_V35.md) passed all three measures at 15. This isolates a command-sensitive problem on this host. It leaves the original results intact.
3. The first C list had 29 distinct members. Both original series are preserved as expanded and diagnostic351. A [predeclared correction](STATIC_352.md) added Lua and repeated all 30 at rotations 0, 2 and 4. [inventory352](../../datasets/v0.1-beta/csv/inventory352.csv) contains 30 stable entry-file sizes. [diagnostic352](../../datasets/v0.1-beta/csv/diagnostic352.csv) contains 90 stable decisions, covering 12,240 fixed assertions and 450 required numerical checks plus source size. The five exploratory probes per run do not enter the gate. Replaying transcripts checks workload, output, source and recorded scores. Existing build products were used. These supplements cannot substitute for Standard performance sessions.

## Offline test coverage

The six unittest modules passed 81 tests. Coverage.py 7.18.1 with branch measurement increased validation35.py from 71% to 85% and static35.py from 29% to 60% after targeted tests. The expanded suite first included beta35.py at 27%. Combined coverage of the three files was 54%. Adding a private export replay exercised 85% overall (validation 100%, static 63%, beta 91%). These numbers describe three files only. The full project and language implementations have no equivalent combined instrumentation.

## Reproduction and release scope

Run `py -3.12 scripts/update_progress.py --check` to check the registry. Run `py -3.12 -m unittest benchmarks.v3.test_metrics35` with V3 dependencies. For the local beta use [reproduction notes](../../datasets/v0.1-beta/REPRODUCIBILITY.md). A fresh export requires the retained private campaign, supplemental transcripts and matching source snapshot. The [offline explorer](../../website/explorer.html) shows metric status, ranges, tool filters and source links. The archive has no signatures. Checksum integrity alone does not establish authenticity.

DeepSeek reviewed the experimental interpretation and highlighted endpoint confounding and argv sensitivity. Its suggestion that the drift should not block expansion was rejected because the predeclared rule is binding. Independent source review remains incomplete. Copyright, dependency and redistribution licensing, environment fingerprint review, metrology and independent reproduction remain open. Keep the beta local. No release authorization is implied.


## Independent findings and regression evidence

The Magpie reviewers used DeepSeek first with Kimi fallback. The coordinator reproduced the following issues in isolation and kept the original failures. The private review notes are in work/v35/qa_*.out. Local reviewer findings are supplemental checks and do not qualify as independent experimental reproduction.

|Issue|Observed before repair|Correction and additional regression|Status|
|---|---|---|---|
|Fantom state|A failed #deg or #ans line updated the state before parsing failed|Validate the whole directive before committing. Follow each malformed directive with sin(90) or ans|Passed|
|Ring underflow|1e-309 printed zero because the denominator overflowed|Scale in bounded powers. Compare exact parsed values for 1e-309 and 5e-324|Passed|
|Pike pole|Degree tan(90) returned a finite approximation|Reject exact odd right angles. Test 90, -270 and 45|Passed|
|Nickle powers|(-1.0001)^10001 returned an overflow from a fixed exponent cutoff|Use logarithmic magnitude and integer parity for large exponents. Test the positive odd and negative even cases|Passed|
|Fish signed zero|0^ans with --ans -00 yielded domain, and 1/00 yielded overflow|Recognize multi-digit zero and test both channels|Passed|

Review suggestions to reject 1e and 2e or continue beyond a blank input line were rejected after checking [the contract](../../spec/SPEC.md). Additional regression checks apply only to their named languages. These findings show why a common tolerance or test total alone is insufficient.

Run `py -3.12 tests/verify_v35.py --audit` to rescore the retained correctness transcripts without starting calculators. The logs contain CLI argument arrays, status and outputs. Stdin is reconstructed from the frozen generator and vectors, so byte-level attestation of the original redirected input is unavailable for these development tests. The deterministic benchmark supplements additionally saved the actual input strings. Rechecking the Stage A order, duplicate evidence identifiers and source hashes left validation.jsonl byte-identical to the first projection.
## Development ledger

|Measure|Snapshot|
|---|---:|
|Implemented, executed and passed, including historical evidence|90|
|Distinct eligible languages|88 / 1,500|
|Gap to 100|12|
|Current V3.5 passes including seven rechecks|30|
|Common and regression assertions on these passes|34,775|
|Passed historical development benchmarks|60|
|Awaiting runtime in the curated registry|51|
|Planned in that registry|3|
|Failed rows in that registry|0|

The 500 PLDB screening rows include known implementations and 386 leads under review. Three architecture rows are tracked separately. Candidates are provisional. Missing license, specification, family and installation details remain unknown where the available source is inconclusive. Haml as a templating format earns no separate general-purpose entry. Toolchain checks used local directories and process-scoped environment settings. No OS policy, machine PATH, priority, affinity or power plan change was required.

|Implementation|Declared toolchain version|Platform used|Assertions|
|---|---|---|---:|
|[Bash](../../implementations/bash/README.md)|5|Ubuntu via WSL|1159|
|[BeanShell](../../implementations/beanshell/README.md)|2.0b6|Windows|1159|
|[C3](../../implementations/c3/README.md)|0.8.7|Windows|1159|
|[Common Lisp](../../implementations/common-lisp/README.md)|2.7.0|Windows|1159|
|[Euphoria](../../implementations/euphoria/README.md)|4.1.0|Windows|1159|
|[Fantom](../../implementations/fantom/README.md)|1.0.84|Windows|1160|
|[Fish](../../implementations/fish/README.md)|3.7.0|Ubuntu via WSL|1160|
|[Forth](../../implementations/forth/README.md)|0.7.3|Ubuntu via WSL|1159|
|[Icon](../../implementations/icon/README.md)|9.4.3|Ubuntu via WSL|1159|
|[Imba](../../implementations/imba/README.md)|2.0.0-alpha.254|Windows|1159|
|[Koka](../../implementations/koka/README.md)|3.2.9|Windows|1159|
|[MoonScript](../../implementations/moonscript/README.md)|0.6.0|Windows|1159|
|[newLISP](../../implementations/newlisp/README.md)|10.7.5|Ubuntu via WSL|1159|
|[Nickle](../../implementations/nickle/README.md)|2.97|Ubuntu via WSL|1160|
|[Nushell](../../implementations/nushell/README.md)|0.118.0|Windows|1159|
|[OCaml](../../implementations/ocaml/README.md)|4.14.1|Ubuntu via WSL|1159|
|[Pike](../../implementations/pike/README.md)|8.0|Ubuntu via WSL|1160|
|[Pony](../../implementations/pony/README.md)|0.78.2|Windows|1159|
|[Rebol](../../implementations/rebol/README.md)|3.22.1|Windows|1159|
|[REXX](../../implementations/rexx/README.md)|3.9.5|Ubuntu via WSL|1159|
|[Rhai](../../implementations/rhai/README.md)|1.28.0|Windows|1159|
|[Ring](../../implementations/ring/README.md)|1.28|Windows|1160|
|[Scheme](../../implementations/scheme/README.md)|8.4|Windows|1159|
|[Sibilant](../../implementations/sibilant/README.md)|0.5.6|Windows|1159|
|[Smalltalk](../../implementations/smalltalk/README.md)|14|Windows|1159|
|[Squirrel](../../implementations/squirrel/README.md)|3.1|Windows|1159|
|[Standard ML](../../implementations/standard-ml/README.md)|5.7.1|Windows|1159|
|[Teal](../../implementations/teal/README.md)|0.24.8|Windows|1159|
|[Umka](../../implementations/umka/README.md)|2.0|Windows|1159|
|[Vala](../../implementations/vala/README.md)|0.56.16|Ubuntu via WSL|1159|

Smalltalk and Koka were repaired. Forth had scratch probes and now has an implementation. The seven existing implementations are listed in the count audit. All other entries here are new integrations. Declared versions may describe the language runtime behind a launcher. The experimental deployment uses Fish and Bash as distinct shells. Their source owns expression parsing. Fish calls a scalar C/libm binding and Bash uses an awk coprocess for numeric primitives. Rebol and Euphoria have buffered transport, with no persistent-latency claim.

### Toolchain custody

Project-local release archives were compared to GitHub release metadata where available. A missing digest is reported as a local hash only. Ubuntu deb packages were checked against SHA-256 from the host's package index before extraction under the project. Package versions and observed compiler versions need not match later releases. These hashes do not show that a complete build can be reproduced bit for bit.

|Archive|SHA-256|Digest comparison|
|---|---|---|
|[arturo-0.11.1-windows-amd64.zip](https://github.com/arturo-lang/arturo/releases/download/v0.11.1/arturo-0.11.1-windows-amd64.zip)|43918adb539a9a0cf571cca00e8491e52ed0394dd692b5d0e02bb9dc9bd0e3d7|matched|
|[bsh-3.0.0.jar](https://github.com/beanshell/beanshell/releases/download/3.0.0/bsh-3.0.0.jar)|f6f9495bfc8ce9217d7e7c43cb669edc4d16e9837c9a1e0d9997d6aa8760f202|matched|
|[euphoria-4.1.0-Windows-x64-57179171dbed.zip](https://github.com/OpenEuphoria/euphoria/releases/download/4.1.0/euphoria-4.1.0-Windows-x64-57179171dbed.zip)|445d39666b3b1bffc1640d183ded1ac4a3400e20f0c00021e4b1d5bbd34e122b|local only|
|[fantom-1.0.84.zip](https://github.com/fantom-lang/fantom/releases/download/v1.0.84/fantom-1.0.84.zip)|3ea9f6728a43cca961ae4094a4cd8cb381d3dc3c57d08b023c9cb19b334bc4d5|matched|
|[nu-0.118.0-x86_64-pc-windows-msvc.zip](https://github.com/nushell/nushell/releases/download/0.118.0/nu-0.118.0-x86_64-pc-windows-msvc.zip)|6ba22579b3c2c9a4a7754b195f83469b2dc2106642f5cc9d880d26300a8978b0|matched|
|[rebol3-bulk-windows-x64.exe](https://github.com/Oldes/Rebol3/releases/download/3.22.1/rebol3-bulk-windows-x64.exe)|964e8fec5f730ae79ccd0c5e474eb1680f570678068fd67030d4885295699424|matched|
|[Ring_1.28_LightRelease_Windows_Binary_64bit.zip](https://github.com/ring-lang/ring/releases/download/v1.28/Ring_1.28_LightRelease_Windows_Binary_64bit.zip)|790e1741e635b2a8f3004c89b8cfc77a4e5c565bce631da23462c2265233cc7d|matched|
|[tl-0.24.8-windows-x86_64.zip](https://github.com/teal-language/tl/releases/download/v0.24.8/tl-0.24.8-windows-x86_64.zip)|2c12fe595ce6cd4750cbc77439185a002ebb53e972bc634d32fc82b7486e56e2|matched|
|[umka_2.0_windows_msvc.zip](https://github.com/vtereshkov/umka-lang/releases/download/v2.0/umka_2.0_windows_msvc.zip)|cb67c5f049bc7e96d8a7a13abcd5d412106298da73c23bb3ddf438b7d33cd992|matched|
|bsh-2.0b6.jar|a17955976070c0573235ee662f2794a78082758b61accffce8d3f8aedcd91047|local only|

The BeanShell 3 artifact and Arturo archive above were probes. BeanShell 2.0b6 passed. The initial Arturo source used unsupported conditional syntax and the GorillaScript draft failed the compiler grammar after host compatibility fixes. Uiua and AngelScript have no accepted implementation. Scratch failures are excluded from the curated pass count. No incomplete candidate receives credit. The independent review requirement is still open for implementations without individual review evidence. The current beta is a checkpoint of accepted work.
