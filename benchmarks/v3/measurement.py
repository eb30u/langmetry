"""V3.4 measurement passes. Only the replay samples the process tree."""

import time

from ..v2 import adapters as a


class Timing(a.Process):
    observe = False


def partition(root):
    groups = {"root": [root], "console": [], "children": []}
    for child in root.children(recursive=True):
        key = "console" if child.name().lower() == "conhost.exe" else "children"
        groups[key].append(child)

    def totals(procs):
        memory = [p.memory_info() for p in procs]
        cpu = [p.cpu_times() for p in procs]
        return dict(
            rss=sum(m.rss for m in memory),
            private=a.optional(lambda: sum(m.private for m in memory)),
            user_ms=1000 * sum(c.user for c in cpu),
            system_ms=1000 * sum(c.system for c in cpu),
        )

    parts = {k: totals(v) for k, v in groups.items()}
    tree = {
        k: sum(p[k] for p in parts.values()) if parts["root"][k] is not None else None
        for k in parts["root"]
    }
    return dict(tree, parts=parts)


class Replay(a.Process):
    interval = 10

    def __init__(self, *args, **kwargs):
        self.cpu_start = time.process_time_ns()
        super().__init__(*args, **kwargs)

    def poll(self):
        step = self.interval * 1_000_000
        deadline = time.perf_counter_ns()
        while not self.stop.is_set():
            start = time.perf_counter_ns()
            point = a.optional(lambda: partition(self.root))
            now = time.perf_counter_ns()
            if point and not self.stop.is_set():
                point.update(ms=(now - self.start) / 1e6, scan_ms=(now - start) / 1e6)
                self.trace.append(point)
            deadline += ((now - deadline) // step + 1) * step
            time.sleep(max(0, deadline - now) / 1e9)

    def finish(self, data=b""):
        result = super().finish(data)
        result["observer_cpu_ms"] = (time.process_time_ns() - self.cpu_start) / 1e6
        result["observer_rss"] = a.optional(
            lambda: a.legacy().psutil.Process().memory_info().rss
        )
        return result


def sampler(ms):
    class Resource(Replay):
        interval = ms

    return Resource


RESOURCE_KEYS = {
    "idle_rss",
    "peak_rss",
    "average_rss",
    "private_peak",
    "user_ms",
    "system_ms",
    "growth_bytes",
    "growth_per_expression",
}


def platform_adapter(host, recipe):
    from ..v2.archive import require

    system = host.get("system")
    release = str(host.get("release", "")).lower()
    mode = recipe.get("environment", "unknown")
    require(mode in ("native", "vm", "unknown"), "invalid environment")
    if system == "Linux" and ("microsoft" in release or "wsl" in release):
        require(mode == "unknown", "WSL cannot attest native or VM")
        return "wsl2" if "wsl2" in release else "wsl-unknown"
    return (system.lower() if system in ("Linux", "Windows") else "other") + "-" + mode


def settings(host, recipe):
    import re
    from ..v2.archive import require

    interval = recipe.get("resource_interval_ms", 20)
    ref = recipe.get("calibration_ref")
    require(type(interval) is int and interval in (10, 20, 50, 100), "invalid interval")
    require(ref is None or re.fullmatch("[a-f0-9]{64}", ref), "invalid calibration")
    return dict(
        adapter=platform_adapter(host, recipe), interval=interval, calibration_ref=ref
    )


def groups(row):
    calls = dict(row["runs"])
    if "series" in row:
        calls["persistent"] = [row["series"]["call"]]
    return calls


def overlay(row):
    return {
        **{k: v for k, v in row.items() if k not in ("series", "persistent_reason")},
        **row["resource"],
    }


def metrics(row, cfg):
    from ..v2 import engine

    values = engine.metrics(row, cfg)
    if not row["error"] and "resource" in row:
        replay = engine.metrics(overlay(row), cfg)
        for key in RESOURCE_KEYS:
            values[key] = replay[key]
    return values


def validate(plan, key, row):
    from ..v2 import archive as ar, engine
    import math

    replay = row["resource"]
    ar.require(
        set(replay) <= {"runs", "series", "persistent_reason", "observations"}
        and "runs" in replay
        and "observations" in replay,
        "invalid resource pass",
    )
    ar.validate(plan, key, overlay(row))
    prof = row.get("profile_pass")
    if prof is not None:
        ar.require(
            plan["config"]["counters"] and "L7" in replay["runs"], "unexpected profile"
        )
        for call in [prof["call"]] + ([prof["hardware"]] if "hardware" in prof else []):
            ar.validate_call(dict(call, trace=[]), plan["config"]["size"])
            ar.require(
                engine.valid_call(call)
                and call["output_sha256"] == replay["runs"]["L7"][0]["output_sha256"],
                "profile mismatch",
            )
    one, two = groups(row), groups(replay)
    ar.require(
        one.keys() == two.keys()
        and not row.get("series", {}).get("idle")
        and "counters" not in row,
        "unpaired passes",
    )
    for name, calls in one.items():
        for perf, resource in zip(calls, two[name], strict=True):
            ar.require(
                not perf["trace"]
                and perf["output_sha256"] == resource["output_sha256"]
                and engine.valid_call(perf) == engine.valid_call(resource),
                "replay mismatch",
            )
            rss = resource["observer_rss"]
            ar.require(
                rss is None or type(rss) is int and rss >= 0, "invalid observer RSS"
            )
            cpu = resource["observer_cpu_ms"]
            ar.require(
                type(cpu) in (float, int) and math.isfinite(cpu) and cpu >= 0,
                "invalid observer",
            )
            for point in resource["trace"]:
                ar.require(
                    ar.number(point["scan_ms"])
                    and 0 <= point["scan_ms"] <= point["ms"],
                    "invalid scan time",
                )
                parts = point["parts"]
                ar.require(
                    set(parts) == {"root", "children", "console"}, "invalid components"
                )
                for field in ("rss", "private", "user_ms", "system_ms"):
                    vals = [p[field] for p in parts.values()]
                    if field == "private" and point[field] is None:
                        ar.require(vals[0] is None, "unexpected private memory")
                        continue
                    ar.require(
                        all(
                            type(v) in (float, int) and math.isfinite(v) and v >= 0
                            for v in vals
                        )
                        and sum(vals) == point[field],
                        "component mismatch",
                    )


class Profile(Replay):
    """Diagnostic root snapshots only. Scheduling transitions are lower bounds."""

    def poll(self):
        def read():
            p = self.root
            mem = p.memory_info()
            return dict(
                switches=sum(p.num_ctx_switches()),
                cpu=a.optional(p.cpu_num) if hasattr(p, "cpu_num") else None,
                faults=getattr(mem, "num_page_faults", None),
                ms=(time.perf_counter_ns() - self.start) / 1e6,
            )

        while not self.stop.is_set():
            point = a.optional(read)
            if point:
                self.trace.append(point)
            self.stop.wait(0.02)


def profile(runtime, suite):
    from ..v2 import engine

    runtime.process = Profile
    data = suite.payload()
    call = engine.verify(runtime.call(data=data, count=suite.count), suite)
    runtime.process = Timing
    hardware = a.optional(lambda: runtime.counters(data, suite.count))
    result = dict(call=call)
    if hardware:
        raw, counts = hardware
        result.update(hardware=engine.verify(raw, suite), counts=counts)
    return result
