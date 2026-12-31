# Security Model

Polycalc runs code from `implementations/<slug>/` as local subprocesses during
correctness tests and benchmarks, and the static website can send calculator
source to third-party or operator-hosted execution services. This document
describes the current controls, what they do **not** guarantee, and how to
isolate untrusted code.

## Threat model

**In scope today**

- Accidental or malicious implementation code trying to read environment
  secrets (tokens, cloud credentials, passwords), hang indefinitely, produce
  unbounded output, or escape its working directory.
- A public playground being mistaken for a free remote code execution service.

**Not fully mitigated by default**

- Repository implementations are trusted, reviewed source code. A malicious
  contributor's code still runs on the developer/CI machine with the developer's
  user privileges unless run inside a container/VM.
- A public `local` adapter, if deployed without isolation, would let anyone
  execute arbitrary code on the server. Do not deploy it without the controls
  below.

## Controls enforced by the engines

Configured in `runtimes/policy.json` (schema 1.0.0):

- **Timeouts**: build 120 s, test 20 s, benchmark 20 s (per subprocess). Timed
  out processes are killed and reported as `timed_out`.
- **Output caps**: `max_output_bytes` (1 MiB) prevents unbounded stdout/stderr
  memory growth.
- **Sanitized environment**: only allowlisted variables are passed through
  (`SystemRoot`, `PATH`, `TEMP`, `TMP`, `HOME`, `USERPROFILE`, `LANG`,
  `LC_ALL`, `DOTNET_CLI_TELEMETRY_OPTOUT`, `DOTNET_NOLOGO`), and denylisted
  patterns (`GITHUB_TOKEN`, `GH_TOKEN`, `*KEY*`, `*SECRET*`, `*TOKEN*`,
  `*PASSWORD*`, `AWS_*`, `AZURE_*`) are always stripped. Denylist wins.
- **Working directory**: subprocesses run in the language's implementation
  directory (or a controlled temp directory where the engine requires it)
  rather than an arbitrary user directory.
- **Memory monitoring**: peak memory sampled via psutil. `memory_limit_mb` is
  `null` by default (monitor only, no hard cap).

## What is NOT enforced on Windows by default

- **No OS-level network sandbox.** `network_access: false` is policy intent.
  A subprocess can still open sockets unless the host blocks it (firewall,
  container `--network none`, Windows Firewall rules, or AppContainer).
- **No OS-level filesystem sandbox.** A subprocess runs with the invoking
  user's file permissions and could read/write outside its working directory.
- **No hard memory/CPU cgroup limits.** Timeouts and output caps are the only
  hard limits by default.
- **No seccomp / AppContainer / job object restrictions** are configured by
  the Python engines.

CI runners are ephemeral VMs, which limits persistence but does not protect
secrets beyond environment hygiene; never expose secrets to benchmark jobs.

## Executing untrusted implementations safely

Use defense in depth when running code you do not trust (external
submissions, PRs from forks, the `local` web adapter):

1. **Container or VM per run** with a read-only root filesystem where
   possible, a non-root user, dropped capabilities, `--network none`, and
   CPU/memory/PID limits. See `runtimes/docker/Dockerfile` for a baseline
   image (it is not automatically used by the engines).
2. **Filesystem isolation**: mount only the implementation directory read-only
   or copy it into a disposable working directory; never mount the repository
   root, SSH keys, or credentials.
3. **Network disabled** at the container/VM level, not just by environment
   variables.
4. **Windows-specific options**: run in a low-privileged account, use Job
   Objects for memory/process limits, Windows Sandbox or a VM for strong
   isolation; AppContainer/seccomp equivalents are not configured here.
5. **Resource limits** enforced outside the process (container `--memory`,
   `--cpus`, `--pids-limit`, ulimit) in addition to engine timeouts.
6. **Ephemeral environment**: discard the sandbox after each job; log only
   metadata, not secrets.

## Public playground and the `local` adapter

- The repository ships no public execution API. The static website only calls
  Piston/TIO over HTTPS, or an operator-provided `apiBase`.
- If you deploy a `local` adapter endpoint, it must run behind authentication
  and/or network controls (API keys, rate limits, origin checks), and execute
  code only inside containers/VMs with the isolation above. The documented
  contract is `POST <apiBase>/run` with `{lang, files, stdin}`; it is a
  starting point, not a secure service.
- Piston/TIO are third-party services with their own terms and limits. Do not
  send secrets or private code to them.
- Restrictive CSP in preview/embed environments may block adapter requests;
  configure `connect-src` for the origins you use.

## Reporting security issues

Do not open a public issue with exploit details. Contact the repository
maintainer privately (e.g., via GitHub security advisories for `eb30u/calc`)
and include reproduction steps, affected files, and impact. This is a
volunteer project with no bug bounty or SLA.
