# Runtimes and Isolation

`runtimes/policy.json` (schema 1.0.0) holds the default runtime isolation
settings used by Polycalc's local/CI execution (correctness tests and
benchmarks). This directory documents what is actually enforced and how to
isolate untrusted code more strongly.

## What the engines enforce today

For each subprocess spawned by `tests/engine.py` and
`benchmarks/runner/bench.py`:

- **Timeouts** from `runtimes/policy.json`: build 120 s, test 20 s, benchmark
  20 s. Exceeding a timeout kills the process and records `timed_out`.
- **Output cap**: `max_output_bytes` (1 MiB) limits captured stdout/stderr.
- **Sanitized environment**: only allowlisted variables are passed
  (`SystemRoot`, `PATH`, `TEMP`, `TMP`, `HOME`, `USERPROFILE`, `LANG`,
  `LC_ALL`, `DOTNET_CLI_TELEMETRY_OPTOUT`, `DOTNET_NOLOGO`). Variables matching
  the denylist (`GITHUB_TOKEN`, `GH_TOKEN`, `*KEY*`, `*SECRET*`, `*TOKEN*`,
  `*PASSWORD*`, `AWS_*`, `AZURE_*`) are stripped; the denylist wins.
- **Working directory**: the implementation directory (or a controlled temp
  directory where an engine requires it).
- **Memory**: sampled with `psutil` for reporting. `memory_limit_mb` is `null`
  by default, so there is no hard memory cap.

## What is NOT enforced by default (especially on Windows)

- **No OS-level network sandbox.** `network_access: false` is policy intent;
  the engine does not block sockets. A process could still make network calls.
- **No filesystem sandbox.** Subprocesses inherit the invoking user's file
  permissions. They could read/write outside the working directory.
- **No hard memory/CPU limits** beyond timeouts and output caps.
- **No container/VM/seccomp/AppContainer** is applied automatically.

For reviewed repository implementations this is an accepted trade-off. For
untrusted code (external PRs from forks, generated code, a public `local`
adapter) it is not sufficient. See `docs/SECURITY.md` for the threat model.

## Running untrusted code in a container

`runtimes/docker/Dockerfile` provides a simple Ubuntu-based image with common
toolchains (Python, Node.js, GCC/G++, Rust, Java, .NET SDK) for evaluating
implementations in a Linux environment. It is **not** built or used
automatically by the engines. Example usage:

```powershell
docker build -t polycalc-runtime -f runtimes/docker/Dockerfile .
docker run --rm --network none --memory 1g --cpus 1 --pids-limit 256 `
  -v "${PWD}:/work:ro" -w /work polycalc-runtime `
  python3 tests/engine.py --lang python --no-gallery
```

Notes:

- `--network none`, `--memory`, `--cpus`, `--pids-limit`, and a non-root user
  are the important isolation flags; adjust to your environment.
- Mount only what is needed and prefer read-only mounts plus a disposable
  writable directory for build outputs.
- Toolchain versions in the image are whatever Ubuntu packages provide; pin
  versions or extend the Dockerfile for reproducible official benchmarks.
- Some manifests currently use Windows-specific build commands (`build.cmd`,
  `calc.exe`); those need portable build/run alternatives to work in Linux
  containers (Rust already lists `./calc` as a run alternative).

## Guidance for a public execution endpoint

The repository does not ship a public execution API. If you deploy the
website's `local` adapter (`POST <apiBase>/run`):

1. Put it behind authentication/API keys, rate limiting, request size limits,
   and origin controls.
2. Never execute code on the web host directly. Dispatch each request to a
   fresh container/VM/microVM with network disabled, read-only filesystem,
   non-root user, and CPU/memory/PID/time limits.
3. Use strict timeouts and output caps, discard the sandbox after each job,
   and never inject secrets into the environment.
4. Treat Piston/TIO as third-party services with their own limits; do not send
   private code or secrets.

On Windows, strong isolation requires a VM (e.g., Windows Sandbox/Hyper-V),
containers with process isolation, or a restricted low-privilege account plus
Job Objects; the default engines provide none of these.
