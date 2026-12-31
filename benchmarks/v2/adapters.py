"""Trusted local CLI adapter. Only run() in the CLI selects these defaults."""

import hashlib
import json
import os
import platform
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .workloads import ROOT


def optional(fn):
    try:
        return fn()
    except Exception:
        return None


def legacy():
    from benchmarks.runner import bench

    return bench


def host():
    b = legacy()
    p = b.psutil
    h = b.hardware_info()
    fields = "platform os_version architecture cpu_model cpu_count cpu_count_physical total_ram_bytes available_ram_bytes cpu_freq_current_mhz python_version psutil_version perf_counter_resolution_ns"
    data = {k: h.get(k) for k in fields.split()}
    data.update(
        affinity=optional(lambda: p.Process().cpu_affinity()),
        host_fingerprint=hashlib.sha256(platform.node().encode()).hexdigest(),
        virtualization=(
            optional(
                lambda: subprocess.check_output(
                    ["systemd-detect-virt"], timeout=3, text=True
                ).strip()
            )
            if platform.system() == "Linux"
            else None
        ),
        power_plan=(
            optional(
                lambda: subprocess.check_output(
                    ["powercfg", "/getactivescheme"],
                    timeout=3,
                    text=True,
                    errors="replace",
                ).strip()
            )
            if os.name == "nt"
            else optional(
                lambda: (
                    Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
                    .read_text()
                    .strip()
                )
            )
        ),
        commit=b.read_git_commit(ROOT),
    )
    return data


def snapshot():
    p = legacy().psutil
    return dict(
        utc=time.time(),
        load=optional(lambda: p.cpu_percent(interval=0.2)),
        mhz=optional(lambda: p.cpu_freq().current or None),
        available=optional(lambda: p.virtual_memory().available),
        temperature_c=optional(
            lambda: max(
                s.current
                for key, rows in p.sensors_temperatures().items()
                if key in ("coretemp", "k10temp", "cpu_thermal")
                for s in rows
            )
        ),
    )


def sample(root):
    if not root:
        return None

    def read():
        processes = [root, *root.children(recursive=True)]
        mem = [proc.memory_info() for proc in processes]
        cpu = [proc.cpu_times() for proc in processes]
        return dict(
            rss=sum(m.rss for m in mem),
            private=optional(lambda: sum(m.private for m in mem)),
            user_ms=sum(t.user for t in cpu) * 1000,
            system_ms=sum(t.system for t in cpu) * 1000,
        )

    return optional(read)


class Process:
    """Bounded asynchronous pipes and a watchdog, scoped to one child."""

    observe = True

    def __init__(self, argv, cwd, env, timeout, limit, interactive=False):
        self.limit = limit
        self.interactive = interactive
        self.lines = queue.Queue(maxsize=128)
        self.out = bytearray()
        self.err = bytearray()
        self.trace = []
        self.stop = threading.Event()
        self.failure = None
        self.start = time.perf_counter_ns()
        self.proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.root = (
            optional(lambda: legacy().psutil.Process(self.proc.pid))
            if self.observe
            else None
        )
        self.timer = threading.Timer(timeout, self.abort, ("timeout",))
        self.timer.daemon = True
        self.timer.start()
        self.readers = [
            self.thread(self.drain, self.proc.stdout, self.out, interactive),
            self.thread(self.drain, self.proc.stderr, self.err, False),
        ]
        self.monitor = self.thread(self.poll) if self.observe else None

    def thread(self, fn, *args):
        t = threading.Thread(target=fn, args=args, daemon=True)
        t.start()
        return t

    def abort(self, reason):
        self.failure = self.failure or reason
        if self.proc.poll() is None:
            legacy()._kill_tree(self.proc, self.root)
        if self.interactive:
            optional(lambda: self.lines.put_nowait(None))

    def drain(self, pipe, buf, lines):
        try:
            while True:
                part = pipe.readline(4097) if lines else pipe.read1(65536)
                if not part:
                    break
                if len(buf) + len(part) > self.limit or (lines and len(part) > 4096):
                    self.abort("output cap")
                    break
                buf.extend(part)
                if lines:
                    self.lines.put_nowait(part)
        except (OSError, ValueError, queue.Full):
            self.abort("pipe failure")
        finally:
            if lines:
                optional(lambda: self.lines.put_nowait(None))

    def poll(self):
        while not self.stop.is_set():
            point = sample(self.root)
            if point:
                point["ms"] = (time.perf_counter_ns() - self.start) / 1e6
                self.trace.append(point)
            self.stop.wait(0.01)

    def request(self, data, timeout):
        start = time.perf_counter_ns()
        self.proc.stdin.write(data)
        self.proc.stdin.flush()
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("no flushed line") from None
        elapsed = (time.perf_counter_ns() - start) / 1e6
        if not line or not line.endswith(b"\n"):
            raise OSError(self.failure or "missing response")
        return line, elapsed

    def finish(self, data=b""):
        try:
            if data:
                self.proc.stdin.write(data)
            self.proc.stdin.close()
        except OSError:
            self.abort("stdin closed")
        code = self.proc.wait()
        self.timer.cancel()
        self.stop.set()
        for reader in self.readers:
            reader.join(2)
            if reader.is_alive():
                self.abort("pipe remained open")
        elapsed = (time.perf_counter_ns() - self.start) / 1e6
        if self.monitor:
            self.monitor.join(1)
        if self.monitor and self.monitor.is_alive():
            self.abort("unfinished monitor")
        incomplete = any(t.is_alive() for t in self.readers)
        out = b"" if incomplete else bytes(self.out)
        err = b"" if incomplete else bytes(self.err)
        return dict(
            ms=elapsed,
            code=code,
            reason=self.failure,
            trace=[t for t in self.trace if t["ms"] <= elapsed],
            stderr=err.decode(errors="replace")[:1024],
            stdout=out.decode(errors="replace"),
            output_sha256=hashlib.sha256(out).hexdigest(),
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.timer.cancel()
        self.stop.set()
        if self.proc.poll() is None:
            self.abort("interrupted")
            optional(lambda: self.proc.wait(timeout=2))
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if not any(t.is_alive() for t in self.readers):
                optional(stream.close)


def safe_file(root, name):
    target = (root / name).resolve()
    if (
        Path(name).is_absolute()
        or not target.is_relative_to(root.resolve())
        or not target.is_file()
    ):
        raise ValueError(f"invalid local file {name}")
    return target


GROUPS = {
    "native": "ada c c3 cobol cpp crystal d dart fortran freebasic go haskell nim odin pascal pony rust v zig",
    "jit": "javascript julia java kotlin scala csharp fsharp vbnet",
    "vm": "erlang elixir groovy neko wren",
    "transpiled": "civet coffeescript elm fennel gleam haxe imba livescript purescript rescript typescript",
    "interpreted": "autohotkey autoit awk clojure hy j janet jscript lua perl php powershell prolog python r ruby squirrel tcl vbscript",
    "esoteric": "",
}


def classify(slug, kind, profile):
    if kind == "esolang":
        return "esoteric"
    return profile.get(
        "group", next((k for k, v in GROUPS.items() if slug in v.split()), "unknown")
    )


def inventory(root, meta, profile):
    rows = {}
    for name in dict.fromkeys(
        [meta["source"], *meta.get("source_files", []), *profile.get("roles", {})]
    ):
        path = safe_file(root, name)
        role = profile.get("roles", {}).get(name)
        if not role:
            if name == meta["source"] or name in ("src/Main.js", "src/calc_ffi.mjs"):
                role = "core"
            elif name == "fennel.lua":
                role = "compiler"
            else:
                role = "support"
        if role not in ("core", "compiler", "dependency", "generated", "support"):
            raise ValueError("unknown source role")
        data = path.read_bytes()
        lines = [
            s.strip()
            for s in data.decode("utf-8-sig", errors="replace").splitlines()
            if s.strip()
        ]
        rows[name] = dict(
            role=role,
            bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            nonblank=len(lines),
        )
    return rows


def cloc(folder, files):
    """Require one recognized record per core file. Never scan the directory."""
    executable = shutil.which("cloc")
    if not executable:
        return None
    env = legacy().build_env(legacy().load_policy(), "run")[0]
    argv = [
        executable,
        "--json",
        "--by-file",
        "--skip-uniqueness",
        *[str(folder / k) for k in files],
    ]
    with Process(argv, folder, env, 20, 1048576) as proc:
        result = proc.finish()
    if result["code"] or result["reason"]:
        return None
    report = json.loads(result["stdout"])
    total = report["SUM"]
    if total["nFiles"] != len(files):
        return None
    return total["code"], total["comment"], report["header"]["cloc_version"]


class CLI:
    @staticmethod
    def process(*args, **kwargs):
        return Process(*args, **kwargs)

    def __init__(self, folder, meta, policy, c):
        self.folder = folder
        self.meta = meta
        self.limit = policy["max_output_bytes"]
        self.timeout = c["timeout"]
        self.build_timeout = policy["timeouts"]["build_seconds"]
        self.env = legacy().build_env(policy, "run")[0]
        self.builder = legacy().build_env(policy, "build")[0]
        self.build = legacy().pick_command(meta.get("build"), folder)
        self.argv = None
        if meta.get("build") and not self.build:
            raise OSError("compiler unavailable")

    def prepare(self, record):
        if self.build:
            record["build_command"] = self.build
            record["build_arguments"] = self.build[1:]
            for phase in ("clean", "incremental"):
                with self.process(
                    self.build,
                    self.folder,
                    self.builder,
                    self.build_timeout,
                    self.limit,
                ) as proc:
                    result = proc.finish()
                result.pop("stdout")
                record["builds"][phase] = result
                if result["reason"] or result["code"]:
                    raise OSError(f"{phase} build failed")
        self.argv = legacy().pick_command(self.meta["run"], self.folder)
        if not self.argv:
            raise OSError("runtime unavailable")
        record["command"] = self.argv
        tools = legacy().collect_version_executables(self.meta, self.argv, self.build)
        record["versions"] = legacy().probe_runtime_versions(
            tools, self.folder, self.builder
        )[0]
        path = Path(self.argv[0])
        if (
            self.build
            and path.is_absolute()
            and path.is_relative_to(self.folder)
            and path.is_file()
        ):
            record["executable_bytes"] = path.stat().st_size

    def counters(self, data, count):
        """One separate perf pass. Reject multiplexed and scaled counts."""
        perf = shutil.which("perf") if platform.system() == "Linux" else None
        if not perf:
            return None
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "counters.csv"
            argv = [
                perf,
                "stat",
                "--no-scale",
                "-x",
                ";",
                "-o",
                str(path),
                "-e",
                "cycles,instructions",
                "--",
                *self.argv,
            ]
            with self.process(
                argv,
                self.folder,
                {**self.env, "LC_ALL": "C"},
                self.timeout,
                max(self.limit, count * 64),
            ) as proc:
                result = proc.finish(data)
            if (
                result["reason"]
                or result["code"] != 0
                or path.is_symlink()
                or not path.is_file()
                or not 0 < path.stat().st_size <= 65536
            ):
                return None
            return result, parse_perf(path.read_text(encoding="utf8"))

    def call(self, args=(), data=b"", count=1):
        with self.process(
            [*self.argv, *args],
            self.folder,
            self.env,
            self.timeout,
            max(self.limit, count * 64),
        ) as proc:
            return proc.finish(data)

    def persistent(self, n):
        times = []
        with self.process(
            self.argv, self.folder, self.env, self.timeout, self.limit, True
        ) as proc:
            for i in range(n):
                _, ms = proc.request(b"2+3*4\n", min(2, self.timeout))
                times.append(ms if i else (time.perf_counter_ns() - proc.start) / 1e6)
                if i == 0:
                    idle = sample(proc.root) if proc.observe else None
            result = proc.finish()
        return times, idle, result


def parse_perf(text):
    counts = {}
    for line in text.splitlines():
        fields = line.split(";")
        if len(fields) >= 5 and fields[2] in ("cycles", "instructions"):
            value, _, name, _, coverage = fields[:5]
            if not value.isdigit() or float(coverage) != 100 or name in counts:
                return {}
            counts[name] = int(value)
    return counts if len(counts) == 2 else {}
