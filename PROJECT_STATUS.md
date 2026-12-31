# Langmetry project status · 31 December 2026

Langmetry implements one engineering calculator in many languages to study conformance and the behavior of specific builds. The [specification](spec/SPEC.md) defines the calculator. `implementations/<id>/meta.json` describes each launcher, `registry/` identifies entries, `tests/` scores outputs, `benchmarks/` collects and grades evidence, and `website/langmetry/` is the offline 3D reader. Historical files use the earlier name Polycalc.

## Independent recount

- **147 canonical entries** match the frozen registry. The 102 implementation manifests comprise **100 distinct languages** and two dialects, JScript and VBScript. Another 42 entries await runtimes and three are planned. The separate discovery file has 503 leads, with overlaps. No audited 2,000-language catalog was found in the reader.
- **102 of 102 passed** the saved V3.5 suite, including all 100 distinct languages. Offline transcript rescoring produced 118,223 checks. No implementation was rerun. Passing the suite establishes observed conformance only.
- **65 implementations have V3.5.1 observations** including 63 distinct languages and both dialects. Of 72 eligible implementations, seven had no accepted final observations. Thirty failed native screening. Across all panels 248 sessions completed and 11 failed for ten implementations. C and C++ subsequently have data. Groovy contributed two warm sessions. PowerShell failed in two panels.
- **V1** latest development results cover 60 implementations (58 distinct), 755 passed metrics and 325 unavailable. Its 12 raw snapshots overlap and include earlier failures. The union of V1 latest and V3.5.1 measured IDs is 70 (68 distinct). Do not pool the values. The progress file's 60 refers to V1. **V2** has separate adapters, statistics and archive code. No standalone V2 campaign result was identified in the project evidence directories.
- **V3 through V3.5** include session storage, audits, replay and policy validation. The frozen v0.1 pilot has 16,799 rows in 20 tables. Its five implementations have 21 Stable, 25 Experimental, eight Insufficient Evidence, six Unavailable and five Unsupported decisions. **V3.5.1** has 20,256 rows across 11 v0.2 tables, including 15,404 samples and 1,079 panel decisions. The 1,326 final decisions below exclude panel duplicates. Both local bundles matched their 91 and 54 checksums respectively.

Earlier V1 raw files record failed runs for Perl, AutoHotkey, Wren and Hy. Wren and Hy account for six failed metric entries each. These runs remain separate from the later V1 snapshot. The root assembly calculator is a historical artifact outside the registered implementation suite.

## Final evidence

**684 available numeric medians** comprise 221 Stable, 356 Experimental and 107 Insufficient Evidence. There are 564 Unavailable and 78 Unsupported cells. Zero final rows are Failed or Invalid. Failed sessions are recorded separately. No row is Verified, independently reproduced or marked for publication. Counts and per-cell warnings are in [project-status.json](registry/project-status.json).

|Metric|Stable|Experimental|Insufficient Evidence|Unavailable|Unsupported|
|---|---:|---:|---:|---:|---:|
|`accuracy`|64|0|1|37|0|
|`average_rss`|0|65|0|37|0|
|`clean_ms`|0|0|36|37|29|
|`cold_e2e_ms`|0|0|65|37|0|
|`complexity`|0|0|0|102|0|
|`core_bytes`|64|0|1|37|0|
|`cpu_ms`|0|65|0|37|0|
|`executable_bytes`|17|1|0|55|29|
|`numeric`|64|0|1|37|0|
|`peak_rss`|0|65|0|37|0|
|`persistent_ms`|0|44|1|37|20|
|`throughput`|7|57|1|37|0|
|`warm_e2e_ms`|5|59|1|37|0|

## Problems and open decisions

- The historical [results narrative](docs/v351/RESULTS_V351.md) overstates replication. Only 64 implementations have three warm sessions. The other 37 have zero. It also overlooks PowerShell's second failure. The original records remain unchanged. The progress checker flags stale Rust pilot evidence. The frozen v0.1 Icon baseline predates a source change. Compare frozen checksums separately from live source hashes.
- Historical launcher resolution and fallback handling affected earlier attempts. See the three amendments in `docs/v351/`. The sandbox still has missing commands, dependency failures and failed smoke tests. Replay mismatches, audit assertions and unpaired passes require investigation. A session error alone does not identify a calculator defect. A previous screen probe review also recorded an unclosed-reader warning.
- One Windows host, unknown thermal conditions, frequency drift and background load limit inference. Cold start and build have too few observations. CPU and memory use uncalibrated 20 ms process-tree replay that can miss peaks. Stability applies per metric. These results cannot establish language rankings.
- The Transit Instrument reader contains 147 records, a WebGL2 view with Canvas fallback, timeline, charts and comparisons. Its local data includes sorted raw values. Discovery dates and families are incomplete and provisional. Browser emulation cannot establish physical-device compatibility. See [visual review](docs/TRANSIT_REVIEW.md).
- No root distribution license was found. Hy and ReScript declare MIT and 100 manifests specify no license. Dependency, runtime, catalog and dataset rights remain open. Both frozen bundles restrict distribution. Historical paths, private session logs and Git identities require protection. The private export omits restricted material. No public release, deployment or further campaign is authorized.

## Language-by-language status

Checks are passing V3.5 assertions. V1 counts passed metrics in the latest development file. Warm counts V3.5.1 sessions. The five counts follow the metric table's column order **Stable / Experimental / Insufficient / Unavailable / Unsupported**. A dash means no applicable record or no additional note. Every implementation lacks complexity observations. For an otherwise measured row, a missing artifact has no recorded observation or deeper explanation. N/A indicates unsupported operations. Screen failures and session errors explain missing runs. Letters before errors are panel IDs.

|Entry|Checks|V1|Warm|S/E/I/U/X|Coverage notes and failed attempts|
|---|---:|---:|---:|---|---|
|ActionScript |—|—|—|—|awaiting runtime|
|Ada |1159|11|3|4/6/2/1/0|—|
|Agda |—|—|—|—|awaiting runtime|
|ALGOL 68 |1159|—|0|0/0/0/13/0|CLI smoke failed rc=9009|
|AngelScript |1159|—|0|0/0/0/13/0|Build failed · missing header|
|APL |—|—|—|—|awaiting runtime|
|Arturo |1159|—|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Assembly |—|—|—|—|awaiting runtime|
|AutoHotkey |1159|12|0|0/0/0/13/0|No accepted observations; F replay mismatch|
|AutoIt |1159|12|0|0/0/0/13/0|No accepted observations; F replay mismatch|
|Awk |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Bash |1159|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|BASIC |—|—|—|—|awaiting runtime|
|Batch |—|—|—|—|planned|
|BeanShell |1159|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|Befunge |—|—|—|—|awaiting runtime|
|BQN |—|—|—|—|awaiting runtime|
|Brainfuck |—|—|—|—|awaiting runtime|
|C |1159|11|3|4/6/2/1/0|B audit assertion|
|C-- |—|—|—|—|awaiting runtime|
|C3 |1159|—|3|4/6/2/1/0|—|
|Cairo |—|—|—|—|awaiting runtime|
|Chapel |—|—|—|—|awaiting runtime|
|Civet |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Clojure |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|COBOL |1159|14|0|0/0/0/13/0|Build failed · COBOL configuration|
|CoffeeScript |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Common Lisp |1159|—|3|3/6/1/1/2|build N/A; artifact N/A|
|Coq |—|—|—|—|awaiting runtime|
|C++ |1159|14|3|4/6/2/1/0|B audit assertion|
|Crystal |1159|14|3|4/6/2/1/0|—|
|C# |1159|14|3|3/6/2/2/0|no artifact observation|
|CUDA |—|—|—|—|planned|
|D |1159|14|3|4/6/2/1/0|—|
|Dart |1159|14|3|4/6/2/1/0|—|
|Delphi (dialect) |—|—|—|—|awaiting runtime|
|Eiffel |—|—|—|—|awaiting runtime|
|Elixir |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Elm |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Erlang |1159|12|3|5/4/1/1/2|build N/A; artifact N/A|
|Euphoria |1159|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|Factor |1159|—|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Fantom |1160|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|Fennel |1159|10|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Fish |1160|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|Forth |1159|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|Fortran |1159|14|3|4/6/2/1/0|—|
|FreeBASIC |1159|11|3|4/6/2/1/0|—|
|F# |1159|14|3|3/6/2/2/0|no artifact observation|
|Gleam |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Go |1159|11|3|4/6/2/1/0|—|
|GorillaScript |1159|—|0|0/0/0/13/0|Build failed · missing module|
|Groovy |1159|12|2|0/3/7/1/2|F unpaired passes; build N/A; artifact N/A|
|Hare |—|—|—|—|awaiting runtime|
|Haskell |1159|14|3|4/6/2/1/0|—|
|Haxe |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Hy |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Icon |1159|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|Idris |—|—|—|—|awaiting runtime|
|Imba |1159|—|3|3/5/2/2/1|no artifact observation; persistent N/A|
|INTERCAL |—|—|—|—|awaiting runtime|
|Io |—|—|—|—|awaiting runtime|
|J |1159|12|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Janet |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Java |1159|14|3|3/6/2/2/0|no artifact observation|
|JavaScript |1159|12|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|JScript (dialect) |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Julia |1159|12|3|5/4/1/1/2|build N/A; artifact N/A|
|K |—|—|—|—|awaiting runtime|
|Koka |1159|—|3|5/4/2/2/0|no artifact observation|
|Kotlin |1159|14|3|3/6/2/2/0|no artifact observation|
|LabVIEW |—|—|—|—|awaiting runtime|
|Lean |—|—|—|—|awaiting runtime|
|LiveScript |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|LOLCODE |—|—|—|—|awaiting runtime|
|Lua |1159|12|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Malbolge |—|—|—|—|awaiting runtime|
|MATLAB |—|—|—|—|awaiting runtime|
|MicroPython |—|—|—|—|awaiting runtime|
|Modula-2 |1159|—|0|0/0/0/13/0|Build failed · WSL shell missing|
|Mojo |—|—|—|—|awaiting runtime|
|MoonScript |1159|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|Move |—|—|—|—|planned|
|Neko |1159|13|3|4/5/2/2/0|no artifact observation|
|newLISP |1159|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|Nickle |1160|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|Nim |1159|11|3|4/6/2/1/0|—|
|Nushell |1159|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|Oberon |1159|—|0|0/0/0/13/0|Build failed · path missing|
|Objective-C |1159|—|0|0/0/0/13/0|Build failed · WSL shell missing|
|OCaml |1159|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|Octave |1159|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|Odin |1159|14|3|4/5/2/1/1|persistent N/A|
|OpenCL |—|—|—|—|awaiting runtime|
|Pascal |1159|14|3|4/6/2/1/0|—|
|Perl |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|PHP |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Pike |1160|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|PL/I |—|—|—|—|awaiting runtime|
|Pony |1159|—|3|4/6/2/1/0|—|
|PowerShell |1159|12|0|0/0/0/13/0|No accepted observations; C replay mismatch, F replay mismatch|
|Prolog |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|PureScript |1159|13|0|0/0/0/13/0|No accepted observations; F replay mismatch|
|Python |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Q |—|—|—|—|awaiting runtime|
|QBasic (dialect) |—|—|—|—|awaiting runtime|
|R |1159|12|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Racket |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Raku |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|ReasonML |—|—|—|—|awaiting runtime|
|Rebol |1159|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|Red |1159|—|0|0/0/0/13/0|No accepted observations; F audit assertion|
|ReScript |1159|13|3|3/5/2/2/1|no artifact observation; persistent N/A|
|REXX |1159|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|Rhai |1159|—|0|0/0/0/13/0|No accepted observations; F audit assertion|
|Ring |1160|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|Roc |—|—|—|—|awaiting runtime|
|Ruby |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Rust |1159|11|3|4/6/2/1/0|—|
|Scala |1159|14|3|3/6/2/2/0|no artifact observation|
|Scheme |1159|—|3|5/4/1/1/2|build N/A; artifact N/A|
|Scratch |—|—|—|—|awaiting runtime|
|Sed |—|—|—|—|awaiting runtime|
|Self |—|—|—|—|awaiting runtime|
|Sibilant |1159|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|Simula |—|—|—|—|awaiting runtime|
|Smalltalk |1159|—|0|0/0/0/13/0|CLI smoke failed rc=1|
|Solidity |—|—|—|—|awaiting runtime|
|Squirrel |1159|—|0|0/0/0/13/0|No accepted observations; F audit assertion|
|Standard ML |1159|—|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Swift |—|—|—|—|awaiting runtime|
|Tcl |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Teal |1159|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|TypeScript |1159|12|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Umka |1159|—|0|0/0/0/13/0|run command unavailable in native sandbox|
|V |1159|14|3|4/6/2/1/0|—|
|Vala |1159|—|0|0/0/0/13/0|build command unavailable in native sandbox|
|Vale |—|—|—|—|awaiting runtime|
|VBA (dialect) |—|—|—|—|awaiting runtime|
|VB.NET |1159|14|3|5/4/2/2/0|no artifact observation|
|VBScript (dialect) |1159|12|3|3/6/1/1/2|build N/A; artifact N/A|
|Verilog |1159|—|0|0/0/0/13/0|Build failed · WSL shell missing|
|VHDL |—|—|—|—|awaiting runtime|
|WebAssembly |1159|—|3|3/5/2/2/1|no artifact observation; persistent N/A|
|Whitespace |—|—|—|—|awaiting runtime|
|Wren |1159|12|3|3/5/1/1/3|build N/A; artifact N/A; persistent N/A|
|Zig |1159|14|3|4/6/2/1/0|—|
