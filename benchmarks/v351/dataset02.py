"""Build and verify datasets/v0.2-beta (CSV, JSONL, Parquet, schemas, checksums).

All tables are flat (scalar values only: str/int/float/bool/None). The verifier
checks sha256 manifest, Parquet==JSONL and CSV==JSONL consistency, per-field
schema types, metadata row counts, and strict privacy patterns over all text
files. It NEVER touches datasets/v0.1-beta and has no website-overwrite mode.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PRIVACY_RES = [
    re.compile(r"(?i)(?<![A-Za-z0-9])[a-z]:[\\/]"),
    re.compile(r"(?i)/(?:home|mnt|users|root)/"),
    re.compile(r"\\\\[A-Za-z0-9_.-]+\\"),
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"ghp_\w{16,}"),
    re.compile(r"Bearer [\w.-]{12,}"),
]


def privacy_violations(text: str) -> list[str]:
    bad = []
    for rx in PRIVACY_RES:
        m = rx.search(text)
        if m:
            bad.append(m.group(0)[:40])
    node = platform.node()
    if node and len(node) > 3 and re.search(re.escape(node), text, re.I):
        bad.append("hostname")
    uname = os.environ.get("USERNAME", "")
    if uname and len(uname) > 2 and re.search(re.escape(uname), text, re.I):
        bad.append("username")
    return bad


CTRL_RX = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_ctrl(s: str) -> str:
    return CTRL_RX.sub("", str(s))


def _clean_val(v):
    if isinstance(v, str):
        return strip_ctrl(v)
    return v


def _write_lf(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def sanitize_text(s, max_len: int = 220) -> str:
    if s is None:
        return None
    t = strip_ctrl(str(s))
    # Replace Windows drive paths and Unix absolute home/mnt/user paths
    t = re.sub(r"(?i)(?<![A-Za-z0-9])[a-z]:[\\/][^\s\"'\)\],;]*", "<path>", t)
    t = re.sub(r"(?i)/(?:home|mnt|users|root)/[^\s\"'\)\],;]*", "<path>", t)
    t = re.sub(r"\\\\[A-Za-z0-9_.-]+\\[^\s\"'\)\],;]*", "<path>", t)
    t = re.sub(r"(?i)sk-[A-Za-z0-9]{8,}|ghp_\w{8,}|Bearer [\w.-]+", "<redacted>", t)
    uname = os.environ.get("USERNAME", "")
    if uname and len(uname) > 2:
        t = re.sub(re.escape(uname), "<user>", t, flags=re.I)
    node = platform.node()
    if node and len(node) > 3:
        t = re.sub(re.escape(node), "<host>", t, flags=re.I)
    t = " ".join(t.split())
    return t[:max_len] if max_len else t


def clean_version(banner, prefixes=()) -> str:
    if not isinstance(banner, str) or not banner.strip():
        return "unspecified"
    m = re.search(r"(?<![\d.])\d+(?:\.\d+){1,3}(?![\d.])", banner)
    if m:
        return m.group(0)
    m2 = re.search(r"\b\d+\b", banner)
    return m2.group(0) if m2 else "unspecified"


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _type_ok(val, allowed) -> bool:
    if val is None:
        return "null" in allowed
    if "boolean" in allowed and isinstance(val, bool):
        return True
    if isinstance(val, bool):
        return False
    if "integer" in allowed and isinstance(val, int):
        return True
    if "number" in allowed and isinstance(val, (int, float)) and math.isfinite(val):
        return True
    if "string" in allowed and isinstance(val, str):
        return True
    return False


def _json_schema_for(props: dict) -> dict:
    mapping = {
        "string": {"type": "string"},
        "integer": {"type": "integer"},
        "number": {"type": "number"},
        "boolean": {"type": "boolean"},
        "null": {"type": "null"},
    }
    out = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object", "properties": {}}
    for k, allowed in props.items():
        types = [mapping[t]["type"] for t in allowed]
        out["properties"][k] = {"type": types if len(types) > 1 else types[0]}
    return out


def write_bundle(out: Path, tables: dict, manifest_meta: dict, schemas: dict, extra_files: dict | None = None) -> None:
    """Write a bundle atomically into `out` (must not already exist)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stage_parent = out.parent

    # Strip control characters (incl. NUL) from all string cells first so CSV
    # is plain text and hashes match across platforms after git checkout.
    for name, rows in tables.items():
        for r in rows:
            for k, v in list(r.items()):
                r[k] = _clean_val(v)
    for rel, content in (extra_files or {}).items():
        if isinstance(content, str):
            extra_files[rel] = strip_ctrl(content)

    # Validate types and privacy before writing anything
    for name, rows in tables.items():
        props = schemas[name]
        for i, r in enumerate(rows):
            if set(r.keys()) != set(props.keys()):
                raise ValueError(f"{name} row {i} keys mismatch schema")
            for k, allowed in props.items():
                if not _type_ok(r[k], allowed):
                    raise ValueError(f"{name} row {i} field {k} value {r[k]!r} not of type {allowed}")
            txt = json.dumps(r, ensure_ascii=False)
            pv = privacy_violations(txt)
            if pv:
                raise AssertionError(f"privacy violation in table {name} row {i}: {pv}")

    with tempfile.TemporaryDirectory(dir=str(stage_parent), prefix=".build-") as tmp:
        stage = Path(tmp) / out.name
        for sub in ("csv", "jsonl", "parquet", "metadata", "schemas", "checksums"):
            (stage / sub).mkdir(parents=True)

        for name, rows in tables.items():
            props = schemas[name]
            cols = list(props.keys())
            # JSONL
            with (stage / "jsonl" / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            # CSV (None -> "", booleans -> str(b) to match checker str(value))
            with (stage / "csv" / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
                w.writeheader()
                for r in rows:
                    w.writerow({k: ("" if r[k] is None else str(r[k])) for k in cols})
            # Parquet (explicit schema so all-None columns keep intended type)
            fields = []
            for c in cols:
                allowed = props[c]
                non_null = [t for t in allowed if t != "null"]
                primary = non_null[0]
                if primary == "integer":
                    t = pa.int64()
                elif primary == "number":
                    t = pa.float64()
                elif primary == "boolean":
                    t = pa.bool_()
                else:
                    t = pa.string()
                fields.append((c, t))
            schema_pa = pa.schema(fields)
            arr_cols = {}
            for c in cols:
                t = dict(schema_pa)[c].type if False else schema_pa.field(c).type
                vals = []
                for r in rows:
                    v = r[c]
                    if v is None:
                        vals.append(None)
                    elif str(t) in ("double", "float"):
                        vals.append(float(v))
                    elif str(t).startswith("int"):
                        vals.append(int(v))
                    else:
                        vals.append(v)
                arr_cols[c] = pa.array(vals, type=t)
            pq.write_table(pa.Table.from_pydict(arr_cols, schema=schema_pa), stage / "parquet" / f"{name}.parquet", compression="zstd")
            # Schema JSON (LF)
            _write_lf(stage / "schemas" / f"{name}.json",
                      json.dumps(_json_schema_for(props), indent=2) + "\n")

        for rel, content in (extra_files or {}).items():
            p = stage / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                text = content.decode("utf-8")
            else:
                text = str(content)
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            data = text.encode("utf-8")
            pv = privacy_violations(text)
            if pv:
                raise AssertionError(f"privacy violation in extra file {rel}: {pv}")
            p.write_bytes(data)

        manifest = dict(manifest_meta)
        manifest["tables"] = {k: len(v) for k, v in tables.items()}
        _write_lf(stage / "metadata" / "manifest.json", json.dumps(manifest, indent=2) + "\n")
        sums = {
            p.relative_to(stage).as_posix(): _sha(p)
            for p in sorted(stage.rglob("*"))
            if p.is_file()
        }
        _write_lf(stage / "checksums" / "sha256.json", json.dumps(sums, indent=2) + "\n")
        stage.rename(out)


def verify_bundle(base: Path, write_check: bool = True) -> dict:
    import pyarrow.parquet as pq

    base = Path(base)
    sums = json.loads((base / "checksums" / "sha256.json").read_text(encoding="utf-8"))
    expected_files = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()} - {"checksums/sha256.json"}
    assert set(sums) == expected_files, f"checksum file set mismatch: {len(sums)} vs {len(expected_files)}"
    for rel, h in sums.items():
        assert _sha(base / rel) == h, f"sha256 mismatch for {rel}"

    # Privacy across all text files (csv/jsonl/json/md)
    for p in base.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".csv", ".json", ".jsonl", ".md"):
            pv = privacy_violations(p.read_text(encoding="utf-8-sig"))
            assert not pv, f"privacy violation in {p.name}: {pv}"

    manifest = json.loads((base / "metadata" / "manifest.json").read_text(encoding="utf-8"))
    jsonl_tables = {}
    for p in sorted((base / "jsonl").glob("*.jsonl")):
        rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        jsonl_tables[p.stem] = rows
        # Parquet equality
        pq_rows = pq.read_table(base / "parquet" / (p.stem + ".parquet")).to_pylist()
        assert pq_rows == rows, f"parquet != jsonl for {p.stem}"
        # CSV equality
        with (base / "csv" / (p.stem + ".csv")).open(encoding="utf-8", newline="") as fh:
            csv_rows = list(csv.DictReader(fh))
        assert csv_rows == [{k: ("" if v is None else str(v)) for k, v in r.items()} for r in rows], f"csv != jsonl for {p.stem}"
        # Schema types
        schema = json.loads((base / "schemas" / (p.stem + ".json")).read_text(encoding="utf-8"))
        allowed_props = {k: tuple(v["type"] if isinstance(v["type"], list) else [v["type"]]) for k, v in schema["properties"].items()}
        for r in rows:
            assert set(r.keys()) == set(allowed_props.keys()), f"schema key mismatch in {p.stem}"
            for k, allowed in allowed_props.items():
                assert _type_ok(r[k], allowed), f"type mismatch in {p.stem}.{k}: {r[k]!r} vs {allowed}"

    assert manifest.get("tables") == {k: len(v) for k, v in jsonl_tables.items()}, "manifest table counts mismatch"
    return {"ok": True, "files": len(sums), "tables": len(jsonl_tables),
            "rows": sum(len(v) for v in jsonl_tables.values())}


def build_dataset(out: Path, repo_root: Path = ROOT, work_dir: Path | None = None) -> dict:
    """Assemble v0.2-beta tables from registry, evidence and campaign index."""
    from benchmarks.v3 import validation35, measurement, runs, science
    from benchmarks.v351 import stats35, campaign as camp
    import subprocess
    import pyarrow  # noqa: F401

    repo_root = Path(repo_root)
    work_dir = Path(work_dir) if work_dir is not None else (repo_root / "work" / "v351")
    priv_dir = work_dir / "private"
    old_priv = runs.PRIVATE
    runs.PRIVATE = priv_dir
    try:
        head_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_root, text=True).strip()
        plan_info = json.loads((work_dir / "stage_plan.json").read_text(encoding="utf-8"))
        screen_map = json.loads((work_dir / "screen_results.json").read_text(encoding="utf-8"))
        idx = json.loads((work_dir / "session_index.json").read_text(encoding="utf-8")) if (work_dir / "session_index.json").is_file() else []
        from scripts.update_progress import compute_progress
        progress, _warn = compute_progress()
        prog_map = {r["id"]: r for r in progress["languages"]}

        reg_raw = json.loads((repo_root / "registry" / "languages.json").read_text(encoding="utf-8"))
        reg_list = reg_raw["languages"]
        name2slug = {}
        for e in reg_list:
            name2slug[e["name"].lower()] = e["slug"]
            name2slug[e["slug"].lower()] = e["slug"]
            for a in (e.get("aliases") or []):
                name2slug.setdefault(a.lower(), e["slug"])
        cv = json.loads((repo_root / "registry" / "correctness-v35.json").read_text(encoding="utf-8"))
        legacy_raw = json.loads((repo_root / "benchmarks" / "results" / "correctness.json").read_text(encoding="utf-8"))["languages"]
        if isinstance(legacy_raw, dict):
            legacy_raw = list(legacy_raw.values())
        legacy_by_slug = {}
        for r in legacy_raw:
            if r.get("status") != "passed":
                continue
            s = name2slug.get(str(r["language"]).lower())
            if not s:
                for k, v in name2slug.items():
                    if k.startswith(str(r["language"]).lower()):
                        s = v
                        break
            if s:
                legacy_by_slug[s] = r

        # Manifest slugs
        meta_paths = sorted((repo_root / "implementations").glob("*/meta.json"))
        metas = {json.loads(p.read_text(encoding="utf-8-sig"))["slug"]: json.loads(p.read_text(encoding="utf-8-sig")) for p in meta_paths}

        def is_core_bytes(meta):
            total = 0
            # core = main source file (role core per adapters.inventory for meta['source'])
            return (repo_root / "implementations" / meta["slug"] / meta["source"]).stat().st_size

        # Determine per-language final session group: the latest stage in participation order
        stage_order = ["A", "B", "C", "F"]
        slug_last_stage = {}
        for rec in idx:
            slug = rec["slug"]
            st = rec.get("stage", "F")
            if st in stage_order:
                if slug not in slug_last_stage or stage_order.index(st) > stage_order.index(slug_last_stage[slug]):
                    slug_last_stage[slug] = st

        final_sessions_map = {}
        for slug in metas:
            final_sessions_map[slug] = camp.select_latest_per_offset(idx, slug)

        # ---------------- languages table ----------------
        lang_rows = []
        manifest_slugs = set(metas)
        for e in reg_list:
            s = e["slug"]
            m = metas.get(s)
            scr = screen_map.get(s) or {}
            in_cv = s in cv
            legacy_p = s in legacy_by_slug and legacy_by_slug[s].get("status") == "passed"
            suite = "v3.5" if in_cv else ("legacy" if legacy_p else "none")
            c_passed = True if in_cv else (True if legacy_p else None)
            lang_rows.append({
                "id": e.get("id", s),
                "slug": s,
                "name": e["name"],
                "classification": e.get("classification", "unclassified"),
                "registry_status": e.get("status", "planned"),
                "implementation_manifest": 1 if m else 0,
                "has_implementation_dir": s in manifest_slugs,
                "correctness_suite": suite,
                "correctness_passed": c_passed,
                "v35_tests": cv[s]["tests"] if in_cv else None,
                "source_sha256": (hashlib.sha256((repo_root / "implementations" / s / m["source"]).read_bytes()).hexdigest() if m else None),
                "native_sandbox_eligible": scr.get("eligible") if m else None,
                "screen_reason": sanitize_text(scr.get("reason")) if m else None,
                "source_commit": head_commit,
            })

        # ---------------- implementations & correctness tables ----------------
        impl_rows = []
        corr_rows = []
        runtime_rows = []
        compiler_rows = []
        for s in sorted(metas):
            m = metas[s]
            src_p = repo_root / "implementations" / s / m["source"]
            scr = screen_map.get(s) or {}
            in_cv = s in cv
            v35_ok = bool(cv[s]["passed"]) if in_cv else None
            leg = legacy_by_slug.get(s)
            leg_ok = bool(leg.get("status") == "passed") if leg else None
            src_bytes = src_p.stat().st_size
            tot_bytes = sum((repo_root / "implementations" / s / f).stat().st_size for f in (m.get("source_files") or [m["source"]]) if (repo_root / "implementations" / s / f).is_file())
            impl_rows.append({
                "language": s,
                "name": m["language"],
                "classification": prog_map.get(s, {}).get("classification", "unclassified"),
                "implementation_version": m.get("implementation_version"),
                "source": m["source"],
                "source_files_json": json.dumps(m.get("source_files") or [m["source"]]),
                "source_sha256": hashlib.sha256(src_p.read_bytes()).hexdigest(),
                "meta_sha256": hashlib.sha256((repo_root / "implementations" / s / "meta.json").read_bytes()).hexdigest(),
                "main_source_bytes": src_bytes,
                "source_total_bytes": tot_bytes,
                "core_bytes": src_bytes,
                "build_command_json": json.dumps(m["build"][0]) if m.get("build") else None,
                "run_command_json": json.dumps(m["run"][0]) if m.get("run") else None,
                "compiler_name": (m.get("compiler") or {}).get("name"),
                "compiler_version_declared": str((m.get("compiler") or {}).get("version") or "unknown"),
                "compiler_kind": (m.get("compiler") or {}).get("kind"),
                "license": m.get("license") or "unspecified",
                "tools": ", ".join(m.get("toolchain") or []),
                "native_sandbox_eligible": scr.get("eligible") if scr else None,
                "persistent_supported_screen": scr.get("persistent_supported") if scr else None,
                "screen_reason": sanitize_text(scr.get("reason")),
                "v35_passed": v35_ok,
                "legacy_passed": leg_ok,
                "source_commit": head_commit,
            })
            if in_cv:
                r = cv[s]
                corr_rows.append({
                    "language": s, "suite": "v3.5", "passed": bool(r["passed"]),
                    "tests_total": r["tests"], "tests_passed": r["tests"] - len(r.get("failures") or []),
                    "static_checks": r.get("static"), "randomized_checks": r.get("randomized"),
                    "seed": r.get("seed"), "meta_sha256": r.get("meta_sha256"),
                    "transcript_sha256": r.get("transcript_sha256"),
                    "source_sha256": r.get("sources", {}).get(m["source"], hashlib.sha256(src_p.read_bytes()).hexdigest()),
                    "failures_count": len(r.get("failures") or []),
                    "evidence_ref": f"work/v35/evidence/{s} (transcript sha256 {r['transcript_sha256'][:16]}...)",
                })
            elif leg:
                tp = int(leg.get("passed") or 0)
                corr_rows.append({
                    "language": s, "suite": "legacy", "passed": bool(leg.get("status") == "passed"),
                    "tests_total": int(leg.get("tests_total") or tp), "tests_passed": tp,
                    "static_checks": None, "randomized_checks": None,
                    "seed": None, "meta_sha256": None, "transcript_sha256": None,
                    "source_sha256": None, "failures_count": int(leg.get("failed") or 0) + int(leg.get("timeouts") or 0),
                    "evidence_ref": "benchmarks/results/correctness.json (legacy report)",
                })
            comp = m.get("compiler") or {}
            compiler_rows.append({
                "language": s,
                "compiler_name": comp.get("name"),
                "declared_version": str(comp.get("version") or "unknown"),
                "kind": comp.get("kind"),
            })
            runtime_rows.append({
                "language": s,
                "runtime_tokens": ", ".join(m.get("toolchain") or []),
                "run_executable": (m["run"][0][0] if m.get("run") else None),
                "native_sandbox_eligible": scr.get("eligible") if scr else None,
            })

        # ---------------- validation, stage_validation, measurements, raw_samples ----------------
        metric_order = sorted(validation35.KEYS)
        v35_info = {m["metric"]: m for m in stats35.USER_METRICS}

        def rows_from_sessions(sessions, label_key, label_val):
            out_val = []
            out_meas = []
            out_raw = []
            for key in metric_order:
                g = validation35.grade(key, sessions, replay=(key in validation35.REPLAY))
                info = v35_info.get(key, {"user_group": key, "unit": ""})
                raw_vals = [v for s in sessions for v in s["samples"].get(key, [])]
                st = stats35.describe_samples(raw_vals, metric=key, unit=info["unit"]) if all(isinstance(v, (int, float)) for v in raw_vals) else stats35.describe_samples([], metric=key, unit=info["unit"])
                r_common = {
                    label_key: label_val, "metric": key, "user_group": info["user_group"], "unit": info["unit"],
                    "status": g["status"], "method": g["method"], "n": g["n"], "sessions": g["sessions"],
                    "mean": st["mean"] if not sessions or g["mean"] is not None else None,
                    "median": st["median"], "p50": st["p50"], "p95": st["p95"], "p99": st["p99"],
                    "minimum": st["minimum"], "maximum": st["maximum"], "iqr": st["iqr"],
                    "mad": st["mad"], "mad_scaled": st["mad_scaled"], "cv": st["cv"],
                    "max_cv_within": g["max_cv"], "between_cv": g["between_cv"],
                    "ci_low": None, "ci_high": None, "ci_status": "unavailable",
                    "collect_next": bool(g["collect_next"]), "publish": False,
                    "reasons": sanitize_text(g["reasons"], 300) or "", "warnings": sanitize_text(g["warnings"], 300) or "",
                    "policy_sha256": g["policy_sha256"], "protocol": g["protocol"],
                    "reporting_version": "3.5.1", "evidence": g["evidence"],
                }
                # Match validation35.grade: Invalid rows expose no timing summary numbers
                # (raw values remain preserved in raw_samples for audit).
                if g["mean"] is None or g["status"] == "Invalid":
                    for fld in ("mean", "median", "p50", "p95", "p99", "minimum", "maximum",
                                "iqr", "mad", "mad_scaled", "cv", "max_cv_within", "between_cv"):
                        r_common[fld] = None
                out_val.append(r_common)

            # Descriptive measurements (13 graded + incremental_ms, user_ms, system_ms)
            extra_metrics = [
                ("incremental_ms", "Build time (incremental command run)", "ms", False),
                ("user_ms", "CPU user time (replay)", "ms", False),
                ("system_ms", "CPU system time (replay)", "ms", False),
            ]
            graded_status = {r["metric"]: r["status"] for r in out_val}
            for key in metric_order + [e[0] for e in extra_metrics]:
                info = v35_info.get(key, {})
                em = next((e for e in extra_metrics if e[0] == key), None)
                group_name = info.get("user_group") or (em[1] if em else key)
                unit = info.get("unit") or (em[2] if em else "")
                raw_vals = []
                for s in sessions:
                    if key in s["samples"]:
                        raw_vals.extend(s["samples"][key])
                st = stats35.describe_samples(raw_vals, metric=key, unit=unit)
                if em is not None and sessions:
                    st["validation_status_note"] = None
                vs = graded_status.get(key, "Unsupported" if not raw_vals and key == "incremental_ms" else ("Unavailable" if not raw_vals else "Experimental"))
                out_meas.append({
                    "metric_row_key": f"{label_val}:{key}" if label_key == "series" else f"{label_val}:{key}",
                    "label": label_val,
                    "metric": key, "user_group": group_name, "unit": unit,
                    "validation_status": vs,
                    "n": st["n"], "mean": st["mean"], "median": st["median"], "p50": st["p50"],
                    "p95": st["p95"], "p99": st["p99"], "minimum": st["minimum"], "maximum": st["maximum"],
                    "iqr": st["iqr"], "mad": st["mad"], "mad_scaled": st["mad_scaled"], "cv": st["cv"],
                    "ci_low": None, "ci_high": None, "ci_status": "unavailable",
                    "assumptions": st["assumptions"],
                })
                for s in sessions:
                    vals = s["samples"].get(key, [])
                    for j, v in enumerate(vals):
                        if isinstance(v, (int, float)) and math.isfinite(v):
                            out_raw.append({
                                "session_id": s["id"], "rotation": s.get("_rotation"),
                                "metric": key, "sample_index": j, "value": float(v),
                                "source_pass": "replay" if key in validation35.REPLAY else "timed_or_check",
                            })
            return out_val, out_meas, out_raw

        # Map session offsets from idx for raw samples rotation field
        rot_by_sid = {}
        for rec in idx:
            if rec.get("status") == "complete" and isinstance(rec.get("session"), dict):
                rot_by_sid[rec["session"]["id"]] = rec.get("offset")
        for s in metas:
            for sess in final_sessions_map[s]:
                sess["_rotation"] = rot_by_sid.get(sess["id"])

        val_rows = []
        stage_val_rows = []
        meas_rows = []
        raw_rows = []
        for s in sorted(metas):
            v_out, m_out, r_out = rows_from_sessions(final_sessions_map[s], "series", "final")
            for r in v_out:
                r["language"] = s
            for r in m_out:
                r["language"] = s
                r.pop("label", None)
                r.pop("metric_row_key", None)
            for r in r_out:
                r["language"] = s
            val_rows.extend(v_out)
            meas_rows.extend(m_out)
            raw_rows.extend(r_out)
            # stage progression rows for every stage where slug participated
            for st in stage_order:
                st_sessions = camp.select_stage_sessions(idx, s, st)
                if st_sessions:
                    sv, _mo, _ro = rows_from_sessions(st_sessions, "stage", st)
                    for r in sv:
                        r["language"] = s
                        r["panel_size"] = len(plan_info.get("panels", {}).get(st, [])) or len(st_sessions)
                    stage_val_rows.extend(sv)
            # Populate incremental_ms/user_ms/system_ms from private records for measurement rows
            if final_sessions_map[s]:
                extra_vals = {"incremental_ms": [], "user_ms": [], "system_ms": []}
                for rec in idx:
                    if rec.get("status") != "complete":
                        continue
                    sess_id = rec.get("session", {}).get("id")
                    if sess_id not in {x["id"] for x in final_sessions_map[s]}:
                        continue
                    folder = priv_dir / rec["folder"]
                    rfile = folder / "records" / f"{s}.json"
                    if rfile.is_file():
                        raw_rec = runs.bounded(rfile)["record"]
                        mvals = measurement.metrics(raw_rec, {"mode": "standard", "seed": 1500, "size": 10000, "samples": 30, "maximum": 30, "warmup": 3, "repeats": 5})
                        for k in extra_vals:
                            extra_vals[k].extend(mvals.get(k, {}).get("raw", []))
                for mr in meas_rows:
                    if mr["language"] == s and mr["metric"] in extra_vals:
                        d = stats35.describe_samples(extra_vals[mr["metric"]], metric=mr["metric"], unit=mr["unit"])
                        for fld in ("n", "mean", "median", "p50", "p95", "p99", "minimum", "maximum", "iqr", "mad", "mad_scaled", "cv"):
                            mr[fld] = d[fld]
                        if d["n"] == 0:
                            mr["validation_status"] = "Unsupported" if mr["metric"] == "incremental_ms" else "Unavailable"

        # sessions table (all recorded Standard sessions, failed and complete)
        sess_rows = []
        for rec in idx:
            sess = rec.get("session") or {}
            folder_name = rec.get("folder") or rec.get("run_id")
            obs = []
            if folder_name:
                rfile = priv_dir / folder_name / "records" / f"{rec['slug']}.json"
                if rfile.is_file():
                    try:
                        raw_rec = runs.bounded(rfile)["record"]
                        obs = raw_rec.get("observations") or []
                    except Exception:
                        obs = []
            freqs = [o.get("mhz") for o in obs if isinstance(o, dict) and o.get("mhz")]
            loads = [o.get("load") for o in obs if isinstance(o, dict) and o.get("load") is not None]
            sess_rows.append({
                "language": rec["slug"], "stage": rec.get("stage"),
                "rotation": rec.get("offset"), "status": rec.get("status"),
                "session_id": sess.get("id"), "cohort": sess.get("cohort") or rec.get("cohort"),
                "evidence": sess.get("evidence") or rec.get("evidence"),
                "policy_sha256": sess.get("policy") or rec.get("policy"),
                "valid": sess.get("valid") if "valid" in sess else rec.get("valid"),
                "clock_ok": sess.get("clock") if "clock" in sess else rec.get("clock"),
                "started_utc": rec.get("started_utc"), "finished_utc": rec.get("finished_utc"),
                "timing_warnings": " | ".join(sess.get("timing") or rec.get("timing_warnings") or []),
                "resource_warnings": " | ".join(sess.get("resource") or rec.get("resource_warnings") or []),
                "endpoint_mhz_min": min(freqs) if freqs else None,
                "endpoint_mhz_max": max(freqs) if freqs else None,
                "endpoint_load_max": max(loads) if loads else None,
                "error_note": (sanitize_text(rec.get("error"), 160) if rec.get("error") else None),
            })

        # Clean any non-private strings that accidentally contain backslash paths
        for r in sess_rows:
            if r.get("error_note") and privacy_violations(r["error_note"]):
                r["error_note"] = "session failed structural or measurement validation (see private logs)"

        # environments table (host hardware, static facts)
        from benchmarks.v2 import adapters as adp
        h = adp.host()
        import psutil
        batt = None
        try:
            b = psutil.sensors_battery()
            if b is not None:
                batt = bool(b.power_plugged)
        except Exception:
            pass
        env_rows = [{
            "os_system": platform.system(), "os_release": platform.release(),
            "os_version": platform.version(), "machine": platform.machine(),
            "cpu_model": h.get("cpu_model") or platform.processor() or "unknown",
            "cpu_logical": psutil.cpu_count(logical=True),
            "cpu_physical": psutil.cpu_count(logical=False),
            "total_ram_bytes": psutil.virtual_memory().total,
            "python_version": platform.python_version(),
            "pyarrow_version": __import__("pyarrow").__version__,
            "collector_version": "3.4.0", "policy_version": "3.5.0",
            "policy_sha256": validation35.POLICY,
            "power_ac_connected": batt,
            "sandbox": "temporary-directory",
        }]

        tables = {
            "languages": lang_rows,
            "implementations": impl_rows,
            "correctness_results": corr_rows,
            "validation": val_rows,
            "stage_validation": stage_val_rows,
            "measurements": meas_rows,
            "raw_samples": raw_rows,
            "sessions": sess_rows,
            "runtimes": runtime_rows,
            "compilers": compiler_rows,
            "environments": env_rows,
        }
        schemas = {k: infer_schema(rows) for k, rows in tables.items()}
        # Allow empty stage_validation if zero: ensure schema from reference when empty
        if not tables["stage_validation"]:
            schemas["stage_validation"] = dict(schemas["validation"])
            # Remove series-specific field differences via explicit keys
        # Build canonical schemas explicitly to avoid inference gaps on all-None columns
        schemas = canonical_schemas()

        meta = dict(
            version="0.2-beta",
            release="LOCAL ONLY - PENDING RIGHTS AND USER RELEASE AUTHORIZATION",
            protocol_reporting="3.5.1",
            admission_policy_version="3.5.0",
            policy_sha256=validation35.POLICY,
            source_commit=plan_info.get("source_commit") or head_commit,
            export_head_commit=head_commit,
            preregistration_sha256=plan_info.get("preregistration_sha256"),
            scientific_publication=False,
            verified_metric_promotions=False,
            independent_reproduction=False,
            frozen_v01_untouched=True,
        )
        md_files = make_markdown_docs(meta, tables)
        extra = {
            "registry/languages.json": json.dumps(reg_raw, indent=2, ensure_ascii=False) + "\n",
            "registry/progress_summary.json": json.dumps(progress["counts"], indent=2) + "\n",
        }
        extra.update(md_files)
        write_bundle(Path(out), tables, meta, schemas, extra)
        return verify_bundle(Path(out))
    finally:
        runs.PRIVATE = old_priv


def infer_schema(rows):
    props = {}
    if not rows:
        return props
    for k in rows[0].keys():
        types = set()
        for r in rows:
            v = r[k]
            if v is None:
                types.add("null")
            elif isinstance(v, bool):
                types.add("boolean")
            elif isinstance(v, int):
                types.add("integer")
            elif isinstance(v, float):
                types.add("number")
            else:
                types.add("string")
        props[k] = tuple(sorted(types))
    return props


def canonical_schemas():
    """Explicit per-table column -> allowed types (all columns consistent)."""
    S = {}
    S["languages"] = {
        "id": ("string",), "slug": ("string",), "name": ("string",), "classification": ("string",),
        "registry_status": ("string",), "implementation_manifest": ("integer",), "has_implementation_dir": ("boolean",),
        "correctness_suite": ("string",), "correctness_passed": ("boolean", "null"), "v35_tests": ("integer", "null"),
        "source_sha256": ("string", "null"), "native_sandbox_eligible": ("boolean", "null"),
        "screen_reason": ("string", "null"), "source_commit": ("string",),
    }
    S["implementations"] = {
        "language": ("string",), "name": ("string",), "classification": ("string",),
        "implementation_version": ("string", "null"), "source": ("string",), "source_files_json": ("string",),
        "source_sha256": ("string",), "meta_sha256": ("string",), "main_source_bytes": ("integer",),
        "source_total_bytes": ("integer",), "core_bytes": ("integer",), "build_command_json": ("string", "null"),
        "run_command_json": ("string", "null"), "compiler_name": ("string", "null"),
        "compiler_version_declared": ("string",), "compiler_kind": ("string", "null"), "license": ("string",),
        "tools": ("string",), "native_sandbox_eligible": ("boolean", "null"),
        "persistent_supported_screen": ("boolean", "null"), "screen_reason": ("string", "null"),
        "v35_passed": ("boolean", "null"), "legacy_passed": ("boolean", "null"), "source_commit": ("string",),
    }
    S["correctness_results"] = {
        "language": ("string",), "suite": ("string",), "passed": ("boolean",), "tests_total": ("integer",),
        "tests_passed": ("integer",), "static_checks": ("integer", "null"), "randomized_checks": ("integer", "null"),
        "seed": ("integer", "null"), "meta_sha256": ("string", "null"), "transcript_sha256": ("string", "null"),
        "source_sha256": ("string", "null"), "failures_count": ("integer",), "evidence_ref": ("string",),
    }
    vcols = {
        "language": ("string",), "metric": ("string",), "user_group": ("string",), "unit": ("string",),
        "status": ("string",), "method": ("string",), "n": ("integer",), "sessions": ("integer",),
        "mean": ("number", "null"), "median": ("number", "null"), "p50": ("number", "null"),
        "p95": ("number", "null"), "p99": ("number", "null"), "minimum": ("number", "null"),
        "maximum": ("number", "null"), "iqr": ("number", "null"), "mad": ("number", "null"),
        "mad_scaled": ("number", "null"), "cv": ("number", "null"), "max_cv_within": ("number", "null"),
        "between_cv": ("number", "null"), "ci_low": ("number", "null"), "ci_high": ("number", "null"),
        "ci_status": ("string",), "collect_next": ("boolean",), "publish": ("boolean",),
        "reasons": ("string",), "warnings": ("string",), "policy_sha256": ("string", "null"),
        "protocol": ("string",), "reporting_version": ("string",), "evidence": ("string",),
    }
    S["validation"] = {"series": ("string",), **vcols}
    S["stage_validation"] = {"stage": ("string",), **vcols, "panel_size": ("integer",)}

    mcols = {
        "language": ("string",), "metric": ("string",), "user_group": ("string",), "unit": ("string",),
        "validation_status": ("string",), "n": ("integer",), "mean": ("number", "null"),
        "median": ("number", "null"), "p50": ("number", "null"), "p95": ("number", "null"),
        "p99": ("number", "null"), "minimum": ("number", "null"), "maximum": ("number", "null"),
        "iqr": ("number", "null"), "mad": ("number", "null"), "mad_scaled": ("number", "null"),
        "cv": ("number", "null"), "ci_low": ("number", "null"), "ci_high": ("number", "null"),
        "ci_status": ("string",), "assumptions": ("string",),
    }
    S["measurements"] = mcols
    S["raw_samples"] = {
        "language": ("string",), "session_id": ("string",), "rotation": ("integer", "null"),
        "metric": ("string",), "sample_index": ("integer",), "value": ("number",), "source_pass": ("string",),
    }
    S["sessions"] = {
        "language": ("string",), "stage": ("string",), "rotation": ("integer",), "status": ("string",),
        "session_id": ("string", "null"), "cohort": ("string", "null"), "evidence": ("string", "null"),
        "policy_sha256": ("string", "null"), "valid": ("boolean", "null"), "clock_ok": ("boolean", "null"),
        "started_utc": ("string", "null"), "finished_utc": ("string", "null"),
        "timing_warnings": ("string",), "resource_warnings": ("string",),
        "endpoint_mhz_min": ("number", "null"), "endpoint_mhz_max": ("number", "null"),
        "endpoint_load_max": ("number", "null"), "error_note": ("string", "null"),
    }
    S["runtimes"] = {
        "language": ("string",), "runtime_tokens": ("string",), "run_executable": ("string", "null"),
        "native_sandbox_eligible": ("boolean", "null"),
    }
    S["compilers"] = {
        "language": ("string",), "compiler_name": ("string", "null"), "declared_version": ("string",), "kind": ("string", "null"),
    }
    S["environments"] = {
        "os_system": ("string",), "os_release": ("string",), "os_version": ("string",), "machine": ("string",),
        "cpu_model": ("string",), "cpu_logical": ("integer",), "cpu_physical": ("integer",),
        "total_ram_bytes": ("integer",), "python_version": ("string",), "pyarrow_version": ("string",),
        "collector_version": ("string",), "policy_version": ("string",), "policy_sha256": ("string",),
        "power_ac_connected": ("boolean", "null"), "sandbox": ("string",),
    }
    return S


def make_markdown_docs(meta, tables):
    counts = {k: len(v) for k, v in tables.items()}
    counts_md = "\n".join(f"| `{k}` | {v} |" for k, v in counts.items())
    status_counts = {}
    for r in tables["validation"]:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
    st_md = "\n".join(f"| `{k}` | {v} |" for k, v in sorted(status_counts.items()))

    common_hdr = (
        f"Source commit (measurement baseline): `{meta['source_commit']}`\n"
        f"Export HEAD commit: `{meta['export_head_commit']}`\n"
        f"Admission policy: `3.5.0` (`{meta['policy_sha256']}`)\n"
        f"Pre-registration SHA-256: `{meta['preregistration_sha256']}`\n"
        f"Release status: `{meta['release']}`\n"
    )
    card = f"""# Dataset Card — Polycalc v0.2-beta

{common_hdr}
## Summary
Descriptive, local checkpoint dataset for the Polycalc V3.5.1 milestone-100
benchmark campaign. Includes language registry snapshot, implementation
metadata, unified V3.5/legacy correctness records, per-metric admission
decisions (graded by frozen `validation35.py` policy 3.5.0), stage progression
(5 / 15 / 30 / Full), descriptive latency/throughput/resource/build/size
summaries, and all retained raw measurement samples per session.

## Row counts
{counts_md}

## Validation status distribution (final per-language validation)
{st_md}

## Intended use and non-goals
Intended for local descriptive inspection and reproducibility auditing.
**Not** a scientific performance ranking. `Verified` and `Independently
Reproduced` statuses are never self-assigned here. Scientific publication,
public rankings, and public release are No-Go without separate review and
explicit user authorization.

## Limitations
- Single machine, Windows native Standard sessions; WSL-only implementations
  are not pooled into native performance metrics (`Unavailable`).
- Process-tree RSS/CPU replay metrics are uncalibrated and remain at best
  `Experimental` per policy 3.5.0. Cold startup and clean build have one
  observation per session and stay `Insufficient Evidence` by policy.
- Inferential confidence intervals are `null` (`ci_status="unavailable"`);
  report empirical ranges, IQR and MAD. No outlier removal was performed.
- Runtime/compiler licenses are mostly `unspecified`; rights review is open.
"""
    dict_lines = []
    for tname, sc in canonical_schemas().items():
        dict_lines.append(f"\n### `{tname}` ({len(tables[tname])} rows)\n")
        dict_lines.append("| Column | Types | Description |")
        dict_lines.append("|---|---|---|")
        for col, types in sc.items():
            dict_lines.append(f"| `{col}` | {', '.join(types)} | field `{col}` of `{tname}` |")
    dictionary = f"""# Data Dictionary — Polycalc v0.2-beta

{common_hdr}
All tables are flat (scalar columns only). Every table is exported to
`csv/<name>.csv`, `jsonl/<name>.jsonl` and `parquet/<name>.parquet` with a JSON
Schema at `schemas/<name>.json`. Missing values are `null` in JSONL/Parquet and
empty string in CSV — **missingness is never measured zero**.

Notable fields:
- `validation.status` / `stage_validation.status`: graded only by frozen
  `validation35.py` policy 3.5.0 (`Unavailable`, `Unsupported`, `Invalid`,
  `Insufficient Evidence`, `Experimental`, `Stable`).
- `validation.p50` equals `median` (type-7 quantile); `p95`, `p99` are type-7
  interpolated empirical quantiles. `cv` is sample `stdev/mean` (`ddof=1`).
  `mad` is unscaled median absolute deviation; `mad_scaled = 1.4826 * mad`.
- `measurements` additionally includes ungraded descriptive rows
  (`incremental_ms`, `user_ms`, `system_ms`) and its `validation_status` mirrors
  the graded status where graded (never an admission upgrade).
- `raw_samples` contains every retained raw sample value per session for each
  graded metric (no filtering or outlier trimming). In `validation` and
  `stage_validation`, rows with `status = Invalid` expose `null` summary numbers
  (matching frozen policy `mean=None`); their raw values stay in `raw_samples`.
{''.join(dict_lines)}
"""
    method = f"""# Methodology — Polycalc v0.2-beta (V3.5.1)

{common_hdr}
See bundled `PRE_REGISTRATION_V351.md` (exact pre-registration text frozen
before Standard timing sessions ran) for full predeclared gates and rules.

- Collector: `benchmarks/v3/runs.py` + `benchmarks/v2/engine.py` (collector 3.4.0),
  Standard mode `config(mode="standard", seed=1500)`: 3 warm launches, 30 warm
  launches (`maximum=30`, no early stop), 5 L1–L8 repeats, size 10000, one paired
  resource/CPU replay pass per session with 20 ms tree polling.
- Three independent Standard sessions per language at rotations 0, 2, 4, each
  run in an isolated fresh temporary directory per `runs.execute` plan.
- Per-metric admission: `benchmarks/v3/validation35.py` (`grade`) unchanged,
  with policy SHA-256 `{meta['policy_sha256']}`.
- Statistics: `benchmarks/v351/stats35.py` (type-7 quantiles, unscaled MAD,
  sample CV). All raw samples retained.
"""
    lim = f"""# Limitations — Polycalc v0.2-beta

{common_hdr}
- No Verified or Independently Reproduced metrics exist in this bundle; none
  were automated.
- Cold startup and clean build times are `Insufficient Evidence` under frozen
  policy 3.5.0 (one observation per session); descriptive values are reported
  with `n` equal to actual session observations only.
- Host power/clock frequency drift and background load above policy thresholds
  downgrade affected timing metrics to `Experimental` (not `Invalid` unless
  clock/integrity fails); consult `validation.reasons`, `validation.warnings`
  and `sessions.endpoint_mhz_min/max`.
- Memory and CPU metrics come from sampled process-tree replay (20 ms interval)
  and are uncalibrated; short peaks and child lifetimes between polls can be
  missed; `conhost.exe` and shared pages can affect tree sums.
- WSL-only tools are not measured in native Windows timing; their timed metrics
  are `Unavailable`. Sandbox-ineligible implementations have `screen_reason`
  recorded in `implementations`.
- Unlicensed or `unspecified` implementation licenses require rights review
  before public distribution.
"""
    repro = f"""# Reproducibility — Polycalc v0.2-beta

{common_hdr}
## Verify bundle integrity (offline, no benchmark runs)

```powershell
py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta
```

This verifies all SHA-256 checksums, CSV/JSONL/Parquet equality, schema types,
row counts, and privacy patterns. It never overwrites `v0.1-beta` or website files.

## Re-run correctness audit

```powershell
py -3.12 -B scripts/validate_manifests.py
py -3.12 -B tests/verify_v35.py --audit
py -3.12 -B scripts/update_progress.py --check
```

## Re-run benchmark campaign

Requires the local toolchains in `.tools/` (not in Git) and sourcing the repo-local
`env.ps1` in a local PowerShell session (do not export local absolute paths into
published files). Standard
sessions run sequentially through `benchmarks/v351/campaign.py` over
`runs.execute` into `work/v351/private/` (gitignored, private; contains local
temporary paths). Raw numeric samples and validation decisions are exported in
this bundle without those private paths.
"""
    readme = f"""# Polycalc Dataset v0.2-beta (LOCAL ONLY)

{common_hdr}
Milestone-100 V3.5.1 descriptive benchmark and correctness dataset.

- Read `DATASET_CARD.md`, `DATA_DICTIONARY.md`, `METHODOLOGY.md`, `LIMITATIONS.md`.
- Tables in `csv/`, `jsonl/`, `parquet/`, schemas in `schemas/`, checksums in
  `checksums/sha256.json`, curated registry snapshot in `registry/`.
- Verify with `py -3.12 -B scripts/check_beta02.py datasets/v0.2-beta`.
- Historical `datasets/v0.1-beta` is preserved unchanged and separate.
"""
    prereg_path = ROOT / "docs" / "v351" / "PRE_REGISTRATION_V351.md"
    extra = {
        "README.md": readme,
        "DATASET_CARD.md": card,
        "DATA_DICTIONARY.md": dictionary,
        "METHODOLOGY.md": method,
        "LIMITATIONS.md": lim,
        "REPRODUCIBILITY.md": repro,
    }
    if prereg_path.is_file():
        extra["PRE_REGISTRATION_V351.md"] = prereg_path.read_text(encoding="utf-8")
    return extra
