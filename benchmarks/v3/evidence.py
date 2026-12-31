"""Exploratory comparisons and a manual evidence gate. No automated trust."""

import hashlib
import json
import unicodedata

from benchmarks.v2.archive import digest, require

from .analysis import contrast, holm
from benchmarks.v2.archive import unique_json

INDEPENDENT = {
    "warm_e2e_ms",
    "throughput",
    "peak_rss",
    "growth_bytes",
    "user_ms",
    "system_ms",
}


def eligible(row):
    from . import VERSION

    if row["engine"] in ("3.3.0", VERSION) and row["verification"] == "Experimental":
        return False
    return row["origin"] == "measured" and row["verification"] in (
        "Experimental",
        "Verified",
        "Independently reproduced",
    )


def check_layers(db, row):
    layers = {
        v["layer"]: (v["status"], v["evidence_hash"])
        for v in db.execute("SELECT * FROM validation WHERE run_id=?", (row["run_id"],))
    }
    required = {
        "schema",
        "integrity",
        "correctness",
        "statistics",
        "environment",
        "reproducibility",
    }
    late = {"independent", "cross_machine"}
    require(
        row["evidence_hash"]
        and layers.keys() == required | late
        and all(layers[k] == ("pass", row["evidence_hash"]) for k in required),
        "incomplete validation",
    )
    if row["verification"] == "Independently reproduced":
        require(
            all(layers[k][0] == "pass" and layers[k][1] for k in late),
            "missing independent review",
        )
    else:
        require(
            all(layers[k] == ("pending", None) for k in late), "invalid pending layers"
        )


def pair(db, left, right, k):
    require(left != right and k in INDEPENDENT, "unsupported comparison")
    samples = []
    cohort = None
    for run in (left, right):
        row = db.execute(
            """SELECT engine,origin,cohort,verification,config,architecture,system FROM benchmark_runs
              JOIN environments USING(run_id) JOIN hardware USING(run_id) WHERE run_id=?""",
            (run,),
        ).fetchone()
        require(
            row
            and eligible(row)
            and row["cohort"]
            and row["architecture"] != "other"
            and row["system"] != "other",
            "not eligible",
        )
        require(cohort in (None, row["cohort"]), "different comparison cohorts")
        cohort = row["cohort"]
        c = json.loads(row["config"])
        require(c["samples"] == c["maximum"], "adaptive records are descriptive")
        vals = [
            r[0]
            for r in db.execute(
                "SELECT value FROM raw_samples WHERE run_id=? AND metric=? ORDER BY ordinal LIMIT 10001",
                (run, k),
            )
        ]
        require(
            8 <= len(vals) <= 10000
            and len(vals) == c["samples" if k == "warm_e2e_ms" else "repeats"],
            "need 8 to 10000 independent observations per arm",
        )
        samples.append(vals)
    return dict(
        baseline=left,
        after=right,
        metric=k,
        **contrast(*samples, lower=k != "throughput"),
    )


def comparisons(db, baseline, others, metric):
    require(
        1 <= len(others) <= 32 and len(set(others)) == len(others),
        "invalid comparison family",
    )
    rows = [pair(db, baseline, key, metric) for key in others]
    for r, p in zip(rows, holm([x["p"] if x["p"] is not None else 1 for x in rows])):
        r["holm_p"] = p if r["p"] is not None else None
        d = r["relative_change"]
        r["finding"] = "unresolved"
        if r["p"] is not None and d is not None and p < 0.05 and abs(d) >= 0.02:
            oriented = r["effect"] * (1 if metric == "throughput" else -1)
            if d * oriented > 0:
                r["finding"] = "improvement" if d > 0 else "regression"
    return rows


def check_identity(db, row):
    from . import PROTOCOL, VERSION
    from .runs import locked_dependencies

    require(
        row["protocol"] == PROTOCOL
        and row["engine"] == VERSION
        and all(
            row[k]
            for k in (
                "batch",
                "source_hash",
                "workload_hash",
                "language",
                "kind",
                "git_commit",
                "variant",
                "cohort",
                "evidence_hash",
            )
        ),
        "missing run identity",
    )
    settings = db.execute(
        """SELECT recipe_hash, config, policy_hash, deps, flags_hash,
        c.tool compiler, c.version cv, c.pinned cp, r.tool runtime, r.version rv, r.pinned rp
        FROM implementations JOIN environments USING(run_id)
        JOIN compilers c USING(run_id) JOIN runtimes r USING(run_id) WHERE run_id=?""",
        (row["run_id"],),
    ).fetchone()
    require(
        settings
        and all(
            settings[k]
            for k in ("recipe_hash", "config", "policy_hash", "deps", "flags_hash")
        )
        and unique_json(settings["deps"]) == locked_dependencies()
        and (settings["compiler"] or settings["runtime"])
        and all(
            not settings[k] or settings[v] and settings[pin] == 1
            for k, v, pin in (("compiler", "cv", "cp"), ("runtime", "rv", "rp"))
        ),
        "missing tool or recipe identity",
    )


def review(db, run, report, independent=False):
    """Operator has checked the external review and reviewer identity out of band."""
    require(report.is_file() and not report.is_symlink(), "invalid review")
    with report.open("rb") as f:
        data = f.read(1024 * 1024 + 1)
    require(len(data) <= 1024 * 1024, "oversized review")
    doc = unique_json(data.decode("utf8"))
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM benchmark_runs WHERE run_id=?", (run,)
        ).fetchone()
        require(
            row
            and row["origin"] == "measured"
            and row["verification"] == ("Verified" if independent else "Experimental"),
            "ineligible",
        )
        require(
            doc["run_id"] == run
            and doc["evidence_hash"] == row["evidence_hash"]
            and isinstance(doc["reviewer"], str)
            and doc["reviewer"].strip()
            and doc["assessment"] == "accepted"
            and len(doc["rationale"].strip()) >= 40,
            "missing review",
        )
        check_layers(db, row)
        check_identity(db, row)
        reviewer = digest(
            unicodedata.normalize("NFKC", doc["reviewer"]).strip().casefold()
        )
        ref = hashlib.sha256(data).hexdigest()
        other = None
        if independent:
            other = doc["replica"]
            replica = db.execute(
                "SELECT * FROM benchmark_runs WHERE run_id=?", (other,)
            ).fetchone()
            require(
                replica
                and replica["origin"] == "measured"
                and replica["verification"] in ("Verified", "Independently reproduced")
                and replica["batch"] != row["batch"]
                and all(
                    replica[k] == row[k]
                    for k in (
                        "source_hash",
                        "workload_hash",
                        "protocol",
                        "language",
                        "kind",
                        "git_commit",
                        "engine",
                        "variant",
                    )
                ),
                "incompatible replica",
            )
            require(
                replica["parent"] == row["batch"]
                and doc["replica_hash"] == replica["evidence_hash"]
                and doc["independent_operator"] is True
                and doc["machine_evidence"].strip(),
                "no replication evidence",
            )
            require(
                not db.execute(
                    "SELECT 1 FROM reproductions WHERE run_id IN (?,?) AND reviewer_hash=?",
                    (run, other, reviewer),
                ).fetchone(),
                "same reviewer",
            )
            check_layers(db, replica)
            check_identity(db, replica)
            require(
                db.execute(
                    "SELECT count(DISTINCT run_id) FROM reproductions WHERE run_id IN (?,?) AND baseline IS NULL AND evidence_hash IS NOT NULL",
                    (run, other),
                ).fetchone()[0]
                == 2,
                "missing original reviews",
            )
            for table, fields in (
                ("implementations", "recipe_hash"),
                ("environments", "config,policy_hash,deps,image_digest"),
                ("compilers", "tool,version,flags_hash"),
                ("runtimes", "tool,version"),
            ):
                a, b = db.execute(
                    f"SELECT {fields} FROM {table} WHERE run_id IN (?,?)", (run, other)
                ).fetchall()
                require(tuple(a) == tuple(b), "changed replication settings")
            db.execute(
                "UPDATE validation SET status='pass',evidence_hash=? WHERE run_id=? AND layer IN ('independent','cross_machine') AND status='pending'",
                (ref, run),
            )
        db.execute(
            "INSERT INTO reproductions VALUES(?,?,?,?,?)",
            (digest([run, ref]), run, other, reviewer, ref),
        )
        db.execute(
            "UPDATE benchmark_runs SET verification=? WHERE run_id=?",
            ("Independently reproduced" if independent else "Verified", run),
        )
