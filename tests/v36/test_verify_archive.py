"""Offline stdlib-only unit tests for tools/v36/verify_archive.py (E04F).

TDD first: written and run RED before tools/v36/verify_archive.py exists.
Uses only Python stdlib and in-memory fake parquet_reader injection:
- zero third-party imports (runs on clean checkout without pyarrow),
- zero subprocess/Popen invocations and zero child processes,
- hermetic temporary directories outside the repo, auto-cleaned,
- zero dependency on work/, .tools/, or datasets/ bundles.
"""
from __future__ import annotations

import contextlib
import copy
import csv
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from tools.v36 import verify_archive as va


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def to_lf(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


def all_crlf(b: bytes) -> bytes:
    return to_lf(b).replace(b"\n", b"\r\n")


class ArchiveVerifierTests(unittest.TestCase):
    def setUp(self):
        self._tmp_ctx = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp_ctx.name)
        self.addCleanup(self._tmp_ctx.cleanup)
        self.bundle = self.tmp / "bundle"
        self.repo_root = self.tmp / "repo"
        self._build_historical_fixture()

    def _build_historical_fixture(self):
        # Live synthetic calculator source files (for optional strict live-source mode).
        self.live_sources = {
            "alpha": b"# alpha synthetic source\n",
            "beta": b"# beta synthetic source\n",
        }
        for slug, content in self.live_sources.items():
            p = self.repo_root / "implementations" / slug / "calc.src"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)

        self.tables = {
            "languages": [
                {
                    "language": "alpha",
                    "source": "calc.src",
                    "source_sha256": sha256(self.live_sources["alpha"]),
                    "tests": 10,
                },
                {
                    "language": "beta",
                    "source": "calc.src",
                    "source_sha256": sha256(self.live_sources["beta"]),
                    "tests": 10,
                },
            ],
            "inventory352": [
                {"language": "alpha", "status": "Stable"},
                {"language": "beta", "status": "Stable"},
            ],
            "diagnostic352": [
                {"language": "alpha", "status": "Stable"},
                {"language": "beta", "status": "Stable"},
            ],
            "sample_metric": [
                {
                    "metric": "warm",
                    "value": 12.5,
                    "count": 3,
                    "flag": True,
                    "nullable_int": None,
                    "only_null": None,
                }
            ],
        }
        self.schemas = {
            "languages": {
                "language": "string",
                "source": "string",
                "source_sha256": "string",
                "tests": "int64",
            },
            "inventory352": {"language": "string", "status": "string"},
            "diagnostic352": {"language": "string", "status": "string"},
            "sample_metric": {
                "metric": "string",
                "value": "double",
                "count": "int64",
                "flag": "bool",
                "nullable_int": "int64",
                "only_null": "null",
            },
        }
        self.parquet_rel_to_rows = {}
        # Build historical exact byte images (pure CRLF for canonical text, exact mixed lines for 2 docs).
        self.historical_bytes = {}
        for k, rows in self.tables.items():
            jsonl_b = ("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)).encode("utf-8")
            self.historical_bytes[f"jsonl/{k}.jsonl"] = all_crlf(jsonl_b)
            buf = io.StringIO()
            cols = list(self.schemas[k].keys())
            w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow({c: ("" if r[c] is None else str(r[c])) for c in cols})
            self.historical_bytes[f"csv/{k}.csv"] = all_crlf(buf.getvalue().encode("utf-8"))
            self.historical_bytes[f"schemas/{k}.json"] = all_crlf(
                (json.dumps(self.schemas[k], sort_keys=True, indent=2) + "\n").encode("utf-8")
            )
            parq_bytes = b"\x00PARQ\x00" + k.encode("ascii") + b"\x00"
            self.historical_bytes[f"parquet/{k}.parquet"] = parq_bytes
            self.parquet_rel_to_rows[f"parquet/{k}.parquet"] = copy.deepcopy(rows)

        manifest_obj = {
            "version": "synthetic-test",
            "release": "LOCAL ONLY",
            "scientific_publication": False,
            "policy": "35f370bfc0e563bfee61dc4a38ac70237a58e99c3cfbe1285d85b504fe6e0879",
            "rows": {k: len(v) for k, v in self.tables.items()},
        }
        self.manifest_obj = manifest_obj
        self.historical_bytes["metadata/manifest.json"] = all_crlf(
            (json.dumps(manifest_obj, sort_keys=True, indent=2) + "\n").encode("utf-8")
        )
        # Two named mixed-EOL docs using default historical line positions (line 21 and line 8).
        meth_lines = [f"METHODOLOGY synthetic line {i}" for i in range(1, 21)] + ["Policy version 3.5.0 and trailing line"]
        meth_lf = ("\n".join(meth_lines) + "\n").encode("utf-8")
        self.historical_bytes["METHODOLOGY.md"] = va.reconstruct_text_bytes("METHODOLOGY.md", meth_lf)
        st_lines = [f"Stage notes line {i}" for i in range(1, 9)]
        st_lf = ("\n".join(st_lines) + "\n").encode("utf-8")
        self.historical_bytes["STATIC_STAGES_V35.md"] = va.reconstruct_text_bytes("STATIC_STAGES_V35.md", st_lf)

        self.sums = {rel: sha256(b) for rel, b in self.historical_bytes.items()}
        self.sums_bytes = (json.dumps(self.sums, indent=2, sort_keys=True) + "\n").encode("utf-8")
        self.sums_sha = sha256(self.sums_bytes)
        self.write_checkout("lf")

    def write_checkout(self, layout: str):
        if self.bundle.exists():
            import shutil
            shutil.rmtree(self.bundle)
        self.bundle.mkdir(parents=True, exist_ok=True)
        for rel in sorted(set(self.historical_bytes) | set(self.sums)):
            p = self.bundle / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if rel.endswith(".parquet"):
                p.write_bytes(self.historical_bytes[rel])
                continue
            lf_b = to_lf(self.historical_bytes[rel])
            if layout == "lf":
                out = lf_b
            elif layout == "crlf":
                out = lf_b.replace(b"\n", b"\r\n")
            elif layout == "random_mixed":
                parts = lf_b.split(b"\n")
                out = b"".join(
                    part + (b"" if i == len(parts) - 1 else (b"\r\n" if (i + 1) % 2 == 0 else b"\n"))
                    for i, part in enumerate(parts)
                )
            else:
                raise ValueError(layout)
            p.write_bytes(out)
        sums_p = self.bundle / "checksums" / "sha256.json"
        sums_p.parent.mkdir(parents=True, exist_ok=True)
        sums_p.write_bytes(self.sums_bytes)
        # Keep sums_sha consistent with self.sums (tests that mutate self.sums rebuild these).
        self.sums_bytes = (json.dumps(self.sums, indent=2, sort_keys=True) + "\n").encode("utf-8")
        self.sums_sha = sha256(self.sums_bytes)
        sums_p.write_bytes(self.sums_bytes)

    def fake_reader(self, path):
        key = pathlib.Path(path).relative_to(self.bundle).as_posix()
        return copy.deepcopy(self.parquet_rel_to_rows[key])

    def call_ok(self, layout=None, **overrides):
        if layout is not None:
            self.write_checkout(layout)
        kw = dict(
            expected_sums_sha256=self.sums_sha,
            mixed_crlf_lines=None,
            parquet_reader=self.fake_reader,
            expected_table_count=4,
            expected_language_rows=2,
            expected_inventory_unique=2,
            repo_root=self.repo_root,
            live_sources="report",
        )
        kw.update(overrides)
        if kw.get("mixed_crlf_lines") is None and "mixed_crlf_lines" not in overrides:
            kw["mixed_crlf_lines"] = dict(va.DEFAULT_MIXED_CRLF_LINES)
        return va.verify_bundle(self.bundle, **kw)

    # ------------------------------------------------------------------ positive tests
    def test_01_default_pins_match_frozen_v01_constants(self):
        # Canonical LF-normalized sums pin equals git blob bytes hash (checkout-EOL independent).
        self.assertEqual(va.PINNED_V01_SUMS_SHA256, "bfbf5f8d54f15bbbbf54c77ccf8e79061ebcfc2e8611b1efea6a91f568a83650")
        self.assertEqual(va.HISTORICAL_CRLF_SUMS_RAW_SHA256, "70c496bbbcba97641c9e1600f0e1ab36f7ecb1281126c3a0fb1de568289bb19e")
        self.assertNotEqual(va.PINNED_V01_SUMS_SHA256, va.HISTORICAL_CRLF_SUMS_RAW_SHA256)
        self.assertEqual(va.DEFAULT_MIXED_CRLF_LINES, {"METHODOLOGY.md": 21, "STATIC_STAGES_V35.md": 8})
        self.assertTrue(repr(va.ARCHIVE_VERIFIER_VERSION))

    def test_01b_sums_manifest_accepts_lf_crlf_mixed_layout_for_itself(self):
        # Write checkout in CRLF and random_mixed layouts: sha256.json itself has CRLF/mixed on disk
        # and still passes independent LF-normalized sums pin and 100% hash reconstruction.
        for layout in ("crlf", "random_mixed"):
            with self.subTest(layout=layout):
                res = self.call_ok(layout=layout)
                self.assertEqual(res["manifest_hashes_matched"], len(self.sums))

    def test_02_exact_91_style_hash_verification_passes_on_lf_crlf_random_mixed(self):
        for layout in ("lf", "crlf", "random_mixed"):
            with self.subTest(layout=layout):
                res = self.call_ok(layout=layout)
                self.assertTrue(res["ok"])
                self.assertEqual(res["manifest_hashes_matched"], len(self.sums))
                self.assertEqual(res["manifest_hashes_total"], len(self.sums))
                self.assertEqual(res["parquet_exact_sha256"], 4)
                self.assertEqual(res["sums_sha256"], self.sums_sha)

    def test_03_two_mixed_docs_reconstruct_to_exact_sums_hashes(self):
        self.write_checkout("lf")
        for rel, ln in (("METHODOLOGY.md", 21), ("STATIC_STAGES_V35.md", 8)):
            rec = va.reconstruct_text_bytes(rel, (self.bundle / rel).read_bytes())
            self.assertEqual(sha256(rec), self.sums[rel])
            self.assertEqual(rec.count(b"\r\n"), 1)
            # Line ln itself ends with \r\n
            lines = rec.split(b"\n")
            self.assertTrue(lines[ln - 1].endswith(b"\r"))

    # ------------------------------------------------------- mandatory pin and negative controls
    def test_04_missing_or_malformed_pinned_sums_hash_fails_closed(self):
        for bad in (None, "", "abc", "g" * 64, "A" * 64 + "x"):
            with self.subTest(bad=bad):
                with self.assertRaises(va.ArchiveVerificationError):
                    va.verify_bundle(self.bundle, expected_sums_sha256=bad, parquet_reader=self.fake_reader)

    def test_05_tamper_mixed_md_on_lf_layout_fails_and_cli_emits_no_pass(self):
        self.write_checkout("lf")
        p = self.bundle / "METHODOLOGY.md"
        b = p.read_bytes().replace(b"3.5.0", b"9.9.9")
        self.assertNotEqual(b, p.read_bytes())
        p.write_bytes(b)
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok(live_sources="report")
        # CLI default pin also refuses synthetic sums (never PASS on stdout)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = va.main([str(self.bundle)])
        self.assertNotEqual(rc, 0)
        self.assertNotIn("PASS", out.getvalue())
        self.assertIn("FAIL", err.getvalue())

    def test_06_arbitrary_md_and_manifest_nonrows_field_tamper_fail(self):
        # Arbitrary extra documented text file is in sums: write fixture, then edit it on disk -> hash fails
        extra_doc = "EXTRA_NOTES.md"
        self.historical_bytes[extra_doc] = all_crlf(b"Extra notes for unit fixture.\nMore lines.\n")
        self.sums[extra_doc] = sha256(self.historical_bytes[extra_doc])
        self.write_checkout("lf")
        ep = self.bundle / extra_doc
        ep.write_bytes(ep.read_bytes().replace(b"notes", b"Tampered"))
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()
        # Reset clean and tamper manifest.json non-rows field on disk WITHOUT updating sums -> hash fails
        self._build_historical_fixture()
        mp = self.bundle / "metadata" / "manifest.json"
        mp.write_bytes(mp.read_bytes().replace(b"35f370bfc0", b"35f370bfc1"))
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()

    def test_07_coordinated_parquet_jsonl_csv_tamper_plus_sums_update_fails_pinned_sums(self):
        # Edit one language field consistently across all 3 table formats AND update sums
        original_pin = self.sums_sha
        self.tables["languages"][0]["tests"] = 999
        rows = self.tables["languages"]
        self.parquet_rel_to_rows["parquet/languages.parquet"] = copy.deepcopy(rows)
        self._rewrite_table_text_files("languages")
        self.historical_bytes["parquet/languages.parquet"] = b"NEW_PARQUET_BYTES"
        self.sums["jsonl/languages.jsonl"] = sha256(self.historical_bytes["jsonl/languages.jsonl"])
        self.sums["csv/languages.csv"] = sha256(self.historical_bytes["csv/languages.csv"])
        self.sums["parquet/languages.parquet"] = sha256(b"NEW_PARQUET_BYTES")
        self.write_checkout("lf")
        # Caller keeps independent pin fixed -> must fail independent sums pin before trusting sums
        with self.assertRaises(va.ArchiveVerificationError) as ctx:
            self.call_ok(expected_sums_sha256=original_pin)
        self.assertIn("checksum manifest fails", str(ctx.exception))
        # And without overriding pin, default module pin also rejects synthetic sums
        with self.assertRaises(va.ArchiveVerificationError):
            va.verify_bundle(self.bundle, parquet_reader=self.fake_reader)

    def test_08_schema_int64_to_double_tamper_fails_exact_schema_hash(self):
        # Edit schema on disk WITHOUT touching sums; values 10 would still pass loose double type rules
        self.write_checkout("lf")
        sp = self.bundle / "schemas" / "languages.json"
        sc = json.loads(sp.read_text(encoding="utf-8"))
        sc["tests"] = "double"
        sc_lf = (json.dumps(sc, sort_keys=True, indent=2) + "\n").encode("utf-8")
        sp.write_bytes(to_lf(sc_lf))  # checkout LF layout
        with self.assertRaises(va.ArchiveVerificationError) as ctx:
            self.call_ok()
        self.assertIn("schemas/languages.json", str(ctx.exception))

    def test_09_unknown_schema_type_rejected_independently_with_repinned_sums(self):
        self.schemas["languages"]["tests"] = "nonexistent_type"
        self.historical_bytes["schemas/languages.json"] = all_crlf(
            (json.dumps(self.schemas["languages"], sort_keys=True, indent=2) + "\n").encode("utf-8")
        )
        self.sums["schemas/languages.json"] = sha256(self.historical_bytes["schemas/languages.json"])
        self.write_checkout("lf")
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()  # fresh expected_sums_sha256 computed by write_checkout

    def test_10_bool_rejected_for_int64_and_double_even_with_repinned_sums(self):
        self.tables["sample_metric"][0]["count"] = True  # True == 1 trap
        self.parquet_rel_to_rows["parquet/sample_metric.parquet"] = copy.deepcopy(self.tables["sample_metric"])
        self._rewrite_table_text_files("sample_metric")
        self._rebuild_all_sums()
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()

    def test_11_nonnull_value_in_null_only_column_rejected_with_repinned_sums(self):
        self.tables["sample_metric"][0]["only_null"] = "not null"
        self.parquet_rel_to_rows["parquet/sample_metric.parquet"] = copy.deepcopy(self.tables["sample_metric"])
        self._rewrite_table_text_files("sample_metric")
        self._rebuild_all_sums()
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()

    def test_12_manifest_rows_count_and_publication_flag_tamper_rejected_with_repinned_sums(self):
        for key, val in (("rows", {"languages": 1}), ("scientific_publication", True), ("release", "PUBLIC")):
            with self.subTest(key=key):
                self._build_historical_fixture()
                self.manifest_obj[key] = val
                if key == "rows":
                    self.manifest_obj["rows"] = {"languages": 1, "inventory352": 2, "diagnostic352": 2, "sample_metric": 1}
                self.historical_bytes["metadata/manifest.json"] = all_crlf(
                    (json.dumps(self.manifest_obj, sort_keys=True, indent=2) + "\n").encode("utf-8")
                )
                self.sums["metadata/manifest.json"] = sha256(self.historical_bytes["metadata/manifest.json"])
                self._rebuild_all_sums()
                with self.assertRaises(va.ArchiveVerificationError):
                    self.call_ok()

    def test_13_source_path_escape_rejected_with_repinned_sums_and_tables(self):
        self.tables["languages"][0]["source"] = "../../outside.txt"
        self.parquet_rel_to_rows["parquet/languages.parquet"] = copy.deepcopy(self.tables["languages"])
        self._rewrite_table_text_files("languages")
        self._rebuild_all_sums()
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()

    def test_14_noncanonical_sums_keys_rejected_even_with_matching_pin(self):
        for bad_key in ("../evil.txt", "sub\\file.txt", "/abs.txt", "sub/../x.txt"):
            with self.subTest(bad_key=bad_key):
                self.sums[bad_key] = "0" * 64
                self._rebuild_all_sums(rebuild_sums_from_table=False)
                with self.assertRaises(va.ArchiveVerificationError):
                    self.call_ok()

    def test_15_extra_and_missing_bundle_files_rejected(self):
        self.write_checkout("lf")
        (self.bundle / "unexpected.txt").write_text("extra", encoding="utf-8")
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()
        self.write_checkout("lf")
        (self.bundle / "csv" / "languages.csv").unlink()
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()

    def test_16_unknown_line_endings_bom_non_utf8_rejected(self):
        p = self.bundle / "METHODOLOGY.md"
        cases = {
            "lone_cr": b"alpha\rbeta\ngamma\r\n",
            "bom": b"\xef\xbb\xbf" + to_lf(self.historical_bytes["METHODOLOGY.md"]),
            "bad_utf8": to_lf(self.historical_bytes["METHODOLOGY.md"]) + b"\xff\xfe",
            "nul_byte": b"hello\x00world\n",
        }
        for name, blob in cases.items():
            with self.subTest(case=name):
                self.write_checkout("lf")
                p.write_bytes(blob)
                with self.assertRaises(va.ArchiveVerificationError):
                    self.call_ok()

    def test_17_unknown_or_out_of_range_mixed_eol_specs_fail_closed(self):
        self.write_checkout("lf")
        for spec in (
            {"UNKNOWN.md": 1},
            {"METHODOLOGY.md": 999},
            {"METHODOLOGY.md": 0},
            {"METHODOLOGY.md": True},
        ):
            with self.subTest(spec=spec):
                with self.assertRaises(va.ArchiveVerificationError):
                    self.call_ok(mixed_crlf_lines=spec)

    def test_18_parquet_binary_tamper_and_cross_table_checks_independently_enforced(self):
        # 1. Binary parquet byte tamper caught by raw sha
        self.write_checkout("lf")
        pp = self.bundle / "parquet" / "sample_metric.parquet"
        pp.write_bytes(pp.read_bytes() + b"X")
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()
        # 2. JSONL cell tamper with re-pinned sums (fake reader unchanged) caught by table equality
        self.write_checkout("lf")
        rows = copy.deepcopy(self.tables["languages"])
        rows[0]["tests"] = 777
        self.tables["languages"] = rows
        self.parquet_rel_to_rows["parquet/languages.parquet"] = copy.deepcopy(rows)
        self._rewrite_table_text_files("languages")  # updates jsonl/csv on disk from self.tables below
        # Make jsonl differ from parquet only (and update sums so hash checks pass)
        j_path = self.bundle / "jsonl" / "languages.jsonl"
        bad_j = all_crlf((json.dumps(rows[1], sort_keys=True) + "\n" + json.dumps(rows[0], sort_keys=True) + "\n").encode("utf-8"))
        j_path.write_bytes(to_lf(bad_j))
        self.sums["jsonl/languages.jsonl"] = sha256(bad_j)
        self._rebuild_all_sums(preserve_sums=True)
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok()

    def test_19_strict_vs_report_live_sources_and_limits(self):
        # Baseline strict live sources passes (synthetic live files match source_sha256)
        res_strict = self.call_ok(live_sources="strict")
        self.assertEqual(res_strict["live_source_matches"], 2)
        # Tamper one live source byte
        lp = self.repo_root / "implementations" / "alpha" / "calc.src"
        lp.write_bytes(b"# tampered live source\n")
        rep = self.call_ok(live_sources="report")
        self.assertTrue(rep["ok"], "default bundle integrity is separate from live sources")
        self.assertEqual(rep["live_source_matches"], 1)
        self.assertEqual(rep["live_source_mismatch_slugs"], ["alpha"])
        with self.assertRaises(va.ArchiveVerificationError):
            self.call_ok(live_sources="strict")
        # CLI --strict-live-sources returns non-zero without PASS on stdout
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = va.main(
                [str(self.bundle), "--repo-root", str(self.repo_root), "--strict-live-sources"],
                _test_overrides=self._test_cli_overrides(),
            )
        self.assertEqual(rc, 1)
        self.assertNotIn("PASS", out.getvalue())

    def test_20_symlink_in_bundle_rejected_via_mock(self):
        real_islink = pathlib.Path.is_symlink
        with mock.patch.object(pathlib.Path, "is_symlink", autospec=True, side_effect=lambda self_p: str(self_p).endswith("METHODOLOGY.md")):
            with self.assertRaises(va.ArchiveVerificationError):
                self.call_ok()

    def test_21_cli_success_output_deterministic_and_free_of_absolute_temp_paths(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = va.main(
                [str(self.bundle), "--repo-root", str(self.repo_root)],
                _test_overrides=self._test_cli_overrides(),
            )
        self.assertEqual(rc, 0, err.getvalue())
        stdout = out.getvalue()
        self.assertIn(f"V01_BUNDLE_HASHES EXACT_MANIFEST_MATCH matched={len(self.sums)}/{len(self.sums)}", stdout)
        self.assertIn("V01_BUNDLE_INTEGRITY PASS", stdout)
        self.assertIn("V01_LIVE_SOURCE_HASHES", stdout)
        self.assertNotIn(str(self.tmp), stdout)
        self.assertNotIn(str(self.tmp), err.getvalue())

    # ------------------------------------------------------------ test helper utilities
    def _rewrite_table_text_files(self, k):
        rows = self.tables[k]
        j_lf = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows).encode("utf-8")
        self.historical_bytes[f"jsonl/{k}.jsonl"] = all_crlf(j_lf)
        buf = io.StringIO()
        cols = list(self.schemas[k].keys())
        w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r[c] is None else str(r[c])) for c in cols})
        self.historical_bytes[f"csv/{k}.csv"] = all_crlf(buf.getvalue().encode("utf-8"))
        # write into bundle directly (preserving current checkout layout)
        (self.bundle / f"jsonl/{k}.jsonl").write_bytes(j_lf)
        (self.bundle / f"csv/{k}.csv").write_bytes(to_lf(self.historical_bytes[f"csv/{k}.csv"]))

    def _rebuild_all_sums(self, preserve_sums=False, rebuild_sums_from_table=False):
        if not preserve_sums and not rebuild_sums_from_table:
            # update sums from current on-disk materialized canonical hashes? Instead use historical_bytes
            for rel in list(self.sums.keys()):
                if rel in self.historical_bytes:
                    self.sums[rel] = sha256(self.historical_bytes[rel])
        self.sums_bytes = (json.dumps(self.sums, indent=2, sort_keys=True) + "\n").encode("utf-8")
        self.sums_sha = sha256(self.sums_bytes)
        (self.bundle / "checksums" / "sha256.json").write_bytes(self.sums_bytes)

    def _test_cli_overrides(self):
        return dict(
            expected_sums_sha256=self.sums_sha,
            mixed_crlf_lines=dict(va.DEFAULT_MIXED_CRLF_LINES),
            parquet_reader=self.fake_reader,
            expected_table_count=4,
            expected_language_rows=2,
            expected_inventory_unique=2,
        )


if __name__ == "__main__":
    unittest.main()
