# Independent language-count reconciliation

Frozen V3.5 intake. The previous report had 60 passing implementations. Only 47 had an eligible registry classification. Twelve lacked a curated row and one was a dialect. The progress merger assigned missing rows unclassified and the target function allowed only implemented language or esolang entries with passed correctness. The first 47 are carried forward under their existing policy decisions. This audit covers the 13 exclusions and seven later passes.

Review rule under [policy sections 2–2.2](../../registry/POLICY.md) — inspect the source grammar, semantics, backing documentation, actual calculator parser and execution route. A common backend, VM or runtime is neutral. An implementation of another standard alone is not a distinct language. Family ancestry is informational. Only a dialect has a binding parent below. PLDB was used for discovery only. This is a coordinator review independent of the old categorization, without an external certification claim.

**47 + 11 = 58 of the original 60. All seven later passes count, giving 65 of 67.** The two excluded dialects have their own calculators and passing results. Two subsequent repairs brought the separate running total to 67 of 69. No historical benchmark changed.

## Historical exclusions

Source and language | Original curated class and status | Current class and status | Parent or lineage | Decision and documentation
---|---|---|---|---
[AutoHotkey](../../implementations/autohotkey/calc.ahk) | absent / unclassified | language / implemented | AutoIt lineage | v2 hotkeys, expression syntax, objects and function binding. Separate interpreter and semantics from AutoIt. [Reference](https://github.com/AutoHotkey/AutoHotkey)
[AutoIt](../../implementations/autoit/calc.au3) | absent / unclassified | language / implemented | — | Func/EndFunc, ByRef and parameter rules. Its own scripting grammar and interpreter. [Reference](https://www.autoitscript.com/autoit3/docs/intro/lang_functions.htm)
[Civet](../../implementations/civet/calc.civet) | absent / unclassified | language / implemented | — | Destructuring, pipelines and expression-oriented control flow defined by Civet. Node executes compiler output. [Reference](https://civet.dev/reference)
[Fennel](../../implementations/fennel/calc.fnl) | absent / unclassified | language / implemented | Lisp family | Lisp forms, patterns and compile-time macros. Lua is the target. [Reference](https://github.com/bakpakin/Fennel/blob/main/README.md)
[FreeBASIC](../../implementations/freebasic/calc.bas) | absent / unclassified | language / implemented | BASIC lineage | Explicit #lang fb, a separately documented compiler language with pointers and typed declarations. The qb compatibility mode has different rules and earns no extra entry. [Reference](https://www.freebasic.net/wiki/CompilerOptlang)
[Hy](../../implementations/hy/calc.hy) | absent / unclassified | language / implemented | Lisp family | Reader forms, special forms and macros generating Python AST. Python hosts execution. [Reference](https://hylang.org/hy/doc/v1.1.0/whyhy)
[Janet](../../implementations/janet/calc.janet) | absent / unclassified | language / implemented | Lisp family | Distinct forms, PEGs, fibers and tables on its own VM. [Reference](https://janet-lang.org/docs/index.html)
[JScript](../../implementations/jscript/calc.js) | absent / unclassified | dialect / implemented | javascript | Targets JScript 5.8, an ECMAScript 3 dialect per MS-ES3. No separate Windows Script Host credit. [Reference](https://learn.microsoft.com/en-us/openspecs/ie_standards/ms-es3/940eb5a7-43a3-44dc-82c7-44188eb8ef9e)
[LiveScript](../../implementations/livescript/calc.ls) | absent / unclassified | language / implemented | CoffeeScript lineage | Function arrows, currying and pattern matching with defined JS lowering. [Reference](https://livescript.net/)
[Neko](../../implementations/neko/calc.neko) | absent / unclassified | language / implemented | — | The source is Neko language syntax with functions and builtins compiled by nekoc. No credit for the VM itself. [Reference](https://nekovm.org/specs/syntax/)
[ReScript](../../implementations/rescript/src/Main.res) | absent / unclassified | language / implemented | ML family | Typed variants, pattern matching and type inference. JS is the deployment target. [Reference](https://rescript-lang.org/docs/manual/extensible-variant/)
[VBScript](../../implementations/vbscript/calc.vbs) | dialect / planned | dialect / implemented | visual-basic | Visual Basic scripting subset with Variant rules. Registry policy section 2 explicitly groups it with Visual Basic. [Reference](https://learn.microsoft.com/en-us/windows/win32/com/translating-to-vbscript)
[Wren](../../implementations/wren/calc.wren) | absent / unclassified | language / implemented | — | Class, method and fiber semantics defined independently of the host embedding API. [Reference](https://wren.io/)

## Seven new correctness results

Source and language | Original curated class and status | Current class and status | Parent or lineage | Decision and documentation
---|---|---|---|---
[Scheme](../../implementations/scheme/calc.ss) | language / awaiting_runtime | language / implemented | Lisp family | R6RS lexical syntax, continuations and library semantics. Petite Chez is one implementation. [Reference](https://www.r6rs.org/)
[Common Lisp](../../implementations/common-lisp/calc.lisp) | language / awaiting_runtime | language / implemented | Lisp family | Common Lisp specification, packages, multiple values and CLOS. SBCL is one implementation. [Reference](https://www.lispworks.com/documentation/HyperSpec/Front/index.htm)
[Standard ML](../../implementations/standard-ml/calc.sml) | language / awaiting_runtime | language / implemented | ML family | Definition of Standard ML, structures, signatures and type inference. Poly/ML is one implementation. [Reference](https://smlfamily.github.io/)
[C3](../../implementations/c3/calc.c3) | absent / unclassified | language / implemented | C lineage | C3 grammar, contracts, modules and error handling. Shares ancestry with C. [Reference](https://c3-lang.org/)
[Imba](../../implementations/imba/calc.imba) | absent / unclassified | language / implemented | — | Dedicated tags, methods and reactive semantics before JS lowering. [Reference](https://imba.io/)
[Pony](../../implementations/pony/main.pony) | absent / unclassified | language / implemented | — | Actors, reference capabilities and asynchronous behaviors. Compiler backend is irrelevant. [Reference](https://www.ponylang.io/)
[Squirrel](../../implementations/squirrel/calc.nut) | absent / unclassified | language / implemented | — | Tables, delegates and closures. The double precision interpreter is one build. [Reference](https://www.squirrel-lang.org/doc/sqman.html)

## Subsequent repairs

Source and language | Original curated class and status | Current class and status | Parent or lineage | Decision and documentation
---|---|---|---|---
[Koka](../../implementations/koka/calc.kk) | absent / unclassified | language / implemented | — | Algebraic effects and handlers. The C backend supplies native primitives. [Reference](https://koka-lang.github.io/koka/doc/book.html)
[Smalltalk](../../implementations/smalltalk/calc.st) | language / awaiting_runtime | language / implemented | — | Message sends, blocks and classes. Pharo is the implementation, Python passes arguments. [Reference](https://pharo.org/)

## Independent arithmetic check

An independent DeepSeek response proposed 67 of 67. It treated JScript and VBScript as languages in their own right. For this project's denominator, the explicit dialect policy and the JScript 5.8 execution target override that recommendation. The two passing implementations stay visible. Treating all 12 missing rows as eligible would also overcount JScript. No change was based on a shared runtime. The seven subsequent test records have separate transcript hashes in [correctness-v35.json](../../registry/correctness-v35.json).

A separate registry consistency pass reconciled 38 stale planned or awaiting-runtime labels against existing manifests and historical evidence. Those entries were already merged as implemented in progress.json. This reconciliation adds zero to the denominator.

The later V3.5 additions are tracked separately in the [campaign report](VALIDATION_V35.md). The treatment of [Teal](https://teal-language.org/) as independent is a policy judgment under section 2.1, based on its static type language, records and unions. Its documentation also uses the term dialect. BeanShell is counted for its scripting grammar, loose typing and scripted methods. Reconsider these two decisions if the policy changes. They do not affect the original 60 or seven.
