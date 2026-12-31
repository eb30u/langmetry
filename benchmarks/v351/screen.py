"""Non-timing native-sandbox eligibility screen for implementations.

Copies manifest files into an isolated temporary directory (mirroring
engine.measure), resolves build/run commands through bench.pick_command,
runs one build (if declared), checks three single-shot CLI cases and probes
interactive line-by-line stdin latency protocol support.

Never records timing values from this screen; outputs only eligibility and
boolean protocol support flags.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _legacy():
    from benchmarks.v2.adapters import legacy
    return legacy()


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _clean_cmd(cmd, folder: Path):
    if not cmd:
        return None
    out = []
    for tok in cmd:
        s = str(tok)
        try:
            p = Path(s)
            if p.is_absolute() and p.is_relative_to(folder):
                s = p.relative_to(folder).as_posix()
        except ValueError:
            pass
        out.append(s)
    return out


def _clean_reason(text: str, folder: Path) -> str:
    s = str(text).replace(str(folder), "<SANDBOX>").replace(str(folder).replace("\\", "/"), "<SANDBOX>")
    s = " ".join(s.split())
    return s[:300]


def _persistent_probe(argv, cwd, env, timeout_s=6.0):
    """Send two lines interactively and verify two prompt line responses."""
    q: queue.Queue = queue.Queue()
    proc = None
    try:
        proc = subprocess.Popen(
            list(argv), cwd=str(cwd), env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

        def reader():
            try:
                for raw in proc.stdout:
                    q.put(raw.decode("utf-8", "replace").strip())
            except Exception:
                pass

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        deadline = time.monotonic() + timeout_s
        for line, expected in (("2+3*4\n", 14.0), ("3*3\n", 9.0)):
            proc.stdin.write(line.encode("utf-8"))
            proc.stdin.flush()
            rem = deadline - time.monotonic()
            if rem <= 0:
                return False
            try:
                got = q.get(timeout=rem)
            except queue.Empty:
                return False
            if got.startswith("Error:"):
                return False
            try:
                if abs(float(got.splitlines()[-1]) - expected) > 1e-9:
                    return False
            except ValueError:
                return False
        return True
    except (OSError, BrokenPipeError, ValueError):
        return False
    finally:
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except Exception:
                pass
            if proc.poll() is None:
                try:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    else:
                        proc.terminate()
                    proc.wait(timeout=3)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass


def screen_in_dir(folder: Path, meta: dict, timeout_s: float = 15.0) -> dict:
    lg = _legacy()
    policy = lg.load_policy()
    run_env = lg.build_env(policy, "run")[0]
    build_env = lg.build_env(policy, "build")[0]
    build_timeout = policy.get("timeouts", {}).get("build_seconds", 120)

    result = {
        "slug": meta.get("slug", folder.name),
        "eligible": False,
        "reason": "",
        "build_ok": None,
        "build_cmd": None,
        "run_cmd": None,
        "persistent_supported": False,
        "native_platform": platform.system(),
    }

    build_cmd = lg.pick_command(meta.get("build"), folder)
    if meta.get("build") and not build_cmd:
        result["build_ok"] = False
        result["reason"] = "build command unavailable in native sandbox"
        return result
    result["build_cmd"] = _clean_cmd(build_cmd, folder)

    if build_cmd:
        try:
            b = subprocess.run(
                list(build_cmd), cwd=str(folder), env=build_env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=build_timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            result["build_ok"] = False
            result["reason"] = "sandbox build timed out"
            return result
        except OSError as exc:
            result["build_ok"] = False
            result["reason"] = _clean_reason(f"sandbox build OSError: {exc}", folder)
            return result
        if b.returncode != 0:
            result["build_ok"] = False
            err = (b.stderr or b.stdout).decode("utf-8", "replace")
            result["reason"] = "sandbox build failed (rc={}): {}".format(
                b.returncode, _clean_reason(err[-240:], folder)
            )
            return result
        result["build_ok"] = True

    run_cmd = lg.pick_command(meta.get("run"), folder)
    if not run_cmd:
        first = (meta.get("run") or [["<none>"]])[0][0]
        extra = ""
        found = shutil.which(first)
        if found and "WindowsApps" in found and first == "python3":
            extra = " (python3 resolves only to WindowsApps stub; WSL interpreter required)"
        result["reason"] = "run command unavailable in native sandbox" + extra
        return result
    result["run_cmd"] = _clean_cmd(run_cmd, folder)

    def call(args, stdin_bytes=b""):
        r = subprocess.run(
            [*run_cmd, *args], cwd=str(folder), env=run_env,
            input=stdin_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout_s,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    try:
        rc, out, err = call(["2+3*4"])
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        ok_expr = False
        if rc == 0 and lines:
            try:
                ok_expr = abs(float(lines[-1]) - 14.0) <= 1e-9
            except ValueError:
                ok_expr = False
        if not ok_expr:
            result["reason"] = _clean_reason(f"CLI smoke '2+3*4' failed (rc={rc}, out={out[-80:]!r})", folder)
            return result
        rc, out, err = call(["1/0"])
        if not (rc == 1 and err.strip() == "Error: division by zero" and not out.strip()):
            result["reason"] = _clean_reason(f"CLI error channel check '1/0' failed (rc={rc}, err={err[-60:]!r})", folder)
            return result
        rc, out, err = call([""])
        if not (rc == 1 and err.strip() == "Error: syntax" and not out.strip()):
            result["reason"] = _clean_reason(f"CLI empty expr check failed (rc={rc}, err={err[-60:]!r})", folder)
            return result
    except subprocess.TimeoutExpired:
        result["reason"] = "CLI smoke check timed out"
        return result
    except OSError as exc:
        result["reason"] = _clean_reason(f"CLI smoke OSError: {exc}", folder)
        return result

    result["persistent_supported"] = _persistent_probe(run_cmd, folder, run_env)
    result["eligible"] = True
    result["reason"] = "native sandbox build/run and CLI protocol smoke passed" + (
        "" if result["persistent_supported"] else " (persistent line protocol unsupported)"
    )
    return result


def check_candidate(slug: str, repo_root: Path = ROOT, timeout_s: float = 15.0) -> dict:
    from benchmarks.v2 import adapters as a

    src_dir = Path(repo_root) / "implementations" / slug
    meta = json.loads((src_dir / "meta.json").read_text(encoding="utf-8-sig"))
    core = meta["source"]
    core_sha = _sha(src_dir / core)
    meta_sha = _sha(src_dir / "meta.json")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp) / slug
        folder.mkdir()
        inv = a.inventory(src_dir, meta, {})
        for name in inv:
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(a.safe_file(src_dir, name), dest)
        rec = screen_in_dir(folder, meta, timeout_s=timeout_s)
    rec.update({
        "slug": slug,
        "meta_sha256": meta_sha,
        "core_sha256": core_sha,
        "source_sha256": core_sha,
        "compiler_meta": meta.get("compiler") or {},
        "toolchain_meta": meta.get("toolchain") or [],
    })
    return rec


def main():
    slugs = sorted(p.name for p in (ROOT / "implementations").iterdir() if (p / "meta.json").is_file())
    if len(sys.argv) > 1 and sys.argv[1] not in ("--all", "--resume"):
        slugs = sys.argv[1:]
    out_path = ROOT / "work" / "v351" / "screen_results.json"
    existing = {}
    resume_mode = len(sys.argv) > 1 and sys.argv[1] == "--resume"
    if out_path.is_file() and len(sys.argv) > 1 and sys.argv[1] in ("--all", "--resume"):
        existing = json.loads(out_path.read_text(encoding="utf-8"))
    if resume_mode:
        slugs = [s for s in slugs if s not in existing]
        print(f"resume: skipping {len(existing)} already screened, {len(slugs)} remaining", flush=True)
    for i, slug in enumerate(slugs, 1):
        try:
            rec = check_candidate(slug)
        except Exception as exc:
            rec = {"slug": slug, "eligible": False, "reason": f"screen exception: {type(exc).__name__}",
                   "build_ok": None, "build_cmd": None, "run_cmd": None, "persistent_supported": False,
                   "native_platform": platform.system()}
        existing[rec["slug"]] = rec
        print(f"[{i}/{len(slugs)}] {slug:16s} eligible={rec['eligible']} persist={rec['persistent_supported']} {rec['reason'][:120]}", flush=True)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_suffix(".tmp.json")
        tmp.write_text(json.dumps(existing, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(out_path)
    print("SCREEN_DONE", flush=True)


if __name__ == "__main__":
    main()
