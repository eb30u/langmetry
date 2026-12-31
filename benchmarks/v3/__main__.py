"""Only the explicit run command can start calculators."""

import argparse
from pathlib import Path

from benchmarks.v2.archive import dump, slug

from . import runs
from .store import connect


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run")
    r.add_argument("recipe", type=Path)
    r.add_argument("--resume")
    r.add_argument("--reproduce")
    r.add_argument("--allow-platform-change", action="store_true")
    r = sub.add_parser("manifest")
    r.add_argument("id")
    r = sub.add_parser("inspect-v1")
    r.add_argument("file", type=Path)
    r = sub.add_parser("verify")
    r.add_argument("folder", type=Path)
    r.add_argument("--manifest-sha256")
    for name in ("init", "ingest", "quality", "release", "serve", "review"):
        r = sub.add_parser(name)
        r.add_argument("database", type=Path)
        if name == "ingest":
            r.add_argument("folders", nargs="+", type=Path)
        if name == "serve":
            r.add_argument("--port", type=int, default=8765)
        if name == "release":
            r.add_argument("destination", type=Path)
            r.add_argument("version")
        if name == "review":
            r.add_argument("run_id")
            r.add_argument("report", type=Path)
            r.add_argument("--independent", action="store_true")
    args = parser.parse_args()
    action = args.action
    if action == "run":
        runs.execute(
            runs.read_json(args.recipe),
            args.resume,
            args.reproduce,
            args.allow_platform_change,
        )
    elif action == "manifest":
        p = runs.bounded(runs.PRIVATE / slug(args.id) / "plan.json")
        runs.validate_plan(p)
        print(
            dump(
                {
                    k: p[k]
                    for k in (
                        "id",
                        "config",
                        "dependencies",
                        "workloads",
                        "recipe",
                        "host",
                    )
                }
            )
        )
    elif action == "inspect-v1":
        print(dump(runs.inspect_v1(args.file)))
    elif action == "serve":
        from .api import serve

        serve(args.database, args.port)
    elif action == "release":
        from .release import publish

        print(publish(args.database, args.destination, args.version))
    elif action == "verify":
        from .release import verify

        print(verify(args.folder, args.manifest_sha256))
    else:
        with connect(args.database, action in ("init", "ingest", "review")) as db:
            if action == "ingest":
                from .project import ingest

                for folder in args.folders:
                    print(dump(ingest(db, folder)))
            if action == "quality":
                from .release import quality

                print(dump(quality(db)))
            if action == "review":
                from .evidence import review

                review(db, args.run_id, args.report, args.independent)


if __name__ == "__main__":
    main()
