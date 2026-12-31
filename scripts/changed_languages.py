#!/usr/bin/env python3
"""Detect which implementation languages were touched by a git diff.

Compares HEAD against a base ref using a three-dot (merge-base) diff -- the
same semantics GitHub uses for pull requests -- and reports every
``implementations/<slug>/...`` directory that was touched, provided the
directory still exists in the working tree (deleted implementations are
skipped).

Usage:
    python3 scripts/changed_languages.py [--base REF] [--json] [--github-output] [-v]

Output:
    default          space-separated slugs on one line (empty line when none)
    --json           JSON array of slugs on one line
    --github-output  additionally appends ``slugs``, ``slugs_json`` and
                     ``has_changes`` to the file named by $GITHUB_OUTPUT

Base ref resolution order:
    --base REF, else $GITHUB_BASE_REF (tried as ``origin/<ref>`` then ``<ref>``),
    else ``origin/main`` (with ``main`` / ``origin/master`` / ``master`` fallbacks).

Exit codes:
    0  diff computed successfully (including "nothing changed")
    2  git could not compute the diff (not a repo, unknown base ref, ...)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
IMPLEMENTATIONS_DIR = "implementations"
# implementations/<slug>/<anything>
SLUG_RE = re.compile(r"^implementations/([^/]+)/")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    """Run git in ``root`` and return the completed process (text output)."""
    return subprocess.run(
        ["git", "-C", str(root), "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _ref_exists(root: Path, ref: str) -> bool:
    result = _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return result.returncode == 0


def resolve_base(root: Path, explicit: str | None) -> tuple[str | None, list[str]]:
    """Return (resolved_ref, candidates_tried)."""
    if explicit:
        candidates = [explicit]
    else:
        env = os.environ.get("GITHUB_BASE_REF", "").strip()
        if env:
            candidates = [env] if env.startswith("origin/") else [f"origin/{env}", env]
        else:
            candidates = ["origin/main", "main", "origin/master", "master"]
    for candidate in candidates:
        if _ref_exists(root, candidate):
            return candidate, candidates
    return None, candidates


def changed_paths(root: Path, base: str) -> list[str]:
    """Paths changed between merge-base(base, HEAD) and HEAD under implementations/."""
    result = _git(
        root,
        "diff",
        "--name-only",
        "--no-renames",
        "-z",
        f"{base}...HEAD",
        "--",
        f"{IMPLEMENTATIONS_DIR}/",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git diff against {base!r} failed (exit {result.returncode}): "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    return [path for path in result.stdout.split("\0") if path]


def changed_slugs(root: Path, paths: list[str]) -> list[str]:
    """Map changed paths to existing implementation slugs, sorted."""
    slugs: set[str] = set()
    for path in paths:
        match = SLUG_RE.match(path)
        if not match:
            continue
        slug = match.group(1)
        # Skip implementations that were deleted (or never existed as a dir).
        if (root / IMPLEMENTATIONS_DIR / slug).is_dir():
            slugs.add(slug)
    return sorted(slugs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print implementation slugs changed since a base git ref."
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Base git ref to diff against (default: $GITHUB_BASE_REF as origin/<ref>, else origin/main)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the slugs as a JSON array instead of space-separated text.",
    )
    parser.add_argument(
        "--github-output",
        action="store_true",
        help="Write slugs/slugs_json/has_changes outputs to $GITHUB_OUTPUT.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print the changed paths and resolved base ref to stderr.",
    )
    args = parser.parse_args(argv)

    root = REPO_ROOT
    base, candidates = resolve_base(root, args.base)
    if base is None:
        print(
            "changed_languages: could not resolve base ref "
            f"(tried: {', '.join(candidates)}). "
            "Ensure the repository history contains the base branch "
            "(e.g. actions/checkout with fetch-depth: 0) or pass --base.",
            file=sys.stderr,
        )
        return 2

    try:
        paths = changed_paths(root, base)
    except RuntimeError as exc:
        print(f"changed_languages: {exc}", file=sys.stderr)
        return 2

    if args.verbose:
        print(f"changed_languages: base={base}", file=sys.stderr)
        for path in paths:
            print(f"  changed: {path}", file=sys.stderr)

    slugs = changed_slugs(root, paths)
    slugs_json = json.dumps(slugs)

    if args.github_output:
        output_file = os.environ.get("GITHUB_OUTPUT")
        if output_file:
            with open(output_file, "a", encoding="utf-8") as fh:
                fh.write(f"slugs={' '.join(slugs)}\n")
                fh.write(f"slugs_json={slugs_json}\n")
                fh.write(f"has_changes={'true' if slugs else 'false'}\n")
        else:
            print(
                "changed_languages: --github-output requested but GITHUB_OUTPUT is not set; skipping.",
                file=sys.stderr,
            )

    if not slugs:
        print("changed_languages: no implementation changes detected.", file=sys.stderr)

    if args.json:
        print(slugs_json)
    else:
        print(" ".join(slugs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
