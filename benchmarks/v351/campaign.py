"""Sequential V3.5 Standard session orchestration for V3.5.1.

Reuses benchmarks.v3.runs.execute, benchmarks.v3.validation35 and the V3.4
calibration/private-store ingestion quality gates without modifying them.
Runs one language per runs.execute plan so records, versions and resume
checkpoints are isolated per implementation. Writes an append-only/updated
session_index.json for cohort/session-traceable grading.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
OFFSETS = (0, 2, 4)
CALIBRATION_JSON = ROOT / "work" / "v34" / "calibration.json"


def variant_for(slug: str, meta: dict | None = None) -> dict:
    if meta is None:
        meta = json.loads((ROOT / "implementations" / slug / "meta.json").read_text(encoding="utf-8-sig"))
    run_argv = list(meta["run"][0])
    first_tok = run_argv[0] if run_argv else ""
    # Per Amendment 02: extensionless './calc' is not created by MinGW (.exe is).
    if first_tok.startswith("./") and not first_tok.lower().endswith((".exe", ".com", ".bat", ".cmd")):
        for alt in meta["run"]:
            if alt and str(alt[0]).lower().endswith(".exe"):
                run_argv = list(alt)
                break
    v = {
        "language": slug,
        "id": slug,
        "kind": "reference",
        "run": run_argv,
    }
    if meta.get("build"):
        v["build"] = list(meta["build"][0])
    return v


def recipe_for(variant: dict, offset: int = 0) -> dict:
    import hashlib
    from benchmarks.v3 import validation35

    cal_ref = None
    if CALIBRATION_JSON.is_file():
        cal_ref = hashlib.sha256(CALIBRATION_JSON.read_bytes()).hexdigest()
    return {
        "validation35": validation35.POLICY,
        "environment": "native",
        "resource_interval_ms": 20,
        "calibration_ref": cal_ref,
        "matrix": [variant],
        "config": {"mode": "standard", "seed": 1500},
    }


def rotate(roster: list[str], offset: int) -> list[str]:
    if not roster:
        return []
    k = offset % len(roster)
    return list(roster[k:]) + list(roster[:k])


def env_guard(settle_seconds: int = 5) -> tuple[bool, str, float]:
    """Check for competing benchmark processes, 5s-windowed load <=40% and >=512MiB RAM.

    Per Amendment 01: windowed 5s CPU sample with 40% hard-hold threshold.
    Returns (ok, reason, last_load_percent). `validation35.grade` independently
    marks any >20% endpoint load during runs as Experimental (never Stable).
    """
    parent = {p.pid for p in psutil.Process().parents()} | {os.getpid()}
    bad_procs = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        if p.info["pid"] in parent:
            continue
        name = (p.info["name"] or "").lower()
        cmd = " ".join(p.info["cmdline"] or []).lower()
        if name in ("criterion.exe", "geekbench.exe") or "hyperfine" in cmd:
            bad_procs.append(name or cmd[:60])
        elif ("bench.py" in cmd or "work/v35/pilot.py" in cmd or "work\\v35\\pilot.py" in cmd) and name.startswith("python"):
            bad_procs.append(name)
    if bad_procs:
        return False, f"competing measurement process detected: {sorted(set(bad_procs))[:4]}", 100.0
    last = 100.0
    for _ in range(2):
        last = psutil.cpu_percent(interval=5.0)
        if last <= 40.0 and psutil.virtual_memory().available >= 512 * 1024**2:
            return True, "ok", last
    if psutil.virtual_memory().available < 512 * 1024**2:
        return False, "available RAM below 512 MiB", last
    return False, f"5s windowed background load above 40% ({last:.1f}%)", last


def check_calibration_precondition():
    import json
    from benchmarks.v2 import archive as ar
    cal = json.loads(CALIBRATION_JSON.read_text(encoding="utf-8"))
    ar.require(cal["clock"]["monotone"] and cal["timeout"] == "timeout", "calibration")
    return cal


STAGE_RANK = {"A": 1, "B": 2, "C": 3, "F": 4}


def select_stage_sessions(index_records: list[dict], slug: str, stage: str) -> list[dict]:
    """Deterministic: first completed session per rotation offset (0,2,4)."""
    out = []
    for off in OFFSETS:
        for rec in index_records:
            if rec.get("slug") == slug and rec.get("stage") == stage and rec.get("offset") == off and rec.get("status") == "complete":
                if "session" in rec:
                    out.append(rec["session"])
                break
    return out


def select_latest_per_offset(index_records: list[dict], slug: str) -> list[dict]:
    """One complete session per offset (0,2,4) chosen from the latest stage with data."""
    out = []
    for off in OFFSETS:
        best = None
        for rec in index_records:
            if rec.get("slug") == slug and rec.get("offset") == off and rec.get("status") == "complete" and "session" in rec:
                rk = STAGE_RANK.get(rec.get("stage"), 0)
                if best is None or rk > best[0]:
                    best = (rk, rec["session"])
        if best is not None:
            out.append(best[1])
    return out


def has_complete_any_prior(runner, slug: str, offset: int, prior_stages=("A", "B", "C")) -> bool:
    for st in prior_stages:
        if runner.has_complete(slug, offset, st):
            return True
    return False


class CampaignRunner:
    """Runs one missing Standard session at a time and updates session_index.json."""

    def __init__(self, private_dir: Path, work_dir: Path):
        from benchmarks.v3 import runs
        self.private_dir = Path(private_dir)
        self.work_dir = Path(work_dir)
        self.private_dir.mkdir(parents=True, exist_ok=True)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.work_dir / "session_index.json"
        self.state_path = self.work_dir / "runner_state.json"
        runs.PRIVATE = self.private_dir
        self.runs = runs

    def load_index(self) -> list[dict]:
        if self.index_path.is_file():
            return json.loads(self.index_path.read_text(encoding="utf-8"))
        return []

    def save_index(self, items: list[dict]) -> None:
        tmp = self.index_path.with_suffix(".tmp.json")
        tmp.write_text(json.dumps(items, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self.index_path)

    def _save_record_with_session(self, items, rec_meta, folder):
        from benchmarks.v3 import validation35, runs, project, store, release
        from benchmarks.v2 import archive as ar
        # Ingest into SQLite and run release quality checks (as in pilot.py)
        sqlite_path = self.private_dir / (folder.name + ".sqlite")
        if not (folder / "complete.json").exists():
            with store.connect(sqlite_path, True) as db:
                project.ingest(db, folder)
                q = release.quality(db)
                assert not any(q[k] for k in ("duplicate_primary_keys", "sample_count_mismatches",
                                             "summary_mismatches", "incomplete_runs",
                                             "missing_uncertainty", "invalid_runs")), q
                assert q["tables"]["benchmark_runs"]["rows"] == 1, q["tables"]["benchmark_runs"]
            with (folder / "complete.json").open("x") as f:
                json.dump(q, f)
        # Validate all frames through runs.frames (validates plan and measurement)
        frames = list(runs.frames(folder))
        assert len(frames) == 1
        extracted = list(validation35.extract(folder))
        assert len(extracted) == 1
        k, sess = extracted[0]
        rec_meta.update(
            status="complete",
            folder=folder.name,
            session_id=sess["id"],
            cohort=sess["cohort"],
            valid=sess["valid"],
            clock=sess["clock"],
            policy=sess["policy"],
            evidence=sess["evidence"],
            samples_n={m: len(v) for m, v in sess["samples"].items()},
            timing_warnings=sess["timing"],
            resource_warnings=sess["resource"],
            finished_utc=rec_meta.get("finished_utc") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            session=sess,
        )
        # Persist session separately in slim form? Keeping session dict inline is
        # needed for later offline grading without re-extracting private folders,
        # and is excluded from Git (work/v351 gitignored).

    def has_complete(self, slug: str, offset: int, stage: str) -> bool:
        for r in self.load_index():
            if r.get("slug") == slug and r.get("offset") == offset and r.get("stage") == stage and r.get("status") == "complete":
                return True
        return False

    def run_session(self, slug: str, offset: int, stage: str) -> dict:
        items = self.load_index()
        for r in items:
            if r.get("slug") == slug and r.get("offset") == offset and r.get("stage") == stage and r.get("status") == "complete":
                return r

        variant = variant_for(slug)
        recipe = recipe_for(variant, offset)
        meta_rec = {"slug": slug, "offset": offset, "stage": stage, "status": "running",
                    "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

        # Resume an interrupted running record only if its plan matches and its record file does not exist
        resume_id = None
        for r in items:
            if r.get("slug") == slug and r.get("offset") == offset and r.get("stage") == stage and r.get("status") == "running":
                cand = r.get("run_id")
                if cand and (self.private_dir / cand).is_dir():
                    rec_file = self.private_dir / cand / "records" / f"{slug}.json"
                    if not rec_file.exists():
                        resume_id = cand
                        meta_rec["run_id"] = cand
                        break
        items = [r for r in items if not (r.get("slug") == slug and r.get("offset") == offset
                                          and r.get("stage") == stage and r.get("status") == "running")]
        items.append(meta_rec)
        self.save_index(items)

        try:
            folder = self.runs.execute(recipe, resume=resume_id)
            meta_rec["run_id"] = folder.name
            self._save_record_with_session(items, meta_rec, folder)
        except Exception as exc:
            meta_rec["status"] = "failed"
            meta_rec["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
            if meta_rec.get("run_id"):
                f = self.private_dir / meta_rec["run_id"] / "records" / f"{slug}.json"
                if f.is_file():
                    # A completed raw record failed a downstream check: extract what we can for audit, keep status failed
                    try:
                        from benchmarks.v3 import validation35
                        ext = list(validation35.extract(self.private_dir / meta_rec["run_id"]))
                        if ext:
                            meta_rec["session"] = ext[0][1]
                            meta_rec["valid"] = ext[0][1]["valid"]
                    except Exception:
                        pass
        items = [r for r in self.load_index() if not (r.get("slug") == slug and r.get("offset") == offset and r.get("stage") == stage)]
        items.append(meta_rec)
        self.save_index(items)
        return meta_rec


def load_serializable_index(path: Path) -> list[dict]:
    """Load session_index.json and also support raw session dicts persisted separately.

    campaign stores session dict inline under 'session' in JSON; index file can get
    large (a few MB), which is fine on local disk. This helper returns full dicts.
    """
    return json.loads(path.read_text(encoding="utf-8"))
