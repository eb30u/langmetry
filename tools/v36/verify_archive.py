"""Strict, externally pinned, checkout-EOL-portable verifier for frozen datasets/v0.1-beta.

Purpose and trust boundary (E04F):
- Verifies the frozen v0.1-beta bundle's EXACT 91/91 historical manifest hashes across
  raw LF, raw CRLF and mixed LF/CRLF checkout layouts by deterministically reconstructing
  the original historical text byte layout and comparing SHA-256 to sums.
- The checksum manifest (checksums/sha256.json) is itself verified against an independently
  pinned SHA-256 of its LF-normalized bytes BEFORE any sums entry is trusted (raw sha256.json
  worktree hash was pure CRLF 70c496bb... while git blob LF is bfbf5f8d... — normalizing LF makes
  the pin checkout-EOL independent without changing a single JSON character). Never compute
  the expected pin from the bundle under test. CLI default pin is PINNED_V01_SUMS_SHA256.
- Enforces strict file-set membership, canonical relative POSIX keys, schema declaration
  values, per-row non-null types and null layout, Parquet<->JSONL row equality, CSV<->JSONL
  equality, manifest row counts and frozen provenance flags, privacy patterns and path
  containment. Any mismatch raises ArchiveVerificationError (CLI exit 1, NO PASS output).
- Separate from live source validation: bundle integrity does NOT prove live calculator
  sources match historical source_sha256. Optional live_sources='strict' gates on exact
  raw-byte equality (EOL-sensitive); default 'report' reports it only as informational data.

Dependency model:
- Module top-level imports are stdlib only. `pyarrow` is imported lazily ONLY when the
  caller does not inject `parquet_reader`. Hermetic unit tests inject a fake reader and
  run 100% stdlib-only with zero child processes and no work/ or .tools/ dependencies.
- Live sources mode launches NO calculator, compiler, git or process: it only reads bytes
  from `implementations/<slug>/<source>` under `repo_root`.

What this does NOT prove (see docs/v36/REPRODUCTION.md section 5.4):
- Historical source hash provenance in git (e.g. pre-fix icon c3181f9e... only exists at
  commit 2187a482... whereas post-fix icon is a different blob). Proving a source hash
  belongs to a historical commit requires a separate read-only git object lookup at that
  named commit; it is deliberately outside this pure-filesystem module.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import pathlib
import platform
import re
import sys
from pathlib import PurePosixPath

ARCHIVE_VERIFIER_VERSION = "1.0.0"
# Pinned SHA-256 of LF-normalized checksums/sha256.json bytes (git blob content hash, EOL-independent).
PINNED_V01_SUMS_SHA256 = "bfbf5f8d54f15bbbbf54c77ccf8e79061ebcfc2e8611b1efea6a91f568a83650"
# Historical raw worktree (pure CRLF) sha256.json hash — informational provenance only, never required on LF hosts.
HISTORICAL_CRLF_SUMS_RAW_SHA256 = "70c496bbbcba97641c9e1600f0e1ab36f7ecb1281126c3a0fb1de568289bb19e"
DEFAULT_MIXED_CRLF_LINES = {"METHODOLOGY.md": 21, "STATIC_STAGES_V35.md": 8}
SUPPORTED_SCHEMA_TYPES = frozenset({"bool", "int64", "double", "string", "null"})
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
LONE_CR_RE = re.compile(rb"\r(?!\n)")

_PRIVACY_RE = re.compile(
    r"(?i)(?:[a-z]:[\\/](?:users|polycalc|windows)|/home/|/mnt/[a-z]/|sk-[A-Za-z0-9]{20,}|ghp_\w{20,}|Bearer [\w.-]{16,})"
)


class ArchiveVerificationError(ValueError):
    """Raised on any bundle, provenance, layout or strict live-source verification failure."""


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _to_lf_strict(raw: bytes) -> bytes:
    """Validate text layout and normalize CRLF/LF to LF; fail closed on unknown layouts."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ArchiveVerificationError("unknown text layout: UTF-8 BOM present")
    if b"\x00" in raw:
        raise ArchiveVerificationError("unknown text layout: NUL byte present")
    if LONE_CR_RE.search(raw):
        raise ArchiveVerificationError("unknown line-ending layout: lone CR not part of CRLF")
    norm = raw.replace(b"\r\n", b"\n")
    try:
        norm.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ArchiveVerificationError(f"unknown text layout: invalid UTF-8 ({exc})") from exc
    return norm


def reconstruct_text_bytes(rel: str, raw: bytes, mixed_crlf_lines: dict | None = None) -> bytes:
    """Reconstruct exact historical text bytes for a manifest text file.

    - Default layout: all line endings CRLF (matches 69 canonical text files in sums).
    - For paths listed in `mixed_crlf_lines` (default DEFAULT_MIXED_CRLF_LINES):
      LF everywhere except CRLF on the given 1-based line number (21 for METHODOLOGY.md,
      8 for STATIC_STAGES_V35.md).
    Input raw bytes may be in LF, CRLF or any mixture of LF/CRLF over the same line text.
    """
    m_map = DEFAULT_MIXED_CRLF_LINES if mixed_crlf_lines is None else mixed_crlf_lines
    norm = _to_lf_strict(raw)
    m = m_map.get(rel)
    if m is None:
        return norm.replace(b"\n", b"\r\n")
    if type(m) is not int or m < 1:
        raise ArchiveVerificationError(f"invalid mixed-EOL line spec for {rel}: {m!r}")
    parts = norm.split(b"\n")
    # parts[:-1] are lines carrying a line terminator; parts[-1] is remainder (b"" when LF-terminated)
    n_terminated = len(parts) - 1
    if m > n_terminated:
        raise ArchiveVerificationError(
            f"mixed-EOL line {m} out of range for {rel} ({n_terminated} terminated lines)"
        )
    out = bytearray()
    for j, part in enumerate(parts[:-1], start=1):
        out.extend(part)
        out.extend(b"\r\n" if j == m else b"\n")
    out.extend(parts[-1])
    return bytes(out)


def _is_canonical_rel(rel) -> bool:
    if not isinstance(rel, str) or not rel:
        return False
    if "\\" in rel or ":" in rel or rel.startswith("/"):
        return False
    if any(part in ("", ".", "..") for part in rel.split("/")):
        return False
    return PurePosixPath(rel).as_posix() == rel and not PurePosixPath(rel).is_absolute()


def _type_ok_nonnull(val, t: str) -> bool:
    if val is None:
        return True  # flat v0.1 schema maps declare non-null base types; null placement checked vs Parquet
    if t == "bool":
        return type(val) is bool
    if t == "int64":
        return type(val) is int
    if t == "double":
        return type(val) in (int, float)
    if t == "string":
        return type(val) is str
    return False  # includes "null" type and any unknown type (unknown types rejected earlier too)


def _default_parquet_reader(path):
    import pyarrow.parquet as pq  # lazy import: unit tests inject fake reader, never need pyarrow

    return pq.read_table(path).to_pylist()


def _privacy_ok(text: str, rel: str, private_tokens: list[str]) -> None:
    low = text.lower()
    if any(tok in low for tok in private_tokens):
        raise ArchiveVerificationError(f"private host/user token pattern in {rel}")
    if _PRIVACY_RE.search(text):
        raise ArchiveVerificationError(f"checker privacy regex matched in {rel}")


def verify_bundle(
    bundle_dir,
    *,
    expected_sums_sha256: str | None = None,
    mixed_crlf_lines: dict | None = None,
    parquet_reader=None,
    expected_table_count: int = 20,
    expected_language_rows: int = 90,
    expected_inventory_unique: int = 30,
    expected_release: str = "LOCAL ONLY",
    repo_root=None,
    live_sources: str = "report",
) -> dict:
    """Verify bundle integrity; raise ArchiveVerificationError on ANY failed gate.

    expected_sums_sha256 is mandatory (64-hex independently pinned SHA-256 of the
    LF-normalized bytes of `checksums/sha256.json` — EOL-independent JSON byte content).
    No default is taken from the bundle itself.
    """
    if not isinstance(expected_sums_sha256, str) or not HEX64_RE.fullmatch(expected_sums_sha256.lower()):
        raise ArchiveVerificationError("expected_sums_sha256 must be an independently pinned 64-hex string (canonical LF-normalized sums bytes)")
    if live_sources not in ("none", "report", "strict"):
        raise ArchiveVerificationError(f"unknown live_sources mode: {live_sources!r}")

    bundle = pathlib.Path(bundle_dir)
    if not bundle.is_dir() or bundle.is_symlink():
        raise ArchiveVerificationError("bundle path is missing or a symlink")

    m_spec = DEFAULT_MIXED_CRLF_LINES if mixed_crlf_lines is None else mixed_crlf_lines
    if not isinstance(m_spec, dict):
        raise ArchiveVerificationError("mixed_crlf_lines must be a dict")

    sums_path = bundle / "checksums" / "sha256.json"
    if not sums_path.is_file() or sums_path.is_symlink():
        raise ArchiveVerificationError("checksums/sha256.json missing or symlink")
    sums_raw = sums_path.read_bytes()
    sums_norm_lf = _to_lf_strict(sums_raw)
    actual_sums_sha = _sha256(sums_norm_lf)
    if actual_sums_sha != expected_sums_sha256.lower():
        raise ArchiveVerificationError(
            f"checksum manifest fails independent LF-normalized pin: expected {expected_sums_sha256}, got {actual_sums_sha}"
        )
    try:
        sums = json.loads(sums_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveVerificationError(f"checksum manifest invalid JSON: {exc}") from exc
    if not isinstance(sums, dict) or not sums:
        raise ArchiveVerificationError("checksum manifest must be a non-empty dict")

    for rel in sums:
        if not _is_canonical_rel(rel):
            raise ArchiveVerificationError(f"non-canonical or escaping manifest key: {rel!r}")
    for k in m_spec:
        if k not in sums:
            raise ArchiveVerificationError(f"mixed-EOL spec names file not in manifest: {k}")

    all_entries = list(bundle.rglob("*"))
    if any(p.is_symlink() for p in all_entries):
        raise ArchiveVerificationError("symlink found inside bundle tree")
    actual_files = {p.relative_to(bundle).as_posix() for p in all_entries if p.is_file()} - {"checksums/sha256.json"}
    if set(sums) != actual_files:
        missing = sorted(set(sums) - actual_files)[:5]
        extra = sorted(actual_files - set(sums))[:5]
        raise ArchiveVerificationError(f"bundle file set differs from manifest (missing={missing}, extra={extra})")
    for req_dir in ("csv", "jsonl", "parquet", "schemas", "metadata"):
        if not (bundle / req_dir).is_dir():
            raise ArchiveVerificationError(f"required bundle layout directory missing: {req_dir}")

    # 1) Exact 91/91 reconstructed historical SHA-256 verification against pinned sums.
    matched = 0
    parq_exact = 0
    hash_failures = []
    text_decoded = {}
    private_tokens = [s.lower() for s in (platform.node(), os.environ.get("USERNAME", "")) if s and len(s) > 3]
    for rel in sorted(sums):
        raw = (bundle / rel).read_bytes()
        expected_h = sums[rel]
        if not isinstance(expected_h, str) or not HEX64_RE.fullmatch(expected_h):
            hash_failures.append(f"{rel}:invalid-expected-hash")
            continue
        if rel.endswith(".parquet"):
            actual_h = _sha256(raw)
            if actual_h == expected_h:
                parq_exact += 1
        else:
            rec = reconstruct_text_bytes(rel, raw, m_spec)
            actual_h = _sha256(rec)
            if actual_h == expected_h:
                text_decoded[rel] = rec.decode("utf-8")
            # Privacy checks run on original decoded content regardless of EOL layout
            try:
                decoded_text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ArchiveVerificationError(f"non-UTF-8 text in {rel}") from exc
            _privacy_ok(decoded_text, rel, private_tokens)
        if actual_h == expected_h:
            matched += 1
        else:
            hash_failures.append(rel)
    if hash_failures:
        raise ArchiveVerificationError(
            f"manifest hash mismatches on {len(hash_failures)}/{len(sums)} files: {hash_failures[:12]}"
        )

    # 2) Strict schema, manifest, row and cross-format checks (all schema/manifest text already hash-locked).
    schemas = {}
    for p in sorted((bundle / "schemas").glob("*.json")):
        try:
            sc = json.loads(p.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ArchiveVerificationError(f"invalid schema JSON {p.name}: {exc}") from exc
        if not isinstance(sc, dict) or not sc:
            raise ArchiveVerificationError(f"empty or non-dict schema: {p.name}")
        for col, t in sc.items():
            if t not in SUPPORTED_SCHEMA_TYPES:
                raise ArchiveVerificationError(f"unknown schema type in {p.name} column {col}: {t!r}")
        schemas[p.stem] = sc

    data = {}
    for p in sorted((bundle / "jsonl").glob("*.jsonl")):
        rows = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ArchiveVerificationError(f"non-object rows in {p.name}")
        data[p.stem] = rows

    reader = parquet_reader if parquet_reader is not None else _default_parquet_reader
    parq_tables = {}
    parq_stems = []
    for rel in sorted(r for r in sums if r.endswith(".parquet")):
        stem = pathlib.Path(rel).stem
        parq_stems.append(stem)
        rows = reader(bundle / rel)
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ArchiveVerificationError(f"parquet reader returned non-dict rows for {rel}")
        parq_tables[stem] = rows

    if (
        len(data) != expected_table_count
        or set(data) != set(schemas)
        or set(data) != set(parq_tables)
        or sorted(parq_stems) != sorted(set(parq_stems))
    ):
        raise ArchiveVerificationError(
            f"table/schema/parquet set or count mismatch (tables={len(data)}, expected={expected_table_count})"
        )

    total_rows = 0
    for k, rows in data.items():
        sc = schemas[k]
        prows = parq_tables[k]
        if len(rows) != len(prows):
            raise ArchiveVerificationError(f"row count mismatch between JSONL and Parquet in {k}")
        for i, r in enumerate(rows):
            pr = prows[i]
            if set(r.keys()) != set(sc.keys()) or set(pr.keys()) != set(sc.keys()):
                raise ArchiveVerificationError(f"schema key set mismatch in {k} row {i}")
            for col, t in sc.items():
                if not _type_ok_nonnull(r[col], t) or not _type_ok_nonnull(pr[col], t):
                    raise ArchiveVerificationError(f"value type mismatch in {k}.{col} row {i} (schema {t})")
        if prows != rows:
            raise ArchiveVerificationError(f"jsonl != hash-verified parquet rows: {k}")
        csv_p = bundle / "csv" / f"{k}.csv"
        with csv_p.open(encoding="utf-8", newline="") as fh:
            reader_csv = csv.DictReader(fh)
            if reader_csv.fieldnames is None or set(reader_csv.fieldnames) != set(sc.keys()):
                raise ArchiveVerificationError(f"csv header field set mismatch in {k}")
            csv_rows = list(reader_csv)
        if csv_rows != [{key: "" if v is None else str(v) for key, v in r.items()} for r in rows]:
            raise ArchiveVerificationError(f"csv != jsonl rows: {k}")
        total_rows += len(rows)

    manifest_p = bundle / "metadata" / "manifest.json"
    try:
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveVerificationError(f"invalid metadata/manifest.json: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("rows") != {k: len(v) for k, v in data.items()}:
        raise ArchiveVerificationError("manifest rows map does not match table row counts")
    if manifest.get("release") != expected_release:
        raise ArchiveVerificationError(f"unexpected manifest release status: {manifest.get('release')!r}")
    if manifest.get("scientific_publication") is not False:
        raise ArchiveVerificationError("manifest scientific_publication must be False for frozen v0.1")

    for k in ("inventory352", "diagnostic352"):
        if k not in data:
            raise ArchiveVerificationError(f"required table missing: {k}")
        langs = [r.get("language") for r in data[k]]
        if len(set(langs)) != expected_inventory_unique or not all(r.get("status") == "Stable" for r in data[k]):
            raise ArchiveVerificationError(f"{k} fails unique/Stable invariant")

    if "languages" not in data or len(data["languages"]) != expected_language_rows:
        raise ArchiveVerificationError("languages table missing or unexpected row count")
    root_dir = pathlib.Path(repo_root).resolve() if repo_root is not None else bundle.resolve().parents[1]
    impl_root = (root_dir / "implementations").resolve()

    live_matches = 0
    live_mismatches = []
    for r in data["languages"]:
        slug = r.get("language")
        src = r.get("source")
        if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug):
            raise ArchiveVerificationError(f"malformed language slug in languages table: {slug!r}")
        if not _is_canonical_rel(src):
            raise ArchiveVerificationError(f"non-canonical or escaping source path for {slug}: {src!r}")
        expected_base = (impl_root / slug).resolve()
        target = (expected_base / src).resolve()
        if not target.is_relative_to(expected_base) or not target.is_relative_to(impl_root):
            raise ArchiveVerificationError(f"source path escapes implementations for {slug}: {src!r}")
        if live_sources != "none":
            lp = root_dir / "implementations" / slug / src
            raw_src = lp.read_bytes() if lp.is_file() and not lp.is_symlink() else None
            src_h = _sha256(raw_src) if raw_src is not None else None
            if src_h == r.get("source_sha256"):
                live_matches += 1
            else:
                live_mismatches.append(slug)
    if live_sources == "strict" and live_mismatches:
        raise ArchiveVerificationError(
            f"strict live source hash check failed on {len(live_mismatches)} slugs: {sorted(live_mismatches)[:15]}"
        )

    n_total = len(sums)
    n_live_total = len(data["languages"])
    return {
        "ok": True,
        "verifier_version": ARCHIVE_VERIFIER_VERSION,
        "sums_sha256": actual_sums_sha,
        "manifest_hashes_matched": matched,
        "manifest_hashes_total": n_total,
        "parquet_exact_sha256": parq_exact,
        "tables_checked": len(data),
        "total_rows_checked": total_rows,
        "schemas_checked": len(schemas),
        "live_sources_mode": live_sources,
        "live_sources_checked": live_sources != "none",
        "live_sources_total": n_live_total if live_sources != "none" else 0,
        "live_source_matches": live_matches if live_sources != "none" else 0,
        "live_source_mismatch_slugs": sorted(live_mismatches),
    }


def main(argv=None, _test_overrides: dict | None = None) -> int:
    """CLI entry point. Returns 0 on pass, 1 on verification failure (no PASS on stdout on failure).

    `_test_overrides` is strictly a unit-test dependency-injection hook (in-process fake
    parquet_reader / tiny synthetic table counts); never set by normal CLI invocation.
    """
    parser = argparse.ArgumentParser(
        description="Verify frozen v0.1-beta archive with independently pinned sums and exact 91/91 reconstructed hashes."
    )
    parser.add_argument("bundle", help="Path to v0.1-beta bundle directory (e.g. datasets/v0.1-beta)")
    parser.add_argument("--repo-root", default=None, help="Repository root containing implementations/ (default inferred)")
    parser.add_argument("--expected-sums-sha256", default=PINNED_V01_SUMS_SHA256, help="Independently pinned SHA-256 of LF-normalized checksums/sha256.json bytes")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--strict-live-sources", action="store_true", help="Also fail unless all 90 live source files byte-match source_sha256")
    mode.add_argument("--no-live-sources", action="store_true", help="Skip informational live source hash comparison entirely")
    args = parser.parse_args(argv)

    live_mode = "strict" if args.strict_live_sources else ("none" if args.no_live_sources else "report")
    kw = dict(
        expected_sums_sha256=args.expected_sums_sha256,
        parquet_reader=None,
        expected_table_count=20,
        expected_language_rows=90,
        expected_inventory_unique=30,
        repo_root=args.repo_root,
        live_sources=live_mode,
    )
    if _test_overrides:
        kw.update(_test_overrides)
        if "live_sources" not in _test_overrides:
            kw["live_sources"] = live_mode

    try:
        res = verify_bundle(args.bundle, **kw)
    except Exception as exc:  # never catch BaseException (KeyboardInterrupt/SystemExit propagate)
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    n_m = res["manifest_hashes_matched"]
    n_t = res["manifest_hashes_total"]
    print(
        f"V01_BUNDLE_HASHES EXACT_MANIFEST_MATCH matched={n_m}/{n_t} "
        f"sums_sha256_verified={res['sums_sha256'][:12]} parquet_exact={res['parquet_exact_sha256']}"
    )
    print(
        f"V01_BUNDLE_INTEGRITY PASS tables={res['tables_checked']} schemas={res['schemas_checked']} "
        f"rows={res['total_rows_checked']} csv_jsonl_parquet_equal=True strict_schema_and_manifest=True "
        f"(bundle bytes only; not live calculator sources)"
    )
    if res["live_sources_checked"]:
        live_n = res["live_source_matches"]
        live_tot = res["live_sources_total"]
        mism = res["live_source_mismatch_slugs"]
        label = "STRICT_GATE_PASSED" if live_n == live_tot and live_mode == "strict" else "informational_only"
        print(
            f"V01_LIVE_SOURCE_HASHES mode={live_mode} "
            f"status={label} matches={live_n}/{live_tot} mismatches={len(mism)} slugs={mism[:10]}"
        )
    else:
        print("V01_LIVE_SOURCE_HASHES mode=none (not checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
