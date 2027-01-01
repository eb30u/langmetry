# Squirrel

Squirrel 3.1 implementation of the Polycalc expression evaluator using IEEE double precision (`SQUSEDOUBLE`). All calculator logic is in `calc.nut`. The Python bridge `run.py` writes a small temporary bootstrap `.nut` setting `POLY_CLI_ARGS` and calling `dofile(calc.nut)` so `sq` passes exact string arguments without `cmd.exe` mangling; stdin/stdout/stderr are inherited by the interpreter for native streaming. No build step is required for the prebuilt Windows runtime.

## Platform scope (Windows x64 only)

The verified and promoted route is **Windows x64 only**, pinned to the git-tracked `sq-double.exe` in this directory (SHA-256 `deb36195b7204deabf134b5b03f654096d1db9ce89375d761077b3b475c6d011`, Squirrel 3.1 built with `-DSQUSEDOUBLE -D_SQ64 -static` by `build-runtime.ps1`).

On non-Windows platforms `run.py` fails closed with exit code 1 and a clear stderr message before launching anything. `run.py` never falls back to bare `sq` or `sq.exe` (float32 builds fail the 1e-9 precision tolerance) and never walks checkout ancestor directories. Supporting a future POSIX double-precision cohort would require its own verified `SQUSEDOUBLE` build, non-timing precision preflight, binary SHA-256 pin and separate platform acceptance; no POSIX compatibility is claimed here.

## Runtime resolution (SHA-256 verified, fail closed)

`run.py` checks in strict order and hashes the candidate file before every launch:

1. **`sq-double` on `PATH`** (resolved by `shutil.which("sq-double")`): if a match exists, its SHA-256 must equal the pin; a wrong-hash match fails closed with exit code 1 and is never bypassed to an adjacent binary.
2. **Adjacent `sq-double.exe` beside `run.py`** — used only when no `sq-double` is found on `PATH`: also checked against the same SHA-256 pin and fails closed on mismatch.
3. If neither is available, `run.py` exits 1 with a specific diagnostic (`Error: verified sq-double.exe unavailable (...)`) rather than `Error: syntax`, and spawns no child process.

Launch `OSError`s are also reported cleanly with exit code 1 and the temporary bootstrap file is always removed.

### Clean current-directory (`cwd`) caveat

On Windows, CPython `shutil.which` searches the process **current working directory before `PATH`**, even when `path=` is supplied. Always run `run.py` (and sandbox wrappers) from a **clean `cwd` that contains no stray `sq-double.exe`** (for example a clean fixture directory containing only the calculator sources):

- A wrong-hash `sq-double.exe` in `cwd` shadows `PATH` and causes a fail-closed refusal.
- A valid pinned `sq-double.exe` in `cwd` wins over `PATH` and is reported under the `explicit-path:ok` branch label rather than `adjacent:ok`.

Executed binary identity is protected by the SHA-256 pin in every branch, but clean `cwd` avoids shadowing failures and branch-label differences.

## Direct checkout manual run (Windows x64, adjacent pin)

From `implementations/squirrel` with a clean current directory and no `sq-double` earlier on `PATH` (no PATH profile needed because the adjacent tracked binary is hash-verified):

```sh
py -3 run.py "2+3*4"
```

Omit the expression for streaming stdin mode. `run.py` is the manifest launcher (`meta.json` `run` = `[["py", "-3", "run.py"]]`, `toolchain` = `["sq-double"]`).

## Clean sandbox / fixture run with inline scoped PATH

`meta.json` `source_files` is `["calc.nut", "run.py"]` — `sq-double.exe` is intentionally **not** copied into sandboxes or fixtures. Pass the existing `implementations/squirrel` directory **first** on the child process `PATH` so step 1 resolves the pinned binary in place.

Python recipe (pass `env=profile_env` when spawning fixture runners, or set `os.environ["PATH"]` in the runner process before calling `screen_in_dir` / `verify_v35`, which read or inherit ambient `os.environ`):

```python
import hashlib
import os
from pathlib import Path

repo = Path(r"C:\path\to\Polycalc")  # adjust to your checkout root
rt_dir = (repo / "implementations" / "squirrel").resolve()
bin_path = rt_dir / "sq-double.exe"
expected = "deb36195b7204deabf134b5b03f654096d1db9ce89375d761077b3b475c6d011"
assert hashlib.sha256(bin_path.read_bytes()).hexdigest() == expected

env = dict(os.environ)
env["PATH"] = str(rt_dir) + os.pathsep + env.get("PATH", "")
# Run from a clean cwd containing only calc.nut and run.py (no sq-double.exe):
# subprocess.run(["py", "-3", "run.py", "2+3*4"], cwd=fixture_dir, env=env, check=True)
```

PowerShell process-local scoped PATH recipe (restores the prior `PATH` even on failure; never writes machine/user environment):

```powershell
$rtDir = (Resolve-Path 'C:\path\to\Polycalc\implementations\squirrel').Path
$bin = Join-Path $rtDir 'sq-double.exe'
$expected = 'deb36195b7204deabf134b5b03f654096d1db9ce89375d761077b3b475c6d011'
$hash = (Get-FileHash -LiteralPath $bin -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hash -ne $expected) { throw "sq-double.exe SHA-256 mismatch" }
$prev = $env:PATH
try {
    $env:PATH = "$rtDir;$prev"
    py -3 -c "import subprocess; raise SystemExit(subprocess.run(['py','-3','run.py','2+3*4'], cwd=r'C:\path\to\clean_fixture', check=False).returncode)"
} finally {
    $env:PATH = $prev
}
```

Use a clean fixture directory as `cwd` in place of the placeholder above; never copy `sq-double.exe` into that fixture.

## Redistribution and runtime use in place

All runtime profiles above reference the existing binary **in place** and change only per-process `PATH`. They perform **no binary copies** into sandboxes and **no binary redistribution**, and grant no redistribution rights. Public distribution or bundling of the prebuilt `sq-double.exe` remains subject to a separate repository-owner license/provenance review.

See the [protocol](../../spec/SPEC.md) and [manifest](meta.json).
