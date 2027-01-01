"""Offline unit tests for the D04P portable static-metrics collector.

All fixtures are tiny synthetic files created in temporary directories. No
implementation source, toolchain, compiler, calculator, network or subprocess is
executed. Optional Pygments behavior is tested through a deterministic fake
lexer backend so the suite runs with or without Pygments installed.
"""
from __future__ import annotations

import hashlib
import io
import json
import platform
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from tools.v36 import static_metrics as sm


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeBackend:
    """Minimal lexer backend matching PygmentsBackend's tokenize protocol."""

    name = "pygments"

    def __init__(self, tokens=None, *, available=True, version="9.9.9", reason=None,
                 lexer_name="Lua", raise_error=None):
        self.tokens = list(tokens or [])
        self.available = available
        self.version = version
        self.reason = reason
        self.lexer_name = lexer_name
        self.raise_error = raise_error
        self.calls = []

    def tokenize(self, alias, expected_name, text):
        self.calls.append((alias, expected_name, text))
        if self.raise_error is not None:
            raise self.raise_error
        return self.lexer_name, list(self.tokens)


def write_impl(root: Path, slug: str, meta: dict, files: dict):
    folder = root / "implementations" / slug
    folder.mkdir(parents=True, exist_ok=True)
    meta_bytes = (json.dumps(meta, indent=2) + "\n").encode("utf-8")
    (folder / "meta.json").write_bytes(meta_bytes)
    for rel, data in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return meta_bytes


def jsonl_row(slug: str, meta_bytes: bytes, files: dict, primary: str) -> dict:
    raw = files[primary]
    return {
        "language": slug,
        "implementation_version": "1.0.0",
        "source_commit": "0" * 40,
        "source_sha256": sha256(raw),
        "meta_sha256": sha256(meta_bytes),
        "main_source_bytes": len(raw),
        "source_total_bytes": sum(len(v) for v in files.values()),
        "core_bytes": len(raw),
        "source_files_json": json.dumps(list(files.keys())),
        "v35_passed": "synthetic",
    }


def manifest_entry(slug: str, meta_bytes: bytes, files: dict, primary: str) -> dict:
    support = []
    for rel, data in files.items():
        if rel == primary:
            continue
        support.append({"path": rel, "bytes": len(data), "sha256": sha256(data)})
    return {
        "language": slug,
        "meta": {"path": "meta.json", "bytes": len(meta_bytes), "sha256": sha256(meta_bytes)},
        "primary": {"path": primary, "bytes": len(files[primary]), "sha256": sha256(files[primary])},
        "support_files": support,
        "support_bytes": sum(x["bytes"] for x in support),
        "total_bytes": sum(len(v) for v in files.values()),
    }


def meta_for(primary: str, files: list, dependencies=None) -> dict:
    return {
        "schema_version": "1.0.0",
        "implementation_version": "1.0.0",
        "source": primary,
        "source_files": files,
        "dependencies": [] if dependencies is None else dependencies,
        "toolchain": ["synthetic"],
    }


PY_SOURCE = (
    b"# comment line\n"
    b"def f(x):\n"
    b"    if x > 0:\n"
    b"        return x\n"
    b"    return 0\n"
)
PY_SUPPORT = b"print('wrapper')\n"


class StaticMetricsTests(unittest.TestCase):
    def test_clean_python_fixture_metrics_and_sanitized_output(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.py", ["calc.py", "run.py"])
            files = {"calc.py": PY_SOURCE, "run.py": PY_SUPPORT}
            meta_bytes = write_impl(root, "python", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("python", meta_bytes, files, "calc.py")) + "\n", encoding="utf-8")

            data = sm.collect(root, baseline, lexer_backend=FakeBackend(), baseline_label="synthetic-baseline")
            row = data["implementations"][0]
            self.assertTrue(data["baseline_only"])
            self.assertFalse(data["assigns_benchmark_validation_status"])
            self.assertEqual(row["validation"]["status"], "valid")
            self.assertEqual(row["source"]["source_bytes"], len(PY_SOURCE))
            self.assertEqual(row["source"]["physical_lines"], 5)
            self.assertEqual(row["source"]["nonblank_lines"], 5)
            self.assertEqual(row["non_comment_source_lines"]["status"], "ok")
            self.assertEqual(row["non_comment_source_lines"]["value"], 4)
            self.assertEqual(row["token_count"]["status"], "ok")
            self.assertEqual(row["token_count"]["value"], 15)
            self.assertIn(platform.python_version(), row["non_comment_source_lines"]["analyzer"])
            ps = row["parser_structure"]["value"]
            self.assertEqual(row["parser_structure"]["status"], "ok")
            self.assertEqual(ps["function_def_count"], 1)
            self.assertEqual(ps["statement_count"], 4)
            cc = row["cyclomatic_complexity"]
            self.assertEqual(cc["status"], "experimental_local_analyzer")
            self.assertEqual(cc["value"]["module_cc"], 1)
            self.assertEqual(cc["value"]["max_function_cc"], 2)
            self.assertEqual(row["dependency_count"]["value"], 0)
            self.assertEqual(row["dependency_count"]["declared_dependencies"], [])
            self.assertEqual(row["wrapper_overhead"]["support_file_count"], 1)
            self.assertEqual(row["wrapper_overhead"]["support_bytes"], len(PY_SUPPORT))
            self.assertEqual(data["baseline"]["sha256"], sha256(baseline.read_bytes()))
            self.assertEqual(data["baseline"]["records"], 1)
            self.assertEqual(data["baseline"]["validated_records"], 1)
            self.assertEqual(data["baseline"]["failed_records"], 0)
            self.assertIn("limitations", data)
            self.assertTrue(data["limitations"])
            text = json.dumps(data)
            self.assertNotIn(str(root), text)
            self.assertNotIn(root.as_posix(), text)
            self.assertNotIn("python_executable", text)

    def test_non_python_supported_lexer_uses_exact_optional_version(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.lua", ["calc.lua"])
            source = b"-- comment\nlocal x = 1\nprint(x)\n"
            files = {"calc.lua": source}
            meta_bytes = write_impl(root, "lua", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("lua", meta_bytes, files, "calc.lua")) + "\n", encoding="utf-8")
            backend = FakeBackend(
                tokens=[
                    ("comment", "-- comment\n"),
                    ("other", "local "),
                    ("other", "x = 1\n"),
                    ("other", "print(x)"),
                ],
                version="9.9.9",
                lexer_name="Lua",
            )
            data = sm.collect(root, baseline, lexer_backend=backend, baseline_label="synthetic")
            row = data["implementations"][0]
            self.assertEqual(row["non_comment_source_lines"]["status"], "ok")
            self.assertEqual(row["non_comment_source_lines"]["value"], 2)
            self.assertEqual(row["token_count"]["status"], "ok")
            self.assertEqual(row["token_count"]["value"], 3)
            self.assertIn("9.9.9", row["token_count"]["analyzer"])
            self.assertIn("Lua", row["token_count"]["analyzer"])
            self.assertEqual(data["environment"]["pygments_version"], "9.9.9")
            self.assertEqual(backend.calls[0][0], "lua")
            self.assertEqual(backend.calls[0][1], "Lua")
            self.assertIsNone(row["parser_structure"]["value"])
            self.assertEqual(row["parser_structure"]["status"], "unavailable")
            self.assertIsNone(row["cyclomatic_complexity"]["value"])

    def test_unsupported_lexer_is_null_not_approximated(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.zz", ["calc.zz"])
            source = b"alpha\n-- maybe comment\nbeta\n"
            files = {"calc.zz": source}
            meta_bytes = write_impl(root, "mysterylang", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("mysterylang", meta_bytes, files, "calc.zz")) + "\n", encoding="utf-8")
            backend = FakeBackend(raise_error=AssertionError("lexer must not be called"))
            data = sm.collect(root, baseline, lexer_backend=backend, baseline_label="synthetic")
            row = data["implementations"][0]
            self.assertEqual(row["source"]["physical_lines"], 3)
            self.assertEqual(row["source"]["nonblank_lines"], 3)
            self.assertIsNone(row["non_comment_source_lines"]["value"])
            self.assertEqual(row["non_comment_source_lines"]["status"], "unavailable")
            self.assertIn("no verified lexer", row["non_comment_source_lines"]["reason"])
            self.assertIsNone(row["non_comment_source_lines"]["analyzer"])
            self.assertIsNone(row["token_count"]["value"])
            self.assertEqual(row["token_count"]["status"], "unavailable")
            self.assertEqual(backend.calls, [])
            self.assertEqual(data["summary"]["non_comment_lines_available"], 0)
            self.assertEqual(data["summary"]["token_count_available"], 0)

    def test_unavailable_optional_backend_keeps_core_metrics(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.lua", ["calc.lua"])
            files = {"calc.lua": b"local x = 1\n"}
            meta_bytes = write_impl(root, "lua", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("lua", meta_bytes, files, "calc.lua")) + "\n", encoding="utf-8")
            backend = FakeBackend(available=False, version=None, reason="Pygments is not installed")
            data = sm.collect(root, baseline, lexer_backend=backend, baseline_label="synthetic")
            row = data["implementations"][0]
            self.assertEqual(row["validation"]["status"], "valid")
            self.assertEqual(row["source"]["source_bytes"], len(files["calc.lua"]))
            self.assertEqual(row["source"]["physical_lines"], 1)
            self.assertIsNone(row["token_count"]["value"])
            self.assertEqual(row["token_count"]["status"], "unavailable")
            self.assertIn("Pygments", row["token_count"]["reason"])
            self.assertIsNone(row["non_comment_source_lines"]["value"])
            self.assertIsNone(data["environment"]["pygments_version"])
            self.assertEqual(backend.calls, [])

    def test_lexer_error_tokens_mark_lexical_counts_unavailable(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.lua", ["calc.lua"])
            files = {"calc.lua": b"local x = 1\n?\n"}
            meta_bytes = write_impl(root, "lua", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("lua", meta_bytes, files, "calc.lua")) + "\n", encoding="utf-8")
            backend = FakeBackend(
                tokens=[("other", "local"), ("text", " "), ("other", "x = 1\n"), ("error", "?\n")],
                version="9.9.9",
            )
            data = sm.collect(root, baseline, lexer_backend=backend, baseline_label="synthetic")
            row = data["implementations"][0]
            self.assertIsNone(row["non_comment_source_lines"]["value"])
            self.assertEqual(row["non_comment_source_lines"]["status"], "unavailable_lexer_errors")
            self.assertIsNone(row["token_count"]["value"])
            self.assertEqual(row["token_count"]["lexer_error_tokens"], 1)
            self.assertIn("diagnostic_token_count_with_errors", row["token_count"])
            self.assertIn("diagnostic_non_comment_lines_with_errors", row["token_count"])
            self.assertEqual(data["summary"]["lexer_error_implementations"], ["lua"])

    def test_missing_meta_and_missing_source_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Row 1: meta exists, declared source missing.
            meta1 = meta_for("calc.lua", ["calc.lua"])
            files1 = {"calc.lua": b"x = 1\n"}
            meta_bytes1 = write_impl(root, "lua", meta1, files1)
            (root / "implementations" / "lua" / "calc.lua").unlink()
            # Row 2: meta missing entirely.
            meta2 = meta_for("calc.rb", ["calc.rb"])
            files2 = {"calc.rb": b"puts 1\n"}
            meta_bytes2 = write_impl(root, "ruby", meta2, files2)
            (root / "implementations" / "ruby" / "meta.json").unlink()
            baseline = root / "baseline.jsonl"
            rows = [
                jsonl_row("lua", meta_bytes1, files1, "calc.lua"),
                jsonl_row("ruby", meta_bytes2, files2, "calc.rb"),
            ]
            baseline.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
            data = sm.collect(root, baseline, lexer_backend=FakeBackend(), baseline_label="synthetic")
            self.assertEqual(data["summary"]["implementations_valid"], 0)
            self.assertEqual(data["summary"]["implementations_validation_failed"], 2)
            for row in data["implementations"]:
                self.assertEqual(row["validation"]["status"], "validation_failed")
                self.assertIsNone(row["source"]["source_bytes"])
                self.assertIsNone(row["non_comment_source_lines"]["value"])
                self.assertIsNone(row["token_count"]["value"])
                self.assertIsNone(row["dependency_count"]["value"])
                self.assertIsNone(row["parser_structure"]["value"])
                self.assertIsNone(row["cyclomatic_complexity"]["value"])
                self.assertTrue(row["validation"]["errors"])
            joined = json.dumps(data)
            self.assertIn("meta.json: missing", joined)
            self.assertIn("calc.lua: missing", joined)
            self.assertNotIn(str(root), joined)

    def test_mismatched_source_hash_and_support_total_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.lua", ["calc.lua", "helper.lua"])
            files = {"calc.lua": b"x = 1\n", "helper.lua": b"y = 2\n"}
            meta_bytes = write_impl(root, "lua", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("lua", meta_bytes, files, "calc.lua")) + "\n", encoding="utf-8")
            # Mutate source (hash mismatch) after baseline was recorded.
            (root / "implementations" / "lua" / "calc.lua").write_bytes(b"x = 2\n")
            data = sm.collect(root, baseline, lexer_backend=FakeBackend(), baseline_label="synthetic")
            row = data["implementations"][0]
            self.assertEqual(row["validation"]["status"], "validation_failed")
            self.assertTrue(any("source_sha256_mismatch" in e for e in row["validation"]["errors"]))
            self.assertIsNone(row["source"]["source_bytes"])
            self.assertIsNone(row["token_count"]["value"])

            # Restore source, then change support length so declared total mismatches.
            (root / "implementations" / "lua" / "calc.lua").write_bytes(files["calc.lua"])
            (root / "implementations" / "lua" / "helper.lua").write_bytes(b"y = 222\n")
            data2 = sm.collect(root, baseline, lexer_backend=FakeBackend(), baseline_label="synthetic")
            row2 = data2["implementations"][0]
            self.assertEqual(row2["validation"]["status"], "validation_failed")
            self.assertTrue(any("declared_total_bytes_mismatch" in e for e in row2["validation"]["errors"]))
            self.assertIsNone(row2["source"]["source_bytes"])

    def test_manifest_baseline_validates_every_declared_file_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.lua", ["calc.lua", "helper.lua"])
            files = {"calc.lua": b"x = 1\n", "helper.lua": b"y = 2\n"}
            meta_bytes = write_impl(root, "lua", meta, files)
            manifest = root / "baseline_manifest.json"
            entry = manifest_entry("lua", meta_bytes, files, "calc.lua")
            manifest.write_text(json.dumps({"schema": "synthetic", "baseline_ref": "abc123", "implementations": [entry]}), encoding="utf-8")
            backend = FakeBackend(tokens=[("other", "x = 1")], version="9.9.9")
            data = sm.collect(root, manifest, lexer_backend=backend, baseline_label="synthetic-manifest")
            self.assertEqual(data["implementations"][0]["validation"]["status"], "valid")
            self.assertEqual(data["baseline"]["format"], "baseline_manifest_json")
            # Same-size support mutation must still fail under manifest hash validation.
            (root / "implementations" / "lua" / "helper.lua").write_bytes(b"y = 3\n")
            data2 = sm.collect(root, manifest, lexer_backend=FakeBackend(), baseline_label="synthetic-manifest")
            row2 = data2["implementations"][0]
            self.assertEqual(row2["validation"]["status"], "validation_failed")
            self.assertTrue(any("helper.lua" in e and "sha256_mismatch" in e for e in row2["validation"]["errors"]))
            self.assertIsNone(row2["source"]["source_bytes"])

    def test_cli_is_reproducible_and_returns_nonzero_on_invalid_rows(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.py", ["calc.py"])
            files = {"calc.py": PY_SOURCE}
            meta_bytes = write_impl(root, "python", meta, files)
            baseline = root / "inputs" / "baseline.jsonl"
            baseline.parent.mkdir()
            baseline.write_text(json.dumps(jsonl_row("python", meta_bytes, files, "calc.py")) + "\n", encoding="utf-8")
            out1 = root / "out1.json"
            argv = [
                "--source-root", str(root),
                "--baseline", str(baseline),
                "--baseline-label", "synthetic-cli",
                "--output", str(out1),
            ]
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sm.main(argv)
            self.assertEqual(rc, 0)
            bytes1 = out1.read_bytes()
            out2 = root / "out2.json"
            argv2 = list(argv)
            argv2[-1] = str(out2)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(sm.main(argv2), 0)
            self.assertEqual(bytes1, out2.read_bytes())
            parsed = json.loads(bytes1.decode("utf-8"))
            self.assertEqual(parsed["baseline"]["label"], "synthetic-cli")
            self.assertEqual(parsed["baseline"]["format"], "implementations_jsonl")
            text = bytes1.decode("utf-8")
            self.assertNotIn(str(root), text)
            self.assertNotIn(td, text)

            # Same CLI with a mutated source returns nonzero but still writes diagnostics.
            (root / "implementations" / "python" / "calc.py").write_bytes(b"changed = True\n")
            out3 = root / "out3.json"
            argv3 = list(argv)
            argv3[-1] = str(out3)
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                rc3 = sm.main(argv3)
            self.assertEqual(rc3, 1)
            parsed3 = json.loads(out3.read_text(encoding="utf-8"))
            self.assertEqual(parsed3["summary"]["implementations_validation_failed"], 1)
            self.assertEqual(parsed3["implementations"][0]["validation"]["status"], "validation_failed")

    def test_disable_pygments_cli_records_unavailable_exact_versions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            meta = meta_for("calc.lua", ["calc.lua"])
            files = {"calc.lua": b"x = 1\n"}
            meta_bytes = write_impl(root, "lua", meta, files)
            baseline = root / "baseline.jsonl"
            baseline.write_text(json.dumps(jsonl_row("lua", meta_bytes, files, "calc.lua")) + "\n", encoding="utf-8")
            out = root / "out.json"
            with redirect_stdout(io.StringIO()):
                rc = sm.main([
                    "--source-root", str(root), "--baseline", str(baseline),
                    "--output", str(out), "--disable-pygments", "--baseline-label", "synthetic",
                ])
            self.assertEqual(rc, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIsNone(data["environment"]["pygments_version"])
            self.assertIn("unavailable", data["environment"]["pygments_status"])
            row = data["implementations"][0]
            self.assertEqual(row["source"]["source_bytes"], len(files["calc.lua"]))
            self.assertIsNone(row["token_count"]["value"])
            self.assertEqual(row["token_count"]["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
