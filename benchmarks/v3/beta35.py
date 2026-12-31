"""Build a prospective, private beta snapshot from immutable V3.5 checkpoints."""

import argparse
import csv
import hashlib
import json
import re
import tempfile
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from . import validation35 as grading, runs, store, project, release


ROOT = Path(__file__).resolve().parents[2]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def table(out, name, rows):
    data = pa.Table.from_pylist(rows)
    # All public string columns use fixed keys and one-line values.
    for row in rows:
        if set(row) != set(data.column_names):
            raise ValueError("inconsistent table")
        for value in row.values():
            if (
                isinstance(value, str)
                and re.search(
                    r"(?i)([a-z]:[\\/]|/users/|/home/|authorization:|bearer |api[_-]?key|ghp_|-----BEGIN|[\r\n]|^[=+@-])",
                    value,
                )
                and not re.fullmatch(
                    r"-[0-9]+(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?", value
                )
            ):
                raise ValueError("sensitive or unsafe value in " + name)
    path = out / "csv" / (name + ".csv")
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=data.column_names)
        writer.writeheader()
        writer.writerows(rows)
    path = out / "jsonl" / (name + ".jsonl")
    with path.open("x", encoding="utf8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    pq.write_table(data, out / "parquet" / (name + ".parquet"), compression="zstd")
    assert pq.read_table(out / "parquet" / (name + ".parquet")).to_pylist() == rows
    assert [
        json.loads(line) for line in path.read_text(encoding="utf8").splitlines()
    ] == rows
    (out / "schemas" / (name + ".json")).write_text(
        json.dumps({f.name: str(f.type) for f in data.schema}, indent=2)
    )


def aggregate(private):
    records = defaultdict(list)
    tables = defaultdict(list)
    plans = sorted(
        [p.parent for p in private.glob("*/complete.json")],
        key=lambda p: runs.bounded(p / "plan.json")["started"],
    )
    if len(plans) != 4:
        raise ValueError("expected Smoke plus three Standard batches")
    seen_ids = set()
    pilot = ["rust", "python", "java", "javascript", "haskell"]
    for j, path in enumerate(plans):
        plan = runs.bounded(path / "plan.json")
        offset = (0, 0, 2, 4)[j]
        order = pilot[offset:] + pilot[:offset]
        if (
            [v["language"] for v in plan["recipe"]["matrix"]] != order
            or set(plan["inputs"]) != set(pilot)
            or plan["config"]["mode"] != ("standard" if j else "smoke")
            or plan["recipe"].get("validation35") != grading.POLICY
            or plan["origin"] != "measured"
        ):
            raise ValueError("foreign campaign")
        with tempfile.TemporaryDirectory() as tmp, store.connect(
            Path(tmp) / "audit.db", True
        ) as db, store.connect(path.with_suffix(".sqlite")) as saved:
            project.ingest(db, path)
            for name in store.SCHEMA:
                q = f"SELECT * FROM {name} ORDER BY measurement_id"
                if list(db.execute(q)) != list(saved.execute(q)):
                    raise ValueError("replay mismatch")
            report = release.quality(db)
            if any(
                report[k]
                for k in (
                    "invalid_runs",
                    "incomplete_runs",
                    "missing_uncertainty",
                    "summary_mismatches",
                    "sample_count_mismatches",
                )
            ):
                raise ValueError("quality gate")
            for name in (
                "numerical_accuracy",
                "correctness_results",
                "build_metrics",
                "resource_trace",
                "resource_components",
                "observer_cost",
                "measurement_passes",
                "source_metrics",
                "environments",
                "runtimes",
                "compilers",
                "workloads",
            ):
                tables[name].extend(
                    dict(r)
                    for r in db.execute(f"SELECT * FROM {name} ORDER BY measurement_id")
                )
            batch = list(grading.extract(path))
            if sorted(k for k, _ in batch) != sorted(pilot):
                raise ValueError("incomplete or duplicated batch")
            for k, s in batch:
                if s["id"] in seen_ids:
                    raise ValueError("duplicate session")
                seen_ids.add(s["id"])
                entry = db.execute(
                    "SELECT run_id,language,engine,protocol,source_hash,workload_hash,evidence_hash FROM benchmark_runs WHERE evidence_hash=?",
                    (s["evidence"],),
                ).fetchone()
                if not entry or entry["language"] != k:
                    raise ValueError("broken evidence reference")
                tables["sessions"].append(
                    dict(
                        entry,
                        session=j,
                        timing_warnings=" | ".join(s["timing"]),
                        resource_warnings=" | ".join(s["resource"]),
                        clock_ok=bool(s["clock"]),
                        validation_policy=grading.VERSION,
                    )
                )
                if j:
                    records[k].append(s)
                for key, vals in s["samples"].items():
                    for i, value in enumerate(vals):
                        tables["observations"].append(
                            dict(
                                run_id=entry["run_id"],
                                metric=key,
                                ordinal=i,
                                value=float(value),
                            )
                        )
    for k, items in records.items():
        for key in grading.KEYS:
            result = grading.grade(key, items)
            unit = {"numeric": "fraction", "cpu_ms": "ms"}.get(key, project.unit(key))
            tables["validation"].append(dict(language=k, unit=unit, **result))
    return tables


def inventory():
    progress = read(ROOT / "registry/progress.json")
    states = read(ROOT / "registry/milestones.json")
    from scripts.update_progress import current_evidence

    fresh = read(ROOT / "registry/correctness-v35.json")
    if any(not current_evidence(k, v) for k, v in fresh.items()):
        raise ValueError("stale correctness record")
    eligible = []
    for r in progress["languages"]:
        k = r["id"]
        state = states[k]
        if not state["implemented"]:
            continue
        folder = ROOT / "implementations" / k
        m = read(folder / "meta.json")
        if (
            not re.fullmatch("[a-z0-9._-]+", k)
            or not re.fullmatch("[a-zA-Z0-9._/-]+", m["source"])
            or ".." in m["source"]
        ):
            raise ValueError("unapproved source")
        src = folder / m["source"]
        tool = ", ".join(m["toolchain"])
        eligible.append(
            dict(
                language=k,
                name=r["name"],
                classification=r["classification"],
                source=m["source"],
                source_sha256=digest(src),
                source_bytes=src.stat().st_size,
                implementation=m["implementation_version"],
                declared_version=str(
                    (m.get("compiler") or {}).get("version") or "unknown"
                ),
                correctness_source="V3.5" if k in fresh else "historical",
                transcript_sha256=fresh.get(k, {}).get("transcript_sha256"),
                tools=tool,
                license=m.get("license") or "unresolved",
                correctness=r["test_status"],
                tests=r["tests_total"],
                development_benchmarked=state["development_benchmarked"],
                counted=state["correctness_verified"]
                and r["classification"] in ("language", "esolang"),
            )
        )
    if sum(r["counted"] for r in eligible) != progress["counts"]["distinct_verified"]:
        raise ValueError("registry count mismatch")
    return eligible


def build(private, out, templates):
    if out.exists():
        raise FileExistsError(out)
    tables = aggregate(private)
    from . import static35

    for series in ("expanded", "diagnostic351"):
        root = private.parent / series
        keys = static35.admitted(tables["validation"])
        b = static35.summarize(root, "B", keys)
        tables[series] = b + static35.summarize(root, "C", static35.admitted(b))
        corrected = "inventory352" if series == "expanded" else "diagnostic352"
        tables[corrected] = static35.summarize(
            private.parent / corrected, "C", static35.admitted(b)
        )
    tables["languages"] = inventory()
    source = {r["language"]: r["source_sha256"] for r in tables["languages"]}
    languages = {r["run_id"]: r["language"] for r in tables["sessions"]}
    core = [r for r in tables["source_metrics"] if r["role"] == "core"]
    if (
        len(core) != len(languages)
        or {r["run_id"] for r in core} != set(languages)
        or any(source[languages[r["run_id"]]] != r["file_hash"] for r in core)
    ):
        raise ValueError("pilot and snapshot source mismatch")
    out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "v0.1-beta"
        for sub in ("csv", "jsonl", "parquet", "metadata", "schemas", "checksums"):
            (stage / sub).mkdir(parents=True)
        for f in templates.glob("*.md"):
            (stage / f.name).write_bytes(f.read_bytes())
        (stage / "METHODOLOGY.md").write_bytes(
            (ROOT / "docs/v3/METRIC_VALIDATION.md").read_bytes()
        )
        for file in ("STATIC_STAGES_V35.md", "STATIC_FIX_V35.md", "STATIC_352.md"):
            (stage / file).write_bytes((ROOT / "docs/v3" / file).read_bytes())
        for name, rows in tables.items():
            table(stage, name, rows)
        tally = {name: len(rows) for name, rows in tables.items()}
        stages = {
            key: all(
                r["collect_next"] for r in tables["validation"] if r["metric"] == key
            )
            for key in grading.KEYS
        }
        meta = dict(
            version="0.1-beta",
            release="LOCAL ONLY",
            policy=grading.POLICY,
            rows=tally,
            stage_a_admission=stages,
            scientific_publication=False,
        )
        (stage / "metadata/manifest.json").write_text(json.dumps(meta, indent=2))
        sums = {
            p.relative_to(stage).as_posix(): digest(p)
            for p in sorted(stage.rglob("*"))
            if p.is_file()
        }
        (stage / "checksums/sha256.json").write_text(json.dumps(sums, indent=2))
        stage.rename(out)
    print(meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("private", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("templates", type=Path)
    build(**vars(parser.parse_args()))
