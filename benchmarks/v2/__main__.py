"""No implicit run. Reports only read complete language archives."""

import argparse
import json
import uuid
from pathlib import Path

from . import ENGINE, SCHEMA, adapters
from .archive import (
    digest,
    load,
    lock,
    read,
    require,
    save,
    slug,
    stable,
    utc,
    validate,
    validate_plan,
)
from .engine import PLUGINS, measure
from .workloads import MODES, ROOT, SIZES, config, suites

ARCHIVE = ROOT / "benchmarks" / "archive-v2"


def parse(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run(args):
    cfg = config(
        args.mode,
        counters=args.counters,
        **{
            k: getattr(args, k)
            for k in (
                "samples",
                "maximum",
                "warmup",
                "timeout",
                "size",
                "seed",
                "precision",
                "repeats",
                "levels",
            )
        },
    )
    require(
        cfg["maximum"] == cfg["samples"] or cfg["precision"],
        "set --precision with --maximum",
    )
    jobs = list(suites(cfg))
    policy = parse(ROOT / "runtimes/policy.json")
    registry = {
        e["slug"]: e["classification"]
        for e in parse(ROOT / "registry/languages.json")["languages"]
    }
    profiles = parse(args.profiles) if args.profiles else {}
    impl = ROOT / "implementations"
    keys = args.languages or sorted(p.parent.name for p in impl.glob("*/meta.json"))
    require(keys and len(keys) == len(set(keys)), "empty or duplicate selection")
    inputs = {}
    for key in keys:
        src = impl / slug(key)
        require(
            src.resolve().parent == impl.resolve(), "invalid implementation directory"
        )
        meta = parse(src / "meta.json")
        require(meta["slug"] == key, "slug mismatch")
        profile = profiles.get(key, {})
        inputs[key] = dict(
            meta=meta,
            build=bool(meta.get("build")),
            files=adapters.inventory(src, meta, profile),
            profile=profile,
            classification=registry.get(key, "unregistered"),
        )
    host = adapters.host()
    identity = dict(
        schema=SCHEMA,
        engine=ENGINE,
        origin="measured",
        config=cfg,
        workloads=[job.manifest() for job in jobs],
        inputs=inputs,
        order=keys,
        policy=policy,
        plugins=sorted(PLUGINS),
    )
    run_id = slug(args.resume) if args.resume else uuid.uuid4().hex
    folder = ARCHIVE / run_id
    if not args.resume:
        folder.mkdir(parents=True, exist_ok=False)
    print("Archive", folder, flush=True)

    def execute(key):
        job = inputs[key]
        return measure(
            impl / key,
            job["meta"],
            job["classification"],
            job["profile"],
            policy,
            cfg,
            jobs,
        )

    checkpoint(folder, identity, host, bool(args.resume), execute)
    return folder


def checkpoint(folder, identity, host, resume, execute):
    run_id = folder.name
    with lock(folder):
        target = folder / "plan.json"
        if resume:
            plan = read(target)
            validate_plan(plan)
            require(
                plan["id"] == run_id
                and all(plan[k] == v for k, v in identity.items())
                and stable(host) == stable(plan["host"])
                and host["commit"] == plan["host"]["commit"],
                "incompatible resume",
            )
        else:
            plan = dict(identity, id=run_id, host=host, started=utc())
            validate_plan(plan)
            save(target, plan)
        token = digest(plan)
        for key in identity["order"]:
            dest = folder / "records" / (key + ".json")
            if dest.exists():
                entry = read(dest)
                require(entry["plan"] == token, "wrong plan")
                validate(plan, key, entry["record"])
                continue
            row = execute(key)
            validate(plan, key, row)
            save(dest, dict(plan=token, record=row, finished=utc()))
            print(key, row["error"] or "recorded", flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run")
    select = r.add_mutually_exclusive_group(required=True)
    select.add_argument("--languages", nargs="+")
    select.add_argument("--all", action="store_true")
    r.add_argument("--mode", choices=MODES, default="dev")
    for k in ("samples", "maximum", "repeats", "warmup", "timeout", "seed"):
        r.add_argument("--" + k, type=int)
    r.add_argument("--precision", type=float)
    r.add_argument("--counters", action="store_true")
    r.add_argument("--size", type=int, choices=SIZES)
    r.add_argument("--levels", nargs="+", type=int)
    r.add_argument("--profiles", type=Path)
    r.add_argument("--resume")
    p = sub.add_parser("report")
    p.add_argument("id")
    p.add_argument("--history", nargs="+", default=[])
    p.add_argument("--languages", nargs="+")
    p.add_argument("--weights", type=json.loads, default={})
    args = ap.parse_args()
    if args.action == "run":
        run(args)
    else:
        from .report import publish

        folder = ARCHIVE / slug(args.id)
        print(
            publish(
                folder,
                load(folder),
                [load(ARCHIVE / slug(k)) for k in args.history],
                args.languages,
                args.weights,
            )
        )


if __name__ == "__main__":
    main()
