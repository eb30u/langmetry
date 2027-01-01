#!/usr/bin/env python3
"""Portable baseline-only static implementation characteristics (Langmetry V3.6).

Section 14/D04P packaging: collects descriptive static metrics from an explicit
source root and an explicit baseline input, validating source/meta hashes and
declared byte totals (or per-file hashes for a baseline manifest) before any
metric is emitted. This is offline-only: it does not build, execute, time,
install, probe toolchains, download, or modify sources/datasets.

Analyzer stack:
  * CPython standard library (tokenize, ast) for universal byte/line metrics
    and Python-native token/parser/cyclomatic metrics.
  * Optional Pygments (if already installed; never downloaded) for verified
    per-language lexical non-comment-line and token counts. Unsupported lexers,
    missing Pygments, lexer errors and validation failures yield null values with
    explicit status/reason; no universal regex or cross-language complexity
    formula is applied.

Output is sanitized and byte-deterministic: no absolute/local paths, no user
or host identifiers, no Python executable path, no timestamps.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import platform
import sys
import tokenize
from pathlib import Path

TOOL_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0.0"
ANALYZER_ID = "langmetry-v36-static-metrics-portable-v1"

# Curated, explicit Pygments alias map (slug -> (alias, expected lexer name)).
# Ambiguous extensions are resolved by implementation slug, never by guessing.
PYGMENTS_ALIASES = {
    "ada": ("ada", "Ada"),
    "arturo": ("arturo", "Arturo"),
    "autohotkey": ("autohotkey", "autohotkey"),
    "autoit": ("autoit", "AutoIt"),
    "awk": ("awk", "Awk"),
    "bash": ("bash", "Bash"),
    "c": ("c", "C"),
    "clojure": ("clojure", "Clojure"),
    "cobol": ("cobol", "COBOL"),
    "coffeescript": ("coffeescript", "CoffeeScript"),
    "common-lisp": ("common-lisp", "Common Lisp"),
    "cpp": ("cpp", "C++"),
    "crystal": ("crystal", "Crystal"),
    "csharp": ("csharp", "C#"),
    "d": ("d", "D"),
    "dart": ("dart", "Dart"),
    "elixir": ("elixir", "Elixir"),
    "elm": ("elm", "Elm"),
    "erlang": ("erlang", "Erlang"),
    "factor": ("factor", "Factor"),
    "fantom": ("fan", "Fantom"),
    "fennel": ("fennel", "Fennel"),
    "fish": ("fish", "Fish"),
    "forth": ("forth", "Forth"),
    "fortran": ("fortran", "Fortran"),
    "fsharp": ("fsharp", "F#"),
    "gleam": ("gleam", "Gleam"),
    "go": ("go", "Go"),
    "groovy": ("groovy", "Groovy"),
    "haskell": ("haskell", "Haskell"),
    "haxe": ("haxe", "Haxe"),
    "hy": ("hy", "Hy"),
    "icon": ("icon", "Icon"),
    "j": ("j", "J"),
    "janet": ("janet", "Janet"),
    "java": ("java", "Java"),
    "javascript": ("javascript", "JavaScript"),
    "julia": ("julia", "Julia"),
    "koka": ("koka", "Koka"),
    "kotlin": ("kotlin", "Kotlin"),
    "livescript": ("livescript", "LiveScript"),
    "lua": ("lua", "Lua"),
    "modula-2": ("modula2", "Modula-2"),
    "moonscript": ("moonscript", "MoonScript"),
    "newlisp": ("newlisp", "NewLisp"),
    "nim": ("nim", "Nimrod"),
    "objective-c": ("objective-c", "Objective-C"),
    "ocaml": ("ocaml", "OCaml"),
    "octave": ("octave", "Octave"),
    "odin": ("odin", "ODIN"),
    "pascal": ("pascal", "Delphi"),
    "perl": ("perl", "Perl"),
    "php": ("php", "PHP"),
    "pike": ("pike", "Pike"),
    "pony": ("pony", "Pony"),
    "powershell": ("powershell", "PowerShell"),
    "prolog": ("prolog", "Prolog"),
    "python": ("python", "Python"),
    "r": ("r", "S"),
    "racket": ("racket", "Racket"),
    "raku": ("raku", "Perl6"),
    "rebol": ("rebol", "REBOL"),
    "red": ("red", "Red"),
    "rexx": ("rexx", "Rexx"),
    "ruby": ("ruby", "Ruby"),
    "rust": ("rust", "Rust"),
    "scala": ("scala", "Scala"),
    "scheme": ("scheme", "Scheme"),
    "smalltalk": ("smalltalk", "Smalltalk"),
    "standard-ml": ("sml", "Standard ML"),
    "tcl": ("tcl", "Tcl"),
    "teal": ("teal", "teal"),
    "typescript": ("typescript", "TypeScript"),
    "vala": ("vala", "Vala"),
    "vbnet": ("vb.net", "VB.net"),
    "vbscript": ("vbscript", "VBScript"),
    "verilog": ("systemverilog", "systemverilog"),
    "webassembly": ("wat", "WebAssembly"),
    "wren": ("wren", "Wren"),
    "zig": ("zig", "Zig"),
}

PY_TOKEN_EXCLUDED = {
    tokenize.ENCODING,
    tokenize.ENDMARKER,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.COMMENT,
}


class StaticMetricsError(Exception):
    """Fatal input/setup error (baseline unreadable or invalid baseline schema)."""


class LexerUnavailable(Exception):
    """Recoverable optional-lexer failure for one implementation."""


class PygmentsBackend:
    """Optional Pygments adapter; records exact installed version when available."""

    name = "pygments"

    def __init__(self, *, enabled: bool = True, module=None):
        self.available = False
        self.version = None
        self.reason = None
        self._module = module
        if not enabled:
            self.reason = "optional Pygments analyzer disabled by caller"
            return
        if module is None:
            try:
                import pygments as module  # type: ignore
            except Exception as exc:  # pragma: no cover - depends on environment
                self.reason = "Pygments is not installed (%s)" % type(exc).__name__
                return
        version = getattr(module, "__version__", None)
        if not isinstance(version, str) or not version:
            self.reason = "Pygments version could not be determined"
            return
        self._module = module
        self.version = version
        self.available = True

    @classmethod
    def load(cls, *, enabled: bool = True) -> "PygmentsBackend":
        return cls(enabled=enabled)

    def tokenize(self, alias: str, expected_name: str, text: str):
        from pygments.lexers import get_lexer_by_name
        from pygments.token import Comment, Error, Text
        from pygments.util import ClassNotFound

        try:
            lexer = get_lexer_by_name(alias, stripnl=False, ensurenl=False)
        except ClassNotFound as exc:
            raise LexerUnavailable("Pygments alias not found: " + alias) from exc
        if lexer.name != expected_name:
            raise LexerUnavailable(
                "Pygments lexer identity mismatch for alias %s: %s != %s"
                % (alias, lexer.name, expected_name)
            )
        tokens = []
        for ttype, value in lexer.get_tokens(text):
            if ttype in Comment:
                kind = "comment"
            elif ttype in Error:
                kind = "error"
            elif ttype in Text:
                kind = "text"
            else:
                kind = "other"
            tokens.append((kind, value))
        return lexer.name, tokens


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def line_stats(raw: bytes) -> dict:
    """Physical lines split on CRLF/LF/CR; trailing EOL adds no extra line."""
    lines = raw.splitlines()
    return {
        "physical_lines": len(lines),
        "nonblank_lines": sum(1 for line in lines if line.strip()),
        "lf_count": raw.count(b"\n"),
        "crlf_count": raw.count(b"\r\n"),
        "cr_only_count": raw.count(b"\r") - raw.count(b"\r\n"),
        "ends_with_newline": raw.endswith((b"\n", b"\r")),
    }


def _block_cc(node) -> int:
    """Local Python-only McCabe-style decision point count (v1, not Radon)."""
    score = 1

    def visit(n):
        nonlocal score
        if n is not node and isinstance(
            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        ):
            return
        if isinstance(
            n, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)
        ):
            score += 1
        elif isinstance(n, ast.BoolOp):
            score += max(0, len(n.values) - 1)
        elif isinstance(n, ast.comprehension):
            score += len(n.ifs)
        if hasattr(ast, "MatchCase") and isinstance(n, ast.MatchCase):
            score += 1
        for child in ast.iter_child_nodes(n):
            visit(child)

    visit(node)
    return score


def python_metrics(raw: bytes) -> dict:
    """CPython stdlib tokenize + ast measurements for Python only."""
    pyver = platform.python_version()
    tokenize_analyzer = "CPython %s stdlib tokenize" % pyver
    parser_analyzer = "CPython %s stdlib ast" % pyver
    cc_analyzer = "local_python_ast_mccabe_v1 (local AST rule set; not Radon)"
    result = {
        "non_comment_lines": None,
        "token_count": None,
        "comment_tokens": None,
        "comment_lines": None,
        "tokenizer_status": "error",
        "tokenizer_reason": None,
        "token_analyzer": tokenize_analyzer,
        "parser_structure": None,
        "parser_status": "unavailable",
        "parser_reason": None,
        "parser_analyzer": parser_analyzer,
        "cyclomatic_complexity": None,
        "cyclomatic_status": "unavailable",
        "cyclomatic_reason": None,
        "cyclomatic_analyzer": cc_analyzer,
    }
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        result["tokenizer_reason"] = "source is not valid UTF-8"
        result["parser_reason"] = "source is not valid UTF-8"
        result["cyclomatic_reason"] = "source is not valid UTF-8"
        return result
    try:
        code_tokens = 0
        comment_tokens = 0
        code_lines = set()
        comment_lines = set()
        for tok in tokenize.tokenize(io.BytesIO(raw).readline):
            if tok.type == tokenize.COMMENT:
                comment_tokens += 1
                comment_lines.add(tok.start[0])
            elif tok.type not in PY_TOKEN_EXCLUDED:
                code_tokens += 1
                for ln in range(tok.start[0], tok.end[0] + 1):
                    code_lines.add(ln)
        result["non_comment_lines"] = len(code_lines)
        result["token_count"] = code_tokens
        result["comment_tokens"] = comment_tokens
        result["comment_lines"] = len(comment_lines)
        result["tokenizer_status"] = "ok"
    except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
        result["tokenizer_reason"] = "error: " + type(exc).__name__
    try:
        tree = ast.parse(text)
        all_nodes = list(ast.walk(tree))
        stmt_nodes = [n for n in all_nodes if isinstance(n, ast.stmt)]
        funcs = [
            n
            for n in all_nodes
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        classes = [n for n in all_nodes if isinstance(n, ast.ClassDef)]

        def depth(node) -> int:
            children = list(ast.iter_child_nodes(node))
            if not children:
                return 1
            return 1 + max(depth(c) for c in children)

        result["parser_structure"] = {
            "analyzer": parser_analyzer,
            "ast_node_count": len(all_nodes),
            "statement_count": len(stmt_nodes),
            "function_def_count": len(funcs),
            "class_def_count": len(classes),
            "top_level_statement_count": len(tree.body),
            "max_ast_depth": depth(tree),
        }
        result["parser_status"] = "ok"
        per_function = []
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                per_function.append(_block_cc(n))
        result["cyclomatic_complexity"] = {
            "analyzer": cc_analyzer,
            "status": "experimental_local_analyzer",
            "module_cc": _block_cc(tree),
            "function_count": len(per_function),
            "max_function_cc": max(per_function) if per_function else None,
            "sum_function_cc": sum(per_function) if per_function else 0,
            "all_function_cc": per_function,
        }
        result["cyclomatic_status"] = "experimental_local_analyzer"
    except SyntaxError as exc:
        result["parser_status"] = "error"
        result["parser_reason"] = "SyntaxError: " + str(exc.msg)
        result["cyclomatic_status"] = "unavailable"
        result["cyclomatic_reason"] = "parse failed"
    return result


def lexical_metrics(slug: str, raw: bytes, backend) -> dict:
    """Lexical non-comment-line/token metrics for non-Python via optional Pygments.

    Returns null values whenever no verified lexer, no optional backend, a lexer
    identity mismatch, a decode error, or any lexer Error token is encountered.
    """
    base = {
        "status": "unavailable",
        "reason": None,
        "analyzer": None,
        "non_comment_lines": None,
        "token_count": None,
        "comment_tokens": None,
        "lexer_error_tokens": 0,
    }
    if slug not in PYGMENTS_ALIASES:
        base["reason"] = "no verified lexer adapter for language"
        return base
    if backend is None or not getattr(backend, "available", False):
        reason = getattr(backend, "reason", None) if backend is not None else None
        base["reason"] = "optional Pygments analyzer unavailable" + (
            ": " + str(reason) if reason else ""
        )
        return base
    alias, expected = PYGMENTS_ALIASES[slug]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        base["reason"] = "source is not valid UTF-8"
        return base
    analyzer_stub = "Pygments %s (alias=%s)" % (getattr(backend, "version", None), alias)
    try:
        lexer_name, tokens = backend.tokenize(alias, expected, text)
    except LexerUnavailable as exc:
        base["reason"] = str(exc)
        base["analyzer"] = analyzer_stub
        return base
    except Exception as exc:  # fail closed, never fabricate lexical counts
        base["reason"] = "lexer backend failed: " + type(exc).__name__
        base["analyzer"] = analyzer_stub
        return base
    analyzer = "Pygments %s (%s, alias=%s)" % (
        getattr(backend, "version", None),
        lexer_name,
        alias,
    )
    code_lines = set()
    comments = 0
    tokens_count = 0
    errors = 0
    line = 1
    for kind, value in tokens:
        if kind == "comment":
            comments += 1
        elif kind == "error":
            errors += 1
        elif kind == "text":
            pass
        else:
            if value.strip():
                tokens_count += 1
                start = line
                for off, part in enumerate(value.split("\n")):
                    if part.strip():
                        code_lines.add(start + off)
        line += value.count("\n")
    result = {
        "status": "ok",
        "reason": None,
        "analyzer": analyzer,
        "non_comment_lines": len(code_lines) if not errors else None,
        "token_count": tokens_count if not errors else None,
        "comment_tokens": comments,
        "lexer_error_tokens": errors,
    }
    if errors:
        result["status"] = "unavailable_lexer_errors"
        result["reason"] = (
            "Pygments emitted %d Error token(s); lexical count incomplete" % errors
        )
        result["diagnostic_non_comment_lines_with_errors"] = len(code_lines)
        result["diagnostic_token_count_with_errors"] = tokens_count
    return result


def _safe_child(folder: Path, rel) -> Path:
    if not isinstance(rel, str) or not rel:
        raise ValueError("invalid relative path")
    if rel.startswith(("/", "\\")):
        raise ValueError("absolute path not allowed")
    p = Path(rel)
    if p.is_absolute() or p.drive or any(part == ".." for part in p.parts):
        raise ValueError("unsafe relative path")
    return folder / p


def _neutral_value(status: str, reason: str, analyzer=None) -> dict:
    return {"value": None, "status": status, "analyzer": analyzer, "reason": reason}


def _invalid_row(slug: str, errors: list, provenance: dict, primary_rel=None) -> dict:
    reason = "validation_failed"
    return {
        "language": slug,
        "validation": {"status": "validation_failed", "errors": list(errors)},
        "baseline_provenance": provenance,
        "source": {
            "primary_path": primary_rel,
            "source_bytes": None,
            "physical_lines": None,
            "nonblank_lines": None,
            "lf_count": None,
            "crlf_count": None,
            "cr_only_count": None,
            "ends_with_newline": None,
        },
        "non_comment_source_lines": _neutral_value("unavailable", reason),
        "token_count": {
            "value": None,
            "unit": "analyzer_lexical_tokens_excluding_whitespace_and_comments",
            "status": "unavailable",
            "analyzer": None,
            "reason": reason,
        },
        "dependency_count": {
            "value": None,
            "declared_dependencies": None,
            "status": "unavailable",
            "source": "manifest-declared meta.json dependencies[] (no source import scan)",
            "reason": reason,
        },
        "wrapper_overhead": {
            "support_file_count": None,
            "support_bytes": None,
            "support_to_core_ratio": None,
            "support_files": None,
            "status": "unavailable",
            "definition": "declared meta.json source_files excluding primary source; manifest-declared upper-bound overhead",
            "reason": reason,
        },
        "parser_structure": {"value": None, "status": "unavailable", "reason": reason},
        "cyclomatic_complexity": {
            "value": None,
            "status": "unavailable",
            "analyzer": None,
            "reason": reason,
        },
    }


def _valid_row(
    slug: str,
    raw: bytes,
    meta: dict,
    support_records: list,
    provenance: dict,
    backend,
) -> dict:
    lines = line_stats(raw)
    deps = meta.get("dependencies")
    deps_list = sorted(set(deps)) if isinstance(deps, list) else None
    support_bytes = sum(r["bytes"] for r in support_records)
    if slug == "python":
        native = python_metrics(raw)
        lexical_source = {
            "non_comment_lines": native["non_comment_lines"],
            "token_count": native["token_count"],
            "status": native["tokenizer_status"],
            "reason": native["tokenizer_reason"],
            "analyzer": native["token_analyzer"],
            "comment_tokens": native["comment_tokens"],
            "comment_lines": native["comment_lines"],
            "lexer_error_tokens": 0,
        }
        parser_structure = native["parser_structure"]
        parser_status = native["parser_status"]
        parser_reason = native["parser_reason"]
        parser_analyzer = native["parser_analyzer"]
        cc = native["cyclomatic_complexity"]
        cc_status = native["cyclomatic_status"]
        cc_reason = native["cyclomatic_reason"]
        cc_analyzer = native["cyclomatic_analyzer"]
    else:
        lexical_source = lexical_metrics(slug, raw, backend)
        parser_structure = None
        parser_status = "unavailable"
        parser_reason = "no installed language parser adapter"
        parser_analyzer = None
        cc = None
        cc_status = "unavailable"
        cc_reason = "no installed language-specific complexity analyzer"
        cc_analyzer = None
    token_entry = {
        "value": lexical_source["token_count"],
        "unit": "analyzer_lexical_tokens_excluding_whitespace_and_comments",
        "status": lexical_source["status"],
        "analyzer": lexical_source["analyzer"],
        "reason": lexical_source["reason"],
    }
    for key in (
        "comment_tokens",
        "comment_lines",
        "lexer_error_tokens",
        "diagnostic_non_comment_lines_with_errors",
        "diagnostic_token_count_with_errors",
    ):
        if lexical_source.get(key) is not None:
            token_entry[key] = lexical_source[key]
    return {
        "language": slug,
        "validation": {"status": "valid", "errors": []},
        "baseline_provenance": provenance,
        "source": {
            "primary_path": meta.get("source"),
            "source_bytes": len(raw),
            "physical_lines": lines["physical_lines"],
            "nonblank_lines": lines["nonblank_lines"],
            "lf_count": lines["lf_count"],
            "crlf_count": lines["crlf_count"],
            "cr_only_count": lines["cr_only_count"],
            "ends_with_newline": lines["ends_with_newline"],
        },
        "non_comment_source_lines": {
            "value": lexical_source["non_comment_lines"],
            "status": lexical_source["status"],
            "analyzer": lexical_source["analyzer"],
            "reason": lexical_source["reason"],
        },
        "token_count": token_entry,
        "dependency_count": {
            "value": len(deps_list) if deps_list is not None else None,
            "declared_dependencies": deps_list,
            "status": "ok" if deps_list is not None else "unavailable",
            "source": "manifest-declared meta.json dependencies[] (no source import scan)",
        },
        "wrapper_overhead": {
            "support_file_count": len(support_records),
            "support_bytes": support_bytes,
            "support_to_core_ratio": round(support_bytes / len(raw), 6)
            if raw
            else None,
            "support_files": support_records,
            "definition": "declared meta.json source_files excluding primary source; "
            "includes launchers/hosts/build config/generated support/vendored files; "
            "manifest-declared upper-bound overhead, not semantic wrapper code",
            "status": "ok",
        },
        "parser_structure": {
            "value": parser_structure,
            "status": parser_status,
            "analyzer": parser_analyzer,
            "reason": parser_reason,
        },
        "cyclomatic_complexity": {
            "value": cc,
            "status": cc_status,
            "analyzer": cc_analyzer,
            "reason": cc_reason,
        },
    }


def _base_provenance(meta_sha=None, source_sha=None, per_file_support=False) -> dict:
    return {
        "meta_sha256_expected": meta_sha,
        "source_sha256_expected": source_sha,
        "per_file_support_hashes_validated": bool(per_file_support),
        "meta_matches_baseline": False,
        "source_matches_baseline": False,
        "declared_files_total_matches_baseline": False,
    }


def _load_baseline(path: Path):
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise StaticMetricsError("baseline input cannot be read: %s" % type(exc).__name__) from exc
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise StaticMetricsError("baseline input is not valid UTF-8") from exc
    if not text.strip():
        raise StaticMetricsError("baseline input is empty")
    digest = sha256_bytes(raw)
    parsed = None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict) and isinstance(parsed.get("implementations"), list):
        return raw, digest, "baseline_manifest_json", parsed["implementations"], parsed
    records = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise StaticMetricsError("invalid baseline JSONL at line %d" % lineno) from exc
        if (
            not isinstance(record, dict)
            or "language" not in record
            or "source_sha256" not in record
            or "meta_sha256" not in record
        ):
            raise StaticMetricsError("invalid baseline JSONL record at line %d" % lineno)
        records.append(record)
    if not records:
        raise StaticMetricsError("baseline input contains no records")
    return raw, digest, "implementations_jsonl", records, None


def _validate_dataset_record(root: Path, rec: dict, backend):
    slug = rec.get("language") if isinstance(rec, dict) else None
    meta_sha = rec.get("meta_sha256") if isinstance(rec, dict) else None
    source_sha = rec.get("source_sha256") if isinstance(rec, dict) else None
    provenance = _base_provenance(meta_sha, source_sha, per_file_support=False)
    errors = []
    if not isinstance(slug, str) or not slug or Path(slug).name != slug or slug in (".", ".."):
        return _invalid_row(str(slug), ["invalid language id"], provenance)
    folder = root / "implementations" / slug
    meta = None
    meta_path = folder / "meta.json"
    if not meta_path.is_file():
        errors.append("meta.json: missing")
    else:
        meta_raw = meta_path.read_bytes()
        actual_meta_sha = sha256_bytes(meta_raw)
        if actual_meta_sha != meta_sha:
            errors.append("meta.json: sha256_mismatch")
        else:
            provenance["meta_matches_baseline"] = True
            try:
                meta = json.loads(meta_raw.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                errors.append("meta.json: invalid JSON")
    if meta is None or errors:
        return _invalid_row(slug, errors, provenance)
    primary_rel = meta.get("source")
    declared = list(meta.get("source_files", []))
    try:
        baseline_files = json.loads(rec.get("source_files_json", "[]"))
    except (TypeError, json.JSONDecodeError):
        baseline_files = None
    if not isinstance(baseline_files, list) or sorted(baseline_files) != sorted(declared):
        errors.append("source_files_manifest_mismatch")
    if primary_rel not in declared:
        errors.append("primary_source_not_in_source_files")
    files = {}
    for rel in declared:
        try:
            path = _safe_child(folder, rel)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not path.is_file():
            errors.append("%s: missing" % rel)
            continue
        files[rel] = path.read_bytes()
    raw = files.get(primary_rel)
    if raw is None and primary_rel not in declared:
        raw = None
    if raw is not None:
        if sha256_bytes(raw) != source_sha:
            errors.append("source_sha256_mismatch")
        else:
            provenance["source_matches_baseline"] = True
        if len(raw) != rec.get("main_source_bytes"):
            errors.append("primary_bytes_mismatch")
        if rec.get("core_bytes") is not None and len(raw) != rec.get("core_bytes"):
            errors.append("core_bytes_mismatch")
    total = sum(len(b) for b in files.values())
    if not errors and total != rec.get("source_total_bytes"):
        errors.append("declared_total_bytes_mismatch")
    if not errors:
        provenance["declared_files_total_matches_baseline"] = True
    if errors or raw is None:
        return _invalid_row(slug, errors or ["primary source missing"], provenance, primary_rel)
    support = [
        {
            "path": rel,
            "bytes": len(files[rel]),
            "sha256": sha256_bytes(files[rel]),
        }
        for rel in declared
        if rel != primary_rel and rel in files
    ]
    return _valid_row(slug, raw, meta, support, provenance, backend)


def _validate_manifest_record(root: Path, rec: dict, backend):
    slug = rec.get("language") if isinstance(rec, dict) else None
    meta_spec = rec.get("meta", {}) if isinstance(rec, dict) else {}
    primary_spec = rec.get("primary", {}) if isinstance(rec, dict) else {}
    support_specs = rec.get("support_files", []) if isinstance(rec, dict) else []
    provenance = _base_provenance(
        meta_spec.get("sha256") if isinstance(meta_spec, dict) else None,
        primary_spec.get("sha256") if isinstance(primary_spec, dict) else None,
        per_file_support=True,
    )
    errors = []
    if not isinstance(slug, str) or not slug or Path(slug).name != slug or slug in (".", ".."):
        return _invalid_row(str(slug), ["invalid language id"], provenance)
    folder = root / "implementations" / slug
    if not isinstance(meta_spec, dict) or not isinstance(primary_spec, dict) or not isinstance(support_specs, list):
        return _invalid_row(slug, ["invalid manifest entry schema"], provenance)
    meta_rel = meta_spec.get("path", "meta.json")
    meta = None
    try:
        meta_path = _safe_child(folder, meta_rel)
    except ValueError as exc:
        errors.append(str(exc))
        meta_path = None
    if meta_path is not None:
        if not meta_path.is_file():
            errors.append("%s: missing" % meta_rel)
        else:
            meta_raw = meta_path.read_bytes()
            if len(meta_raw) != meta_spec.get("bytes"):
                errors.append("%s: bytes_mismatch" % meta_rel)
            if sha256_bytes(meta_raw) != meta_spec.get("sha256"):
                errors.append("%s: sha256_mismatch" % meta_rel)
            else:
                provenance["meta_matches_baseline"] = True
                try:
                    meta = json.loads(meta_raw.decode("utf-8-sig"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    errors.append("%s: invalid JSON" % meta_rel)
    if meta is None or errors:
        return _invalid_row(slug, errors, provenance)
    primary_rel = primary_spec.get("path")
    declared = list(meta.get("source_files", []))
    expected_declared = [primary_rel] + [
        x.get("path") for x in support_specs if isinstance(x, dict)
    ]
    if sorted(x for x in expected_declared if isinstance(x, str)) != sorted(declared):
        errors.append("source_files_manifest_mismatch")
    files = {}
    # Primary file.
    raw = None
    if raw is None:
        try:
            p = _safe_child(folder, primary_rel)
        except ValueError as exc:
            errors.append(str(exc))
            p = None
        if p is not None:
            if not p.is_file():
                errors.append("%s: missing" % primary_rel)
            else:
                raw = p.read_bytes()
                files[primary_rel] = raw
                if len(raw) != primary_spec.get("bytes"):
                    errors.append("%s: bytes_mismatch" % primary_rel)
                if sha256_bytes(raw) != primary_spec.get("sha256"):
                    errors.append("%s: sha256_mismatch" % primary_rel)
                else:
                    provenance["source_matches_baseline"] = True
    for spec in support_specs:
        if not isinstance(spec, dict):
            errors.append("invalid support_files entry")
            continue
        rel = spec.get("path")
        try:
            p = _safe_child(folder, rel)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not p.is_file():
            errors.append("%s: missing" % rel)
            continue
        data = p.read_bytes()
        files[rel] = data
        if len(data) != spec.get("bytes"):
            errors.append("%s: bytes_mismatch" % rel)
        if sha256_bytes(data) != spec.get("sha256"):
            errors.append("%s: sha256_mismatch" % rel)
    if not errors:
        if sum(len(x) for x in files.values()) != rec.get("total_bytes"):
            errors.append("manifest_total_bytes_mismatch")
        if sum(len(files[x]) for x in files if x != primary_rel) != rec.get("support_bytes"):
            errors.append("manifest_support_bytes_mismatch")
    if not errors:
        provenance["declared_files_total_matches_baseline"] = True
    if errors or raw is None:
        return _invalid_row(slug, errors or ["primary source missing"], provenance, primary_rel)
    support = [
        {
            "path": spec["path"],
            "bytes": len(files[spec["path"]]),
            "sha256": sha256_bytes(files[spec["path"]]),
        }
        for spec in support_specs
    ]
    return _valid_row(slug, raw, meta, support, provenance, backend)


def _safe_label(label) -> str:
    if label is None:
        return "baseline"
    text = str(label).strip()
    if not text:
        return "baseline"
    # Never emit a directory component or drive-qualified local path.
    for sep in ("\\", "/"):
        if sep in text:
            text = text.replace("\\", "/").rsplit("/", 1)[-1]
    text = text.replace(":", "_")
    return text or "baseline"


def _safe_ref(value):
    if not isinstance(value, str) or not value:
        return None
    if len(value) > 128:
        return None
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
    return value if all(ch in allowed for ch in value) else None


def _summarize(rows: list) -> dict:
    valid = [r for r in rows if r["validation"]["status"] == "valid"]
    unresolved = [r for r in rows if r["validation"]["status"] != "valid"]
    return {
        "implementations_total": len(rows),
        "implementations_valid": len(valid),
        "implementations_validation_failed": len(unresolved),
        "source_bytes_total": sum(r["source"]["source_bytes"] for r in valid)
        if valid
        else 0,
        "physical_lines_total": sum(r["source"]["physical_lines"] for r in valid)
        if valid
        else 0,
        "nonblank_lines_total": sum(r["source"]["nonblank_lines"] for r in valid)
        if valid
        else 0,
        "non_comment_lines_available": sum(
            1 for r in valid if r["non_comment_source_lines"]["value"] is not None
        ),
        "token_count_available": sum(
            1 for r in valid if r["token_count"]["value"] is not None
        ),
        "dependency_count_available": sum(
            1 for r in valid if r["dependency_count"]["value"] is not None
        ),
        "declared_nonzero_dependency_implementations": [
            r["language"]
            for r in valid
            if (r["dependency_count"]["value"] or 0) > 0
        ],
        "wrapper_overhead_nonzero": sum(
            1 for r in valid if (r["wrapper_overhead"]["support_file_count"] or 0) > 0
        ),
        "wrapper_overhead_total_support_bytes": sum(
            r["wrapper_overhead"]["support_bytes"] or 0 for r in valid
        ),
        "parser_structure_available": sum(
            1 for r in valid if r["parser_structure"]["value"] is not None
        ),
        "cyclomatic_available": sum(
            1 for r in valid if r["cyclomatic_complexity"]["value"] is not None
        ),
        "lexer_error_implementations": [
            r["language"]
            for r in valid
            if r["token_count"].get("lexer_error_tokens", 0)
        ],
    }


def collect(
    source_root: Path,
    baseline_path: Path,
    *,
    lexer_backend=None,
    baseline_label=None,
) -> dict:
    """Collect baseline-validated static characteristics into a sanitized dict."""
    source_root = Path(source_root)
    baseline_path = Path(baseline_path)
    if not source_root.is_dir():
        raise StaticMetricsError("source root is not a directory")
    baseline_raw, baseline_sha, fmt, records, manifest_obj = _load_baseline(baseline_path)
    if lexer_backend is None:
        lexer_backend = PygmentsBackend.load()
    rows = []
    for rec in records:
        if fmt == "baseline_manifest_json":
            rows.append(_validate_manifest_record(source_root, rec, lexer_backend))
        else:
            rows.append(_validate_dataset_record(source_root, rec, lexer_backend))
    summary = _summarize(rows)
    pyver = platform.python_version()
    pygver = lexer_backend.version if getattr(lexer_backend, "available", False) else None
    pyg_status = "available" if getattr(lexer_backend, "available", False) else "unavailable"
    label = _safe_label(baseline_label if baseline_label is not None else baseline_path.name)
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "tools/v36/static_metrics.py",
        "tool_version": TOOL_VERSION,
        "analyzer_id": ANALYZER_ID,
        "baseline_only": True,
        "assigns_benchmark_validation_status": False,
        "data_class": "baseline_only_static_characteristics_not_benchmark_observations",
        "offline": True,
        "no_timing": True,
        "no_toolchain_execution": True,
        "baseline": {
            "label": label,
            "format": fmt,
            "sha256": baseline_sha,
            "records": len(records),
            "validated_records": summary["implementations_valid"],
            "failed_records": summary["implementations_validation_failed"],
            "per_file_support_hashes_validated": fmt == "baseline_manifest_json",
            "upstream_baseline_ref": _safe_ref(manifest_obj.get("baseline_ref"))
            if isinstance(manifest_obj, dict)
            else None,
        },
        "environment": {
            "python_version": pyver,
            "python_implementation": platform.python_implementation(),
            "pygments_version": pygver,
            "pygments_status": pyg_status,
        },
        "analyzers": {
            "cpython_stdlib": {
                "name": "CPython tokenize/ast",
                "version": pyver,
                "available": True,
                "used_for": [
                    "universal bytes/lines",
                    "Python non-comment lines/tokens",
                    "Python parser structure",
                    "Python experimental local cyclomatic complexity v1",
                ],
            },
            "pygments": {
                "name": "Pygments",
                "version": pygver,
                "available": bool(pygver),
                "reason": getattr(lexer_backend, "reason", None)
                if not getattr(lexer_backend, "available", False)
                else None,
                "used_for": ["non-Python verified-lexer non-comment lines and lexical tokens"],
            },
            "third_party_complexity": {
                "available": False,
                "reason": "Radon/cloc/lizard are not bundled or required; no universal complexity formula is applied",
            },
        },
        "methodology": {
            "source_bytes": "exact byte length of the declared primary source file",
            "physical_lines": "raw.splitlines() records split on CRLF/LF/CR; trailing EOL adds no line",
            "nonblank_lines": "physical lines where bytes.strip() is nonempty (universal, bytewise)",
            "non_comment_source_lines": (
                "Python: CPython %s stdlib tokenize code-token lines; others: optional "
                "Pygments %s verified per-language lexer lines with a non-whitespace, "
                "non-comment token (docstrings/multiline strings count as code); null when "
                "no verified lexer exists, Pygments is unavailable, any lexer Error token "
                "is emitted, or baseline validation fails" % (pyver, pygver or "unavailable")
            ),
            "token_count": (
                "Python: CPython %s tokenize non-layout/non-comment tokens; others: "
                "optional Pygments %s lexical tokens excluding whitespace/text and "
                "comments; lexical count only, not grammar tokens; null on unsupported "
                "lexer, unavailable backend, lexer Error tokens, or validation failure"
                % (pyver, pygver or "unavailable")
            ),
            "dependency_count": "len(unique manifest-declared meta.json dependencies[]) only; not an import graph",
            "wrapper_overhead": "declared meta.json source_files excluding primary source: file count, bytes, support/core ratio (manifest upper bound)",
            "parser_structure": (
                "Python only: CPython %s ast node/statement/function/class/depth summary; "
                "unavailable (null) for other languages" % pyver
            ),
            "cyclomatic_complexity": (
                "Python only: local documented AST decision-point analyzer v1 "
                "(experimental_local_analyzer; not Radon-equivalent and not cross-language "
                "comparable); unavailable (null) for other languages"
            ),
            "validation": (
                "Every record is validated against the explicit baseline before metrics "
                "are emitted: implementations JSONL validates meta/source SHA-256, byte "
                "sizes and declared total bytes; baseline manifest JSON additionally "
                "validates every declared support file SHA-256. Any missing/mismatched "
                "file fails closed with null metrics for that record and nonzero CLI exit."
            ),
            "sanitization": (
                "Output contains relative paths only and no source-root/baseline path, "
                "executable path, hostname, OS build, username or timestamp; analyzer "
                "versions are exact recorded strings."
            ),
        },
        "limitations": [
            "Static characteristics describe particular baseline implementations; they are not intrinsic language rankings and are not benchmark observations.",
            "baseline_only data: no dataset validation_status is assigned or modified; correctness/performance claims require separate evidence.",
            "Non-comment source lines and token counts are available only when a verified installed lexer or CPython native analyzer is available; unavailable values are null, never estimated.",
            "Pygments lexical token counts are version-dependent, lexical-only (no language grammar/parser), and not exact grammar-token counts; optional Pygments is not bundled or installed by this tool.",
            "Parser structure and cyclomatic complexity are collected for Python only; the local AST cyclomatic analyzer is experimental and not Radon-equivalent or cross-language comparable.",
            "Dependency counts are manifest-declared meta.json dependencies[] only; no source import resolution, transitive, or OS dependency analysis is performed.",
            "Wrapper/support overhead is a manifest-declared upper bound (includes build config, launchers, vendored/generated support), not semantic wrapper code.",
            "Validation failures produce null metrics and a nonzero exit code; no partial/unvalidated metrics are published.",
            "Offline static reads only: no builds, execution, timing, toolchain probes, calculators, installs, downloads or network access.",
        ],
        "summary": summary,
        "implementations": rows,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline baseline-validated static implementation characteristics (sanitized JSON)."
    )
    parser.add_argument("--source-root", required=True, help="Directory containing implementations/<language>/...")
    parser.add_argument("--baseline", required=True, help="Frozen implementations JSONL or baseline manifest JSON")
    parser.add_argument("--output", required=True, help="Sanitized output JSON path")
    parser.add_argument("--baseline-label", default=None, help="Non-sensitive label recorded in output")
    parser.add_argument("--disable-pygments", action="store_true", help="Do not use optional Pygments analyzer")
    args = parser.parse_args(argv)
    try:
        backend = PygmentsBackend.load(enabled=not args.disable_pygments)
        data = collect(
            Path(args.source_root),
            Path(args.baseline),
            lexer_backend=backend,
            baseline_label=args.baseline_label,
        )
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    except StaticMetricsError as exc:
        print("static_metrics error: " + str(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("static_metrics output error: " + type(exc).__name__, file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "baseline_only": True,
                "implementations_total": data["summary"]["implementations_total"],
                "implementations_valid": data["summary"]["implementations_valid"],
                "implementations_validation_failed": data["summary"]["implementations_validation_failed"],
                "output": "sanitized_json_written",
            },
            sort_keys=False,
        )
    )
    return 0 if data["summary"]["implementations_validation_failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
