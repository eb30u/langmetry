"""Publish one immutable, checksummed snapshot with bounded table buffers."""

import csv
import hashlib
import json
from benchmarks.v2.archive import unique_json
import os
import re
import shutil
import tempfile
from pathlib import Path

from benchmarks.v2.archive import dump, lock, require, utc
from benchmarks.v2.workloads import ROOT

from . import VERSION
from .store import OLD, SCHEMA, schema_for, connect, stream


def quality(db):
    tables = {}
    for table, cols in schema_for(db).items():
        totals = db.execute(
            "SELECT count(*),"
            + ",".join(f"count({k})" for k in cols)
            + f" FROM {table}"
        ).fetchone()
        tables[table] = dict(
            rows=totals[0], missing={k: totals[0] - n for k, n in zip(cols, totals[1:])}
        )

    def query(sql):
        return [dict(r) for r in db.execute(sql)]

    def scalar(sql):
        return db.execute(sql).fetchone()[0]

    require(
        scalar("PRAGMA integrity_check") == "ok"
        and not db.execute("PRAGMA foreign_key_check").fetchone(),
        "corrupt dataset",
    )
    return dict(
        schema=db.execute("PRAGMA user_version").fetchone()[0],
        incomplete_runs=scalar(
            """SELECT count(*) FROM benchmark_runs b WHERE
           (SELECT count(*) FROM validation WHERE run_id=b.run_id)!=8
           OR NOT EXISTS (SELECT 1 FROM aggregated_metrics WHERE run_id=b.run_id)"""
            + (
                """ OR (b.engine='3.4.0' AND b.verification!='Invalid' AND (
              (SELECT count(*) FROM measurement_passes WHERE run_id=b.run_id AND engine='performance' AND observer='none' AND interval_ms IS NULL)!=1
              OR (SELECT count(*) FROM measurement_passes WHERE run_id=b.run_id AND engine='resource' AND interval_ms IN (10,20,50,100))!=1
              OR (SELECT count(*) FROM observer_cost WHERE run_id=b.run_id)!=(SELECT count(*) FROM process_samples WHERE run_id=b.run_id AND phase!='response')
              OR (SELECT count(*) FROM resource_components WHERE run_id=b.run_id)!=3*(SELECT count(*) FROM resource_trace WHERE run_id=b.run_id)))"""
                if schema_for(db) is SCHEMA
                else ""
            )
            + "".join(
                f" OR NOT EXISTS (SELECT 1 FROM {table} WHERE run_id=b.run_id)"
                for table in (
                    "languages",
                    "implementations",
                    "hardware",
                    "environments",
                    "compilers",
                    "runtimes",
                )
            )
        ),
        summary_mismatches=scalar(
            """SELECT count(*) FROM aggregated_metrics a JOIN
          (SELECT run_id,metric,avg(value) m,min(value) lo,max(value) hi,min(ordinal) first,max(ordinal) last,count(*) total
           FROM raw_samples GROUP BY run_id,metric) s USING(run_id,metric)
          WHERE s.first<>0 OR s.last<>s.total-1 OR a.minimum IS NOT s.lo OR a.maximum IS NOT s.hi
          OR s.m IS NULL OR abs(s.m-a.mean)>1e-10*max(1,abs(s.lo),abs(s.hi))"""
        ),
        missing_uncertainty=scalar(
            "SELECT count(*) FROM aggregated_metrics a WHERE NOT EXISTS (SELECT 1 FROM measurement_uncertainty u WHERE u.aggregate_id=a.measurement_id AND u.run_id=a.run_id AND u.metric=a.metric)"
        ),
        tables=tables,
        duplicate_primary_keys=sum(
            scalar(
                f"SELECT count(*) FROM (SELECT measurement_id FROM {name} GROUP BY measurement_id HAVING count(*)>1)"
            )
            for name in schema_for(db)
        ),
        sample_count_mismatches=scalar(
            """SELECT count(*) FROM aggregated_metrics a
            WHERE n IS NULL OR n!=(SELECT count(*) FROM raw_samples s WHERE s.run_id=a.run_id AND s.metric=a.metric AND s.aggregate_id=a.measurement_id)"""
        ),
        origins=query(
            "SELECT origin,count(*) AS runs FROM benchmark_runs GROUP BY origin"
        ),
        versions=query(
            "SELECT protocol,engine,count(*) AS runs FROM benchmark_runs GROUP BY protocol,engine"
        ),
        invalid_runs=scalar(
            "SELECT count(*) FROM benchmark_runs WHERE verification='Invalid'"
        ),
        invalid_measurements=scalar(
            "SELECT count(*) FROM aggregated_metrics JOIN benchmark_runs USING(run_id) WHERE verification='Invalid'"
        ),
        availability=query(
            "SELECT status,count(*) AS records FROM aggregated_metrics GROUP BY status"
        ),
        coverage=query(
            "SELECT metric,count(*) AS reported,sum(status='ok') AS available,min(nullif(n,0)) AS smallest_n,max(n) AS largest_n FROM aggregated_metrics GROUP BY metric"
        ),
        uncertainty=query(
            "SELECT count(*) AS records,count(CASE WHEN bootstrap_low IS NOT NULL AND bootstrap_high IS NOT NULL THEN 1 END) AS bootstrap,count(CASE WHEN ci_low IS NOT NULL AND ci_high IS NOT NULL THEN 1 END) AS student FROM measurement_uncertainty"
        ),
        reproducibility=query(
            "SELECT status,count(*) AS runs FROM validation WHERE layer='reproducibility' GROUP BY status"
        ),
        eligible_languages=scalar(
            "SELECT count(distinct language) FROM languages WHERE classification in ('language','esolang')"
        ),
    )


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def export_table(db, folder, name, size):
    import pyarrow as pa
    import pyarrow.parquet as pq

    types = {"TEXT": pa.string(), "INTEGER": pa.int64(), "REAL": pa.float64()}
    cols = SCHEMA[name]
    schema = pa.schema([(k, types[t]) for k, t in cols.items()])
    folder.mkdir()
    with (
        (folder / "data.json").open("w", encoding="utf8") as js,
        (folder / "data.jsonl").open("w", encoding="utf8") as lines,
        (folder / "data.csv").open("w", encoding="utf8", newline="") as text,
        pq.ParquetWriter(
            str(folder / "data.parquet"), schema, compression="zstd"
        ) as parquet,
        pa.OSFile(str(folder / "data.arrow"), "wb") as dest,
        pa.ipc.new_file(dest, schema) as arrow,
    ):
        writer = csv.writer(text)
        writer.writerow(cols)
        js.write("[")
        sep = ""
        for part in stream(db.execute(f"SELECT * FROM {name} ORDER BY rowid"), size):
            table = pa.Table.from_pylist(part, schema=schema)
            parquet.write_table(table)
            arrow.write_table(table)
            for row in part:
                record = dump(row)
                js.write(sep + record)
                lines.write(record + "\n")
                writer.writerow(row.values())
                sep = ","
        js.write("]\n")


def publish(path, root, tag, size=4096, *, fixture=False):
    require(re.fullmatch(r"v\d+\.\d+\.\d+", tag), "expected vMAJOR.MINOR.PATCH")
    root.mkdir(exist_ok=True, parents=True)
    target = root / tag
    with lock(root):
        require(not target.exists(), "immutable release already exists")
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            folder = Path(tmp) / "release"
            folder.mkdir()
            with connect(path) as db:
                report = quality(db)
                require(
                    report["schema"] == 340,
                    "reingest legacy archive into fresh database",
                )
                require(
                    not report["duplicate_primary_keys"]
                    and not report["sample_count_mismatches"]
                    and not report["incomplete_runs"]
                    and not report["summary_mismatches"]
                    and not report["missing_uncertainty"],
                    "inconsistent raw observations",
                )
                require(
                    [e["origin"] for e in report["origins"]]
                    == (["synthetic"] if fixture else ["measured"]),
                    "empty or incorrect provenance",
                )
                # Rebuild from declared public columns only. Never copy free pages or side tables.
                with connect(folder / "dataset.sqlite", True) as snapshot:
                    with snapshot:
                        # Parent rows must exist before observations reference them.
                        for name in sorted(
                            SCHEMA, key=lambda t: "aggregate_id" in SCHEMA[t]
                        ):
                            cols = SCHEMA[name]
                            for part in stream(
                                db.execute(f"SELECT * FROM {name} ORDER BY rowid"), size
                            ):
                                snapshot.executemany(
                                    f"INSERT INTO {name} VALUES ({','.join('?' for _ in cols)})",
                                    [tuple(r.values()) for r in part],
                                )
                            export_table(db, folder / name, name, size)

            def write(name, obj):
                (folder / name).write_text(
                    json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False),
                    encoding="utf8",
                )

            write("quality.json", report)
            write("schema.json", SCHEMA)
            write(
                "release.json",
                dict(
                    tag=tag,
                    engine=VERSION,
                    created=utc(),
                    origin=report["origins"][0]["origin"],
                ),
            )
            card = (ROOT / "docs/v3/DATASET_CARD.md").read_text(encoding="utf8")
            configs = "\n".join(
                f"- config_name: {name}\n  data_files:\n  - split: train\n    path: {name}/data.parquet"
                for name in SCHEMA
            )
            (folder / "README.md").write_text(
                "---\nconfigs:\n" + configs + "\n---\n\n" + card, encoding="utf8"
            )
            for item in ("DATA_DICTIONARY.md", "METHODS.md", "REPRODUCTION.md"):
                shutil.copyfile(ROOT / "docs/v3" / item, folder / item)
            shutil.copyfile(ROOT / "CITATION.cff", folder / "CITATION.cff")
            metadata = json.loads(
                (ROOT / "docs/v3/zenodo.json").read_text(encoding="utf8")
            )
            metadata["version"] = tag
            write(".zenodo.json", metadata)
            write(
                "checksums.json",
                {
                    p.relative_to(folder).as_posix(): checksum(p)
                    for p in sorted(folder.rglob("*"))
                    if p.is_file()
                },
            )
            verify(folder)
            os.rename(folder, target)
    return target


def verify(folder, manifest_sha256=None):
    manifest = folder / "checksums.json"
    require(not manifest.is_symlink() and manifest.is_file(), "invalid manifest")
    data = manifest.read_bytes()
    if manifest_sha256 is not None:
        require(
            hashlib.sha256(data).hexdigest() == manifest_sha256, "untrusted manifest"
        )
    index = unique_json(data.decode("utf8"))
    files = {}
    for p in folder.rglob("*"):
        require(
            not p.is_symlink() and not getattr(p, "is_junction", lambda: False)(),
            "unexpected symlink",
        )
        if p.is_file() and p != folder / "checksums.json":
            files[p.relative_to(folder).as_posix()] = checksum(p)
    expected = {
        "dataset.sqlite",
        "quality.json",
        "schema.json",
        "release.json",
        "README.md",
        "DATA_DICTIONARY.md",
        "METHODS.md",
        "REPRODUCTION.md",
        "CITATION.cff",
        ".zenodo.json",
    }
    require(
        "schema.json" in files and (folder / "schema.json").stat().st_size <= 1048576,
        "missing or oversized schema",
    )
    schema = unique_json((folder / "schema.json").read_text(encoding="utf8"))
    require(schema in (OLD, SCHEMA), "unknown export schema")
    expected.update(
        f"{table}/data.{fmt}"
        for table in schema
        for fmt in ("json", "jsonl", "csv", "parquet", "arrow")
    )
    require(index == files and set(files) == expected, "release checksum mismatch")
    return len(files)
