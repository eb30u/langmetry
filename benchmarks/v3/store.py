"""Run-scoped facts. All writers use one SQLite transaction per variant."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from benchmarks.v2.archive import digest, require

# suffix = SQLite storage class. All rows have a deterministic measurement_id.
FIELDS = {
    "benchmark_runs": "batch language variant kind engine protocol origin started finished git_commit source_hash workload_hash method cohort verification evidence_hash parent",
    "measurement_passes": "engine method observer interval_ms:i observer_cpu_ms:r adapter calibration_ref statistic independence uncertainty",
    "resource_components": "workload ordinal:i poll:i component rss_bytes:i private_bytes:i user_ms:r system_ms:r scan_ms:r",
    "observer_cost": "workload ordinal:i cpu_ms:r rss_bytes:i",
    "languages": "language classification",
    "implementations": "language variant kind group_name source_hash implementation_version recipe_hash",
    "runtimes": "tool version pinned:i",
    "compilers": "tool version flags flags_hash pinned:i",
    "hardware": "fingerprint architecture cores:i threads:i ram_bytes:i",
    "environments": "system os_release config policy_hash deps image_digest power_hash affinity_hash load_before:r load_after:r mhz_before:r mhz_after:r temperature_before:r temperature_after:r throttled:i resolution_ns:r min_tick_ns:r overhead_ns:r accuracy_ns:r",
    "workloads": "workload version count:i checksum oracle_hash",
    "raw_samples": "metric ordinal:i value:r unit aggregate_id",
    "process_samples": "phase ordinal:i elapsed_ms:r included:i verified:i",
    "aggregated_metrics": "metric unit method status n:i mean:r median:r minimum:r maximum:r p95:r p99:r mad:r cv:r skew:r stability:r split_index:i converged:i",
    "correctness_results": "workload ordinal:i count:i passed:i extra:i errors:i error_pass:i max_abs:r max_rel:r rmse:r protocol_ok:i output_hash",
    "source_metrics": "role file_hash bytes:i nonblank:i",
    "build_metrics": "phase elapsed_ms:r successful:i",
    "failures": "phase category ordinal:i",
    "measurement_uncertainty": "metric aggregate_id ci_low:r ci_high:r bootstrap_low:r bootstrap_high:r outliers:i max_poll_gap_ms:r polls:i",
    "numerical_accuracy": "case_name scope behavior reference observed absolute_error relative_error ulp passed:i",
    "resource_trace": "workload ordinal:i poll:i elapsed_ms:r rss_bytes:i private_bytes:i user_ms:r system_ms:r",
    "validation": "layer status evidence_hash",
    "reproductions": "baseline reviewer_hash evidence_hash",
}
TYPES = {"i": "INTEGER", "r": "REAL", "": "TEXT"}
SCHEMA = {
    table: {
        "measurement_id": "TEXT",
        "run_id": "TEXT",
        **{v.partition(":")[0]: TYPES[v.partition(":")[2]] for v in fields.split()},
    }
    for table, fields in FIELDS.items()
}


OLD = {
    k: v
    for k, v in SCHEMA.items()
    if k not in ("measurement_passes", "resource_components", "observer_cost")
}


def schema_for(db):
    return OLD if db.execute("PRAGMA user_version").fetchone()[0] == 310 else SCHEMA


def ddl(schema=SCHEMA):
    for name, cols in schema.items():
        defs = [f"{k} {t}" for k, t in cols.items()]
        defs[0] += " PRIMARY KEY"
        defs[1] += " NOT NULL " + (
            "UNIQUE"
            if name == "benchmark_runs"
            else "REFERENCES benchmark_runs(run_id)"
        )
        if name == "aggregated_metrics":
            defs.extend(
                [
                    "UNIQUE(measurement_id,run_id,metric)",
                    "CHECK(metric IS NOT NULL AND n IS NOT NULL AND n>=0 AND status IS NOT NULL AND ((status='ok' AND n>0 AND mean IS NOT NULL) OR (status IN ('unsupported','unavailable') AND n=0 AND mean IS NULL)))",
                ]
            )
        if name == "raw_samples":
            defs.append(
                "CHECK(value IS NOT NULL AND ordinal IS NOT NULL AND ordinal>=0)"
            )
        if name == "measurement_uncertainty":
            for lo, hi in (("ci_low", "ci_high"), ("bootstrap_low", "bootstrap_high")):
                defs.append(
                    f"CHECK(({lo} IS NULL AND {hi} IS NULL) OR ({lo} IS NOT NULL AND {hi} IS NOT NULL AND {lo}<={hi}))"
                )
        if "aggregate_id" in cols:
            defs.append("CHECK(aggregate_id IS NOT NULL AND metric IS NOT NULL)")
            defs.append(
                "FOREIGN KEY(aggregate_id,run_id,metric) REFERENCES aggregated_metrics(measurement_id,run_id,metric)"
            )
        if name in {
            "languages",
            "implementations",
            "runtimes",
            "compilers",
            "hardware",
            "environments",
        }:
            defs.append("UNIQUE(run_id)")
        if name == "validation":
            defs.extend(
                [
                    "UNIQUE(run_id,layer)",
                    "CHECK(layer IS NOT NULL AND layer IN ('schema','integrity','correctness','statistics','environment','reproducibility','cross_machine','independent') AND status IS NOT NULL AND status IN ('pass','fail','pending'))",
                ]
            )
        if name == "reproductions":
            defs.append("FOREIGN KEY(baseline) REFERENCES benchmark_runs(run_id)")
        if name in ("raw_samples", "aggregated_metrics", "measurement_uncertainty"):
            defs.append(
                "UNIQUE(run_id,metric"
                + (",ordinal" if name == "raw_samples" else "")
                + ")"
            )
        if name == "benchmark_runs":
            defs.extend(
                [
                    "CHECK(origin IS NOT NULL AND origin IN ('synthetic','measured'))",
                    "CHECK(verification IS NOT NULL AND verification IN ('Invalid','Development','Experimental','Verified','Independently reproduced'))",
                ]
            )
        yield f"CREATE TABLE {name} ({','.join(defs)}) STRICT"
        if name != "benchmark_runs":
            yield f"CREATE INDEX {name}_run ON {name}(run_id)"
    yield "CREATE INDEX history_idx ON benchmark_runs(language,cohort,started)"
    yield "CREATE INDEX metric_idx ON aggregated_metrics(metric,run_id)"
    yield "CREATE INDEX trace_idx ON resource_trace(run_id,workload,ordinal,poll)"


def migrate(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    require(version in (0, 340), "unknown schema, use a separate database")
    if not version:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            require(
                not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone(),
                "refusing to initialize a nonempty database",
            )
            for statement in ddl():
                db.execute(statement)
            db.execute("PRAGMA user_version=340")
        db.commit()


@contextmanager
def connect(path, write=False):
    path = Path(path).resolve()
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(
        path.as_uri() + ("?mode=rwc" if write else "?mode=ro"), uri=True, timeout=15
    )
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        if write:
            migrate(db)
        else:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
        require(
            db.execute("PRAGMA user_version").fetchone()[0] in (310, 340),
            "wrong schema version",
        )
        actual = {
            r[0]
            for r in db.execute(
                "SELECT sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            )
        }
        require(
            actual == set(ddl(schema_for(db))),
            "unrecognized schema constraints or objects",
        )
        for table, fields in schema_for(db).items():
            require(
                {v[1]: v[2] for v in db.execute(f"PRAGMA table_xinfo({table})")}
                == fields,
                "schema mismatch",
            )
        yield db
    finally:
        db.close()


class Writer:
    def __init__(self, db, run):
        self.db = db
        self.run = run
        self.index = {}

    def add(self, table, **fields):
        cols = SCHEMA[table]
        require(
            set(fields) <= cols.keys() - {"measurement_id", "run_id"}, "unknown field"
        )
        i = self.index.get(table, 0)
        self.index[table] = i + 1
        uid = digest([self.run, table, i])
        values = [uid, self.run, *[fields.get(k) for k in list(cols)[2:]]]
        self.db.execute(
            f"INSERT INTO {table} VALUES ({','.join('?' for _ in cols)})", values
        )
        return uid


def stream(cursor, size=2048):
    require(type(size) is int and 0 < size <= 65536, "invalid block size")
    while batch := cursor.fetchmany(size):
        yield [dict(row) for row in batch]
