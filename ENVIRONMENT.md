# Polycalc Self-Contained Local Environment

Everything for Polycalc lives inside one folder (originally installed at
`.`). You do **not** need to add its compilers or packages to your
Windows global `PATH` or global npm/pip installations.

## How to open the environment

- **Double-click `start.cmd`** (opens a dedicated PowerShell window with the
  environment active), or
- From any PowerShell prompt, dot-source `env.ps1` to activate the environment
  in that same shell:

  ```powershell
  . .\env.ps1
  ```

Both are relative to the folder containing `env.ps1`, so the whole folder can be
renamed or moved again without editing absolute paths.

## What lives inside this folder

| Folder | Contents |
|--------|----------|
| `.tools/` | Portable compilers, interpreters and runtimes downloaded for the project (gitignored). |
| `.tools/portable/` | Portable copies of toolchains that were previously installed elsewhere via WinGet or installers (Node.js, JDK 17, Dart, PHP, Odin, WinLibs GCC/GFortran, Julia, Lua, R, Rakudo/Raku, SWI-Prolog, Go, Scala CLI, Groovy, Elixir, Erlang, Babashka, Gleam, and GNU Awk in `.tools/portable/gawk`). |
| `.tools/ghc/` | Portable GHC 9.10.1 Haskell compiler toolchain (downloaded directly into this folder). |
| Additional `.tools/` folders | Local runtimes/compilers for the 70-language batch added later: SBCL (`common-lisp`), Petite Chez (`petite`, Scheme), C3 (`c3`), Koka (`koka`), Poly/ML (`polyml`, Standard ML), Pony (`pony`), Pharo (`pharo`, Smalltalk), pForth and Squirrel in `.tools/portable/`. `Imba` and `Civet` are inside `.env/npm/`; none were added to global PATH. |
| `.env/npm/` | Project-local npm install containing `coffeescript`, `elm`, `livescript`, `purescript`, `rescript`, `spago` and `civet` (gitignored). Executables are in `.env/npm/node_modules/.bin`. |
| `.env/pyvenv/` | Dedicated Python 3.14 virtual environment with `hy` (gitignored). |
| `.env/cache/` | Local package/build caches (`ELM_HOME`, npm cache, pip cache, Go `GOCACHE`, `XDG_CACHE_HOME`). |
| `.env/localappdata/` | Project-local `LOCALAPPDATA` redirected by `env.ps1` for tool caches such as Coursier (Scala CLI) and `spago-nodejs`. |
| `.tools/cobol/`, `.tools/racket/`, ... | Toolchains referenced by relative paths from implementation wrappers (for example `implementations/cobol/build.cmd`). |

The test engine and benchmark engine sanitize subprocess environments (keeping
`PATH`, `PATHEXT`, `APPDATA`, `LOCALAPPDATA`, `ELM_HOME`, `JAVA_HOME`, `GOCACHE`,
`GOPATH`, `GOROOT`, `XDG_CACHE_HOME`, etc.), so the local paths and cache variables
set by `env.ps1` propagate into compiler and calculator child processes.

## Base Windows runtimes that remain shared

For practical and technical reasons, a few foundational runtimes stay installed
where Windows/toolchain installers put them and are reused read-only. They are
**not** added as new clutter by activating this environment (their standard
install locations are simply present in the machine `PATH`):

- **Git** (`C:\Program Files\Git`) — version control.
- **Python 3.14 + `py` launcher** — runs `tests/engine.py`, `benchmarks/runner/bench.py`,
  and the Python/Groovy launchers. The Python virtual environment in `.env/pyvenv`
  is layered on top of it so `hy` is not installed in global Python packages.
- **.NET SDK** (`C:\Program Files\dotnet`) — C#, F#, VB.NET.
- **Rust toolchain** (`%USERPROFILE%\.cargo\bin` rustup shims and `.rustup`) —
  rustc resolves toolchains through rustup's per-user home.
- **Free Pascal** (`C:\FPC\3.2.2`, its `fpc.cfg` uses absolute unit paths),
  **Strawberry Perl** (`C:\Strawberry`, Perl `Config` uses absolute prefixes), and
  **Ruby** (`C:\Ruby33-x64`, `RbConfig` records its install prefix).
- **MSVC build tools / linker** where installed, and Windows built-ins
  (`powershell.exe`, `cscript.exe`).

To move the project to another PC, copy this folder and ensure those base
runtimes exist (or place portable versions of them on the base `PATH`).

## Cleaning up global Windows state

After this local environment was verified against all 57 implementations
(10,602/10,602 passing locally on D), the project's temporary entries in the
Windows **User `PATH`** (30 entries removed; a pre-cleanup backup of `User PATH`
is kept in `.env/env-backup/user_path_before_cleanup.txt`) and the global npm
packages (`coffeescript`, `elm`, `livescript`, `purescript`, `rescript`, `spago`)
plus pip user package `hy` installed solely for it were removed so main Windows
stays clean. Machine-level `PATH` was left untouched; `env.ps1` always prepends
the local portable paths so they take precedence. Do **not** delete the user-level AI CLI npm packages that share
`%APPDATA%\npm` (such as OpenCode, Codex, etc.) — they are unrelated to Polycalc.

## Typical commands inside the environment

```powershell
py -3.14 scripts/validate_manifests.py
py -3.14 tests/engine.py --random 50 --seed 20261229 --jobs 12
py -3.14 benchmarks/runner/bench.py --all --mode dev --samples 5 --repeats 2
py -3.14 scripts/update_progress.py
```
