#!/usr/bin/env python3
"""Validate Polycalc implementation manifests against spec/manifest.schema.json.

Stdlib only (no jsonschema dependency). Discovers implementations/*/meta.json,
checks schema integrity, structural rules, cross-field consistency, and that
referenced source files exist. Prints a PASS/FAIL summary; exits non-zero on
any error.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "spec" / "manifest.schema.json"
IMPL_DIR = ROOT / "implementations"

SUPPORTED_CATEGORIES = [
    "arithmetic",
    "precedence",
    "implicit",
    "postfix",
    "functions",
    "trigonometry",
    "constants",
    "errors",
    "ans",
]

REQUIRED_FIELDS = [
    "schema_version",
    "language",
    "slug",
    "implementation_version",
    "status",
    "source",
    "source_files",
    "run",
    "toolchain",
    "supported",
    "features",
    "feature_tiers",
    "dependencies",
    "compiler",
    "license",
    "description",
    "notes",
    "web",
]

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
FEATURE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")

STATUS_ENUM = ["done", "partial", "todo"]
COMPILER_KINDS = ["compiler", "interpreter", "runtime"]


class Errors:
    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, msg: str) -> None:
        self.items.append(msg)

    def __bool__(self) -> bool:
        return bool(self.items)


def load_json(path: Path, errors: Errors):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.add(f"{path}: file not found")
    except json.JSONDecodeError as exc:
        errors.add(f"{path}: invalid JSON: {exc}")
    except OSError as exc:
        errors.add(f"{path}: cannot read: {exc}")
    return None


def validate_schema(errors: Errors) -> dict | None:
    schema = load_json(SCHEMA_PATH, errors)
    if schema is None:
        return None
    if not isinstance(schema, dict):
        errors.add("schema: top-level value must be an object")
        return None
    for key in ("$schema", "type", "properties", "required"):
        if key not in schema:
            errors.add(f"schema: missing required key {key!r}")
    if schema.get("type") != "object":
        errors.add("schema: 'type' must be 'object'")
    props = schema.get("properties")
    if not isinstance(props, dict):
        errors.add("schema: 'properties' must be an object")
        return schema
    required = schema.get("required")
    if not isinstance(required, list) or not all(isinstance(x, str) for x in required):
        errors.add("schema: 'required' must be an array of strings")
        required = []
    for field in REQUIRED_FIELDS:
        if field not in required:
            errors.add(f"schema: required list missing {field!r}")
        if field not in props:
            errors.add(f"schema: properties missing {field!r}")
    for field in required:
        if field not in props:
            errors.add(f"schema: required field {field!r} has no property definition")
    sv = props.get("schema_version", {})
    if sv.get("const") != "1.0.0":
        errors.add("schema: schema_version.const must be '1.0.0'")
    supported = props.get("supported", {})
    enum = supported.get("items", {}).get("enum") if isinstance(supported, dict) else None
    if enum != SUPPORTED_CATEGORIES:
        errors.add("schema: supported category enum does not match runner categories")
    return schema


def is_command_shape(value) -> bool:
    return (
        isinstance(value, list)
        and len(value) > 0
        and all(isinstance(part, str) for part in value)
    )


def validate_command_list(value, field: str, errors: Errors, allow_empty: bool = False) -> None:
    if not isinstance(value, list):
        errors.add(f"{field}: must be an array of command arrays")
        return
    if not value and not allow_empty:
        errors.add(f"{field}: must not be empty")
        return
    for i, cmd in enumerate(value):
        if not is_command_shape(cmd):
            errors.add(f"{field}[{i}]: must be a non-empty array of strings")


def validate_manifest(meta: dict, meta_path: Path, lang_dir: Path, schema: dict, errors: Errors) -> None:
    label = meta_path.relative_to(ROOT).as_posix()

    for field in REQUIRED_FIELDS:
        if field not in meta:
            errors.add(f"{label}: missing required field {field!r}")

    # schema_version
    if "schema_version" in meta:
        expected = schema.get("properties", {}).get("schema_version", {}).get("const", "1.0.0")
        if meta["schema_version"] != expected:
            errors.add(f"{label}: schema_version must be {expected!r}, got {meta['schema_version']!r}")

    # language
    if "language" in meta:
        if not isinstance(meta["language"], str) or not meta["language"].strip():
            errors.add(f"{label}: language must be a non-empty string")

    # slug
    slug = meta.get("slug")
    if "slug" in meta:
        if not isinstance(slug, str) or not SLUG_RE.match(slug):
            errors.add(f"{label}: slug {slug!r} does not match ^[a-z0-9][a-z0-9._-]*$")
        elif slug != lang_dir.name:
            errors.add(f"{label}: slug {slug!r} does not match directory name {lang_dir.name!r}")

    # implementation_version
    iv = meta.get("implementation_version")
    if "implementation_version" in meta:
        if not isinstance(iv, str) or not SEMVER_RE.match(iv):
            errors.add(f"{label}: implementation_version {iv!r} is not semver-ish")

    # status
    if "status" in meta and meta["status"] not in STATUS_ENUM:
        errors.add(f"{label}: status {meta['status']!r} not in {STATUS_ENUM}")

    # source + source_files
    source = meta.get("source")
    if "source" in meta:
        if not isinstance(source, str) or not source.strip():
            errors.add(f"{label}: source must be a non-empty string")
        elif not (lang_dir / source).is_file():
            errors.add(f"{label}: source file {source!r} does not exist")

    source_files = meta.get("source_files")
    if "source_files" in meta:
        if not isinstance(source_files, list) or not source_files:
            errors.add(f"{label}: source_files must be a non-empty array of strings")
        elif not all(isinstance(f, str) and f.strip() for f in source_files):
            errors.add(f"{label}: source_files entries must be non-empty strings")
        else:
            if len(set(source_files)) != len(source_files):
                errors.add(f"{label}: source_files contains duplicates")
            for f in source_files:
                if not (lang_dir / f).is_file():
                    errors.add(f"{label}: source_files entry {f!r} does not exist")
            if isinstance(source, str) and source not in source_files:
                errors.add(f"{label}: source {source!r} is not listed in source_files")

    # run / build
    if "run" in meta:
        validate_command_list(meta["run"], f"{label}: run", errors)
    if "build" in meta:
        build = meta["build"]
        if build is not None:
            validate_command_list(build, f"{label}: build", errors)

    # toolchain
    tc = meta.get("toolchain")
    if "toolchain" in meta:
        if not isinstance(tc, list) or not all(isinstance(x, str) and x.strip() for x in tc):
            errors.add(f"{label}: toolchain must be an array of non-empty strings")

    # supported
    supported = meta.get("supported")
    if "supported" in meta:
        if not isinstance(supported, list):
            errors.add(f"{label}: supported must be an array")
        else:
            seen = set()
            for cat in supported:
                if not isinstance(cat, str) or cat not in SUPPORTED_CATEGORIES:
                    errors.add(f"{label}: unsupported category {cat!r} in supported")
                elif cat in seen:
                    errors.add(f"{label}: duplicate category {cat!r} in supported")
                else:
                    seen.add(cat)

    # features
    features = meta.get("features")
    if "features" in meta:
        if not isinstance(features, dict):
            errors.add(f"{label}: features must be an object")
            features = None
        else:
            if not features:
                errors.add(f"{label}: features must not be empty")
            for fid, val in features.items():
                if not isinstance(fid, str) or not FEATURE_ID_RE.match(fid):
                    errors.add(f"{label}: invalid feature id {fid!r}")
                if not isinstance(val, bool):
                    errors.add(f"{label}: feature {fid!r} must be a boolean, got {type(val).__name__}")

    # feature_tiers
    tiers = meta.get("feature_tiers")
    tier_ids: list[str] = []
    if "feature_tiers" in meta:
        if not isinstance(tiers, dict):
            errors.add(f"{label}: feature_tiers must be an object")
        else:
            for tier_name in ("mandatory", "optional"):
                if tier_name not in tiers:
                    errors.add(f"{label}: feature_tiers missing {tier_name!r}")
                    continue
                arr = tiers[tier_name]
                if not isinstance(arr, list) or not all(isinstance(x, str) for x in arr):
                    errors.add(f"{label}: feature_tiers.{tier_name} must be an array of strings")
                    continue
                if len(set(arr)) != len(arr):
                    errors.add(f"{label}: feature_tiers.{tier_name} contains duplicates")
                tier_ids.extend(arr)
                if isinstance(features, dict):
                    for fid in arr:
                        if fid not in features:
                            errors.add(
                                f"{label}: feature_tiers.{tier_name} id {fid!r} is missing from features"
                            )
            for extra in tiers:
                if extra not in ("mandatory", "optional"):
                    errors.add(f"{label}: unexpected feature_tiers key {extra!r}")
            overlap = set(tiers.get("mandatory", []) or []) & set(tiers.get("optional", []) or [])
            if overlap:
                errors.add(f"{label}: feature ids in both mandatory and optional: {sorted(overlap)}")
            if isinstance(features, dict) and meta.get("status") == "done":
                for fid in tiers.get("mandatory", []) or []:
                    if isinstance(fid, str) and features.get(fid) is not True:
                        errors.add(f"{label}: done implementation does not claim mandatory feature {fid!r}")
    if isinstance(features, dict):
        untiered = sorted(set(features) - set(tier_ids))
        if untiered:
            errors.add(f"{label}: features not listed in feature_tiers: {untiered}")

    # dependencies
    deps = meta.get("dependencies")
    if "dependencies" in meta:
        if not isinstance(deps, list) or not all(isinstance(x, str) and x.strip() for x in deps):
            errors.add(f"{label}: dependencies must be an array of non-empty strings")

    # compiler
    compiler = meta.get("compiler")
    if "compiler" in meta:
        if not isinstance(compiler, dict):
            errors.add(f"{label}: compiler must be an object")
        else:
            for key in ("name", "version", "kind"):
                if key not in compiler:
                    errors.add(f"{label}: compiler missing {key!r}")
            if "name" in compiler and (not isinstance(compiler["name"], str) or not compiler["name"].strip()):
                errors.add(f"{label}: compiler.name must be a non-empty string")
            if "version" in compiler and not (compiler["version"] is None or isinstance(compiler["version"], str)):
                errors.add(f"{label}: compiler.version must be a string or null")
            if "kind" in compiler and compiler["kind"] not in COMPILER_KINDS:
                errors.add(f"{label}: compiler.kind {compiler['kind']!r} not in {COMPILER_KINDS}")
            for key in compiler:
                if key not in ("name", "version", "kind"):
                    errors.add(f"{label}: unexpected compiler key {key!r}")

    # license / description / notes
    if "license" in meta:
        if not isinstance(meta["license"], str) or not meta["license"].strip():
            errors.add(f"{label}: license must be a non-empty string (use 'unspecified' if unknown)")
    if "description" in meta:
        if not isinstance(meta["description"], str) or not meta["description"].strip():
            errors.add(f"{label}: description must be a non-empty string")
    if "notes" in meta and not isinstance(meta["notes"], str):
        errors.add(f"{label}: notes must be a string")

    # web
    web = meta.get("web")
    if "web" in meta:
        if not isinstance(web, dict):
            errors.add(f"{label}: web must be an object")
        else:
            for key, val in web.items():
                if not (val is None or isinstance(val, str)):
                    errors.add(f"{label}: web.{key} must be a string or null")


def main() -> int:
    errors = Errors()

    schema = validate_schema(errors)
    if schema is None:
        print("FAIL: schema could not be loaded")
        for e in errors.items:
            print(f"  - {e}")
        return 1

    meta_files = sorted(IMPL_DIR.glob("*/meta.json")) if IMPL_DIR.exists() else []
    if not meta_files:
        errors.add(f"no manifests found under {IMPL_DIR}")

    seen_slugs: dict[str, str] = {}
    validated = 0
    for meta_path in meta_files:
        lang_dir = meta_path.parent
        meta = load_json(meta_path, errors)
        if meta is None:
            continue
        if not isinstance(meta, dict):
            errors.add(f"{meta_path}: top-level value must be an object")
            continue
        validated += 1
        before = len(errors.items)
        validate_manifest(meta, meta_path, lang_dir, schema, errors)
        slug = meta.get("slug")
        if isinstance(slug, str):
            if slug in seen_slugs:
                errors.add(
                    f"{meta_path.relative_to(ROOT).as_posix()}: duplicate slug {slug!r} "
                    f"(also used by {seen_slugs[slug]})"
                )
            else:
                seen_slugs[slug] = meta_path.relative_to(ROOT).as_posix()
        status = "PASS" if len(errors.items) == before else "FAIL"
        print(f"[{status}] {meta_path.relative_to(ROOT).as_posix()}")

    print()
    if errors:
        print(f"FAIL: {len(errors.items)} error(s) across {validated} manifest(s)")
        for e in errors.items:
            print(f"  - {e}")
        return 1
    print(f"PASS: schema and {validated} manifest(s) are valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
