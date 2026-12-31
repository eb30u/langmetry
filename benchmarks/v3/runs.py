"""Private plans. Imported evidence is never treated as a command."""

import hashlib
import json
import os
import re
import stat
import uuid
import time
from importlib.metadata import version
from pathlib import Path

from benchmarks.v2 import adapters, engine
from benchmarks.v2 import archive as ar
from benchmarks.v2.workloads import ROOT, config, suites

from . import measurement
from . import LEGACY, PROTOCOL, VERSION
from .science import (
    CASES,
    calibration,
    numerical_pass,
    numeric_hash,
    thermal_counter,
    throttle,
)

PRIVATE = ROOT / "benchmarks" / "archive-v3"
LOCK = Path(__file__).with_name("requirements.lock")
THERMAL = Path("/sys/devices/system/cpu")
KINDS = {"idiomatic", "reference", "optimized", "experimental"}
VERSION_RE = r"(?<![\d.])\d+(?:\.\d+){1,4}(?![\d.])"


def read_json(path):
    return ar.unique_json(path.read_text(encoding="utf-8-sig"))


def tool_version(value):
    if (
        not isinstance(value, str)
        or len(value) > 256
        or any(c in value for c in "/\\@:\n\r")
    ):
        return None
    # Some Java distributions use a fourth component. Never accept
    # bare four-component values, which can be network identifiers.
    jversion = r"([0-9]+(?:[.][0-9]+){3})"
    java = re.fullmatch("javac " + jversion, value) or re.fullmatch(
        r'(?:openjdk|java) version "'
        + jversion
        + r'"(?: [0-9]{4}-[0-9]{2}-[0-9]{2}(?: LTS)?)?',
        value,
    )
    if java:
        return java[1]
    hits = re.findall(VERSION_RE, value)
    if len(hits) != 1 or len(hits[0].split(".")) > 3:
        return None
    # Reject unrecognized diagnostic strings and arbitrary dotted substrings.
    prefix = value[: value.index(hits[0])].strip(' "').lower()
    if prefix not in {
        "",
        "v",
        "python",
        "pypy",
        "node",
        "bun",
        "deno",
        "javac",
        "openjdk version",
        "java version",
        "clang version",
        "rustc",
        "gcc",
        "g++",
        "go version go",
        "the glorious glasgow haskell compilation system, version",
    }:
        if not re.fullmatch(r"(?:gcc|g\+\+) \([\w .-]+\)", prefix):
            return None
    return hits[0]


def pins():
    expected = locked_dependencies()
    ar.require(
        all(version(k) == v for k, v in expected.items()),
        "dependency version differs from requirements.lock",
    )
    return expected


def locked_dependencies():
    result = {}
    for line in LOCK.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, sep, pin = line.partition("==")
        ar.require(
            sep and name not in result and re.fullmatch(VERSION_RE, pin),
            "invalid dependency lock",
        )
        result[name] = pin
    ar.require(result, "empty dependency lock")
    return result


def image_manifest(recipe):
    """Check an optional local OCI/Docker image manifest, without pulling layers."""
    if "oci_manifest" not in recipe:
        return None
    path = Path(recipe["oci_manifest"])
    ar.require(path.stat().st_size <= 4 * 1024**2, "oversized image manifest")
    raw = path.read_bytes()
    ar.require(
        "sha256:" + hashlib.sha256(raw).hexdigest() == recipe["oci_digest"],
        "image manifest hash mismatch",
    )
    doc = json.loads(raw)
    ar.require(
        doc["schemaVersion"] == 2 and isinstance(doc["layers"], list),
        "not an image manifest",
    )
    for d in [doc["config"], *doc["layers"]]:
        ar.require(
            re.fullmatch("sha256:[0-9a-f]{64}", d["digest"])
            and type(d["size"]) is int
            and d["size"] >= 0,
            "invalid image descriptor",
        )
    return doc


def prepare(recipe, host):
    """Resolve a trusted local recipe, hashing every input before launching anything."""
    cfg = config(**recipe["config"])
    ar.require(
        cfg["levels"] and all(i in range(1, 9) for i in cfg["levels"]),
        "unknown protocol",
    )
    registry = {
        v["slug"]: v["classification"]
        for v in read_json(ROOT / "registry/languages.json")["languages"]
    }
    jobs = {}
    for v in recipe["matrix"]:
        key = ar.slug(v["id"])
        slug = ar.slug(v["language"])
        ar.require(key not in jobs and v["kind"] in KINDS, "invalid variant")
        folder = ROOT / "implementations" / slug
        ar.require(
            folder.resolve().parent == (ROOT / "implementations").resolve(),
            "external directory",
        )
        meta = read_json(folder / "meta.json")
        ar.require(meta["slug"] == slug, "wrong source")
        for field in ("build", "run"):
            if field in v:
                argv = v[field]
                ar.require(
                    isinstance(argv, list) and all(isinstance(x, str) for x in argv),
                    "argv required",
                )
                meta[field] = [argv] if argv else None
        ar.require(meta["run"], "missing run command")
        profile = v.get("profile", {})
        tools = [v[k] for k in ("compiler", "runtime") if v.get(k)]
        for role, field in (("compiler", "build"), ("runtime", "run")):
            if v.get(role):
                ar.require(
                    meta.get(field)
                    and all(
                        cmd[0] == v[role]
                        for cmd in adapters.legacy()._alts(meta[field])
                    ),
                    "tool label does not match selected command",
                )
        if tools:
            meta["toolchain"] = tools
        for k, t in v.get("pins", {}).items():
            ar.require(k in tools and re.fullmatch(VERSION_RE, t), "invalid tool pin")
        jobs[key] = dict(
            meta=meta,
            profile=profile,
            build=bool(meta.get("build")),
            classification=registry.get(slug, "unregistered"),
            files=adapters.inventory(folder, meta, profile),
            variant=v,
        )
    ar.require(bool(jobs), "empty matrix")
    image = recipe.get("oci_digest")
    ar.require(
        image is None or re.fullmatch("sha256:[a-f0-9]{64}", image),
        "invalid OCI digest",
    )
    return dict(
        schema=PROTOCOL,
        measurement=measurement.settings(host, recipe),
        engine=VERSION,
        origin="measured",
        recipe=recipe,
        inputs=jobs,
        order=list(jobs),
        host=host,
        policy=read_json(ROOT / "runtimes/policy.json"),
        config=cfg,
        dependencies=pins(),
        image_manifest=image_manifest(recipe),
        workloads=[s.manifest() for s in suites(cfg)],
        numeric_hash=numeric_hash(),
    )


def differences(old, new):
    changed = [
        k
        for k in (
            "schema",
            "engine",
            "order",
            "inputs",
            "config",
            "policy",
            "workloads",
            "numeric_hash",
            "dependencies",
            "recipe",
            "image_manifest",
            "sandbox",
        )
        if old.get(k) != new.get(k)
    ]
    for k in sorted(set(old["host"]) | set(new["host"])):
        if old["host"].get(k) != new["host"].get(k):
            changed.append("host." + k)
    return changed


def platform_host():
    h = adapters.host()
    from platform import release, system

    h.update(system=system(), release=release())
    return h


def next_poll(deadline, now, period=10_000_000):
    """First future grid point. Skip missed periods without catch-up bursts."""
    return deadline + max(1, (now - deadline) // period + 1) * period


class GridProcess(adapters.Process):
    """V3.3 samples on absolute deadlines. Finish joins after capturing elapsed."""

    def poll(self):
        deadline = time.perf_counter_ns()
        while not self.stop.is_set():
            point = adapters.sample(self.root)
            now = time.perf_counter_ns()
            if point:
                point["ms"] = (now - self.start) / 1e6
                self.trace.append(point)
            deadline = next_poll(deadline, now)
            if not self.stop.is_set():
                time.sleep(max(0, deadline - time.perf_counter_ns()) / 1e9)


class LocalSandbox:
    """Trusted working-tree isolation only. A VM backend can replace factory()."""

    name = "temporary-directory"

    def factory(self, variant):
        class Runtime(adapters.CLI):
            process = measurement.Timing

            def prepare(self, row):
                declared = variant.get("pins", {})
                if declared:
                    observed, _ = adapters.legacy().probe_runtime_versions(
                        list(declared), self.folder, self.builder
                    )
                    ar.require(
                        all(
                            tool_version(observed.get(k)) == v
                            for k, v in declared.items()
                        ),
                        "tool pin mismatch before build",
                    )
                super().prepare(row)
                for tool, pin in variant.get("pins", {}).items():
                    if tool_version(row["versions"].get(tool)) != pin:
                        raise ValueError("tool pin mismatch")

        return Runtime


def collect(job, plan, sandbox):
    meta = job["meta"]
    before = thermal_counter(THERMAL)
    cal = calibration()
    # Add the diagnostics only after the entire timed suite, before temp cleanup.
    factory = sandbox.factory(job["variant"])

    endpoints = []
    cfg = dict(plan["config"], counters=False)

    def diagnostics(runtime, record):
        endpoints.append(adapters.snapshot())
        replay = record["resource"] = dict(runs={}, observations=[adapters.snapshot()])
        runtime.process = measurement.sampler(plan["measurement"]["interval"])
        count = len(record["runs"]["warm"])
        engine.collect(
            runtime,
            replay,
            dict(cfg, samples=count, maximum=count),
            suites(cfg),
            prepare=False,
        )
        replay["observations"].append(adapters.snapshot())
        runtime.process = measurement.Timing
        if plan["config"]["counters"] and "L7" in replay["runs"]:
            task = next(s for s in suites(cfg) if s.name == "L7")
            record["profile_pass"] = adapters.optional(
                lambda: measurement.profile(runtime, task)
            )
            runtime.process = measurement.Timing
        record["numeric"] = adapters.optional(lambda: numerical_pass(runtime))

    row = engine.measure(
        ROOT / "implementations" / meta["slug"],
        meta,
        job["classification"],
        job["profile"],
        plan["policy"],
        cfg,
        suites(cfg),
        runtime=factory,
        after_collect=diagnostics,
        lexer=adapters.cloc,
    )
    if endpoints:
        row["observations"][-1] = endpoints[0]
    row.update(
        variant_id=job["variant"]["id"],
        calibration=cal,
        throttled=throttle(before, thermal_counter(THERMAL)),
        sandbox=sandbox.name,
    )
    return row


def validate_plan(p):
    c = p["config"]
    ar.require(
        type(c["levels"]) is list
        and all(type(i) is int and 1 <= i <= 8 for i in c["levels"])
        and type(c["size"]) is int
        and type(c["precision"]) in (float, int),
        "noncanonical configuration",
    )
    ar.require(
        p["order"] and len(p["order"]) <= 100000 and p["inputs"], "invalid run size"
    )
    if p["schema"] not in (PROTOCOL, LEGACY):
        ar.validate_plan(p)
        return
    ar.require(
        p["engine"]
        in ((VERSION, "3.3.0", "3.1.0") if p["schema"] == PROTOCOL else ("3.0.0",))
        and p["origin"] in {"measured", "synthetic"},
        "unsupported version",
    )
    ar.require(
        p["config"] == config(**p["config"])
        and all(type(i) is int and 1 <= i <= 8 for i in p["config"]["levels"]),
        "configuration",
    )
    ar.require(
        sorted(p["order"]) == sorted(p["inputs"]) and p["inputs"], "matrix mismatch"
    )
    ar.require(
        p["workloads"] == [s.manifest() for s in suites(p["config"])]
        and p["numeric_hash"]
        == (numeric_hash() if p["schema"] == PROTOCOL else ar.digest(CASES)),
        "workload mismatch",
    )
    if p["schema"] == PROTOCOL:
        recipe = p["recipe"]
        if p["engine"] == VERSION:
            ar.require(
                p["measurement"] == measurement.settings(p["host"], recipe),
                "detached settings",
            )
        ar.require(
            config(**recipe["config"]) == c
            and recipe["matrix"] == [p["inputs"][k]["variant"] for k in p["order"]],
            "detached matrix",
        )
    for key, j in p["inputs"].items():
        ar.slug(key)
        ar.require(
            j["variant"]["kind"] in KINDS
            and ar.slug(j["variant"]["language"]) == j["meta"]["slug"]
            and key == j["variant"]["id"],
            "bad matrix",
        )
        if p["schema"] == PROTOCOL:
            v = j["variant"]
            ar.require(
                j["profile"] == v.get("profile", {})
                and j["build"] == bool(j["meta"].get("build")),
                "profile mismatch",
            )
            for field in ("build", "run"):
                if field in v:
                    ar.require(
                        j["meta"].get(field) == ([v[field]] if v[field] else None),
                        "command mismatch",
                    )
    ar.dump(p)


def validate_record(p, key, row):
    if p["schema"] in (PROTOCOL, LEGACY):
        job = p["inputs"][key]
        key = job["meta"]["slug"]
        if not row["error"] and p["schema"] == PROTOCOL:
            ar.require(
                row["variant_id"] == job["variant"]["id"]
                and row["sandbox"] == p["sandbox"],
                "variant or sandbox mismatch",
            )
            v = job["variant"]
            for role, field, actual in (
                ("runtime", "run", "command"),
                ("compiler", "build", "build_command"),
            ):
                if field == "build" and not job["build"]:
                    ar.require(not v.get(role), "unbound compiler")
                    continue
                argv = row[actual]
                commands = job["meta"][field]
                options = commands if isinstance(commands[0], list) else [commands]

                def matches(cmd):
                    token = cmd[0].replace("\\", "/")
                    selected = argv[0].replace("\\", "/")
                    return cmd[1:] == argv[1:] and (
                        selected == token
                        or (token.startswith("./") or token.endswith(".exe"))
                        and selected.endswith("/" + token.removeprefix("./"))
                    )

                ar.require(
                    any(matches(cmd) for cmd in options)
                    and (not v.get(role) or v[role] == argv[0]),
                    "unbound executable",
                )
            if job["build"]:
                ar.require(
                    row["build_command"][1:] == row["build_arguments"], "unbound flags"
                )
            for name, pin in v.get("pins", {}).items():
                ar.require(
                    pin
                    and name in (v.get("runtime"), v.get("compiler"))
                    and tool_version(row["versions"].get(name)) == pin,
                    "unbound pin",
                )
        p = {**p, "inputs": {key: job}}
    ar.validate(p, key, row)
    if p["engine"] == VERSION:
        if not row["error"]:
            measurement.validate(p, key, row)
    else:
        ar.require("resource" not in row, "unexpected replay")


def bounded(path, limit=128 * 1024 * 1024, *, envelope=True):
    before = path.lstat()
    ar.require(
        stat.S_ISREG(before.st_mode) and before.st_size <= limit,
        "unsafe or oversized checkpoint",
    )
    with os.fdopen(
        os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NONBLOCK", 0),
        ),
        "rb",
    ) as f:
        actual = os.fstat(f.fileno())
        ar.require(
            os.path.samestat(before, actual)
            and stat.S_ISREG(actual.st_mode)
            and actual.st_size <= limit,
            "changed checkpoint",
        )
        data = f.read(min(actual.st_size, limit) + 1)
        ar.require(len(data) == actual.st_size, "checkpoint changed during read")
    return ar.decode(data) if envelope else ar.unique_json(data.decode("utf-8-sig"))


def check_folder(folder):
    for path in (folder, folder / "records", folder / ".writer"):
        ar.require(
            not path.is_symlink() and not path.is_junction(), "linked archive path"
        )


def frames(folder):
    check_folder(folder)
    plan = bounded(folder / "plan.json")
    validate_plan(plan)
    token = ar.digest(plan)
    for key in plan["order"]:
        record = bounded(folder / "records" / (ar.slug(key) + ".json"))
        ar.require(record["plan"] == token, "foreign checkpoint")
        validate_record(plan, key, record["record"])
        yield plan, key, record["record"], record["finished"], token


def inspect_v1(path):
    d = bounded(path, envelope=False)
    ar.require(
        d["schema_version"] == "1.0.0" and isinstance(d["languages"], dict),
        "wrong legacy schema",
    )
    return {
        "schema": "1.0.0",
        "count": len(d["languages"]),
        "sha256": ar.digest(d),
        "comparable": False,
    }


def execute(
    recipe, resume=None, reproduce=None, allow_platform_change=False, sandbox=None
):
    ar.require(
        not (resume and reproduce), "resume and reproduction are separate operations"
    )
    sandbox = sandbox or LocalSandbox()
    current = prepare(recipe, platform_host())
    current["sandbox"] = sandbox.name
    parent = None
    if reproduce:
        parent = bounded(PRIVATE / ar.slug(reproduce) / "plan.json")
        validate_plan(parent)
        ar.require(
            parent["id"] == reproduce and parent["origin"] == "measured",
            "invalid parent",
        )
        diff = differences(parent, current)
        fields = {
            "architecture",
            "cpu_model",
            "cpu_count",
            "cpu_count_physical",
            "total_ram_bytes",
            "system",
            "os_version",
            "release",
        }
        print(
            ar.dump(
                {
                    "differences": diff,
                    "platform": {
                        k: [parent["host"].get(k), current["host"].get(k)]
                        for k in fields
                        if "host." + k in diff
                    },
                }
            )
        )
        ar.require(
            all(
                k in ("host.available_ram_bytes", "host.cpu_freq_current_mhz")
                or (
                    allow_platform_change
                    and k.startswith("host.")
                    and k != "host.commit"
                )
                for k in diff
            ),
            "incompatible reproduction",
        )
    run_id = ar.slug(resume) if resume else uuid.uuid4().hex
    folder = PRIVATE / run_id
    if not resume:
        folder.mkdir(parents=True, exist_ok=False)
    print("V3", run_id, flush=True)
    check_folder(folder)
    with ar.lock(folder):
        if resume:
            plan = bounded(folder / "plan.json")
            validate_plan(plan)
            ar.require(
                plan["id"] == run_id
                and set(differences(plan, current))
                <= {"host.available_ram_bytes", "host.cpu_freq_current_mhz"}
                and plan["origin"] == "measured",
                "incompatible resume",
            )
        else:
            plan = dict(current, id=run_id, started=ar.utc(), parent=reproduce)
            validate_plan(plan)
            ar.save(folder / "plan.json", plan)
            ar.atomic(
                folder / "reproduce.ps1",
                f"param([Parameter(Mandatory)][string]$TrustedRecipe)\npy -3.12 -m benchmarks.v3 run $TrustedRecipe --reproduce {run_id}\n",
            )
            ar.atomic(
                folder / "environment.json",
                ar.dump(
                    {
                        k: plan[k]
                        for k in (
                            "host",
                            "dependencies",
                            "policy",
                            "recipe",
                            "workloads",
                        )
                    }
                ),
            )
        token = ar.digest(plan)
        seen_versions = {}

        def check_versions(row):
            if row["error"]:
                return
            for tool, banner in row["versions"].items():
                ar.require(
                    seen_versions.setdefault(tool, banner) == banner,
                    "tool version changed within batch",
                )

        for key in plan["order"]:
            dest = folder / "records" / (key + ".json")
            if dest.exists():
                saved = bounded(dest)
                ar.require(saved["plan"] == token, "foreign checkpoint")
                validate_record(plan, key, saved["record"])
                check_versions(saved["record"])
                continue
            row = collect(plan["inputs"][key], plan, sandbox)
            validate_record(plan, key, row)
            check_versions(row)
            ar.save(dest, dict(plan=token, record=row, finished=ar.utc()))
    return folder
