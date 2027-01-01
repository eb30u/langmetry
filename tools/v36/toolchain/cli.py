"""CLI for the V3.6 section 9 toolchain layer: doctor/list/check/install/prepare/smoke.

Run with: py -3.12 -B -m tools.v36.toolchain <command> [--json] (Python >= 3.12)
Exit codes: 0 ok, 1 validation/checksum/pin/tool failure, 2 usage/config error.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

from .model import (
    ROOT,
    SCHEMA_VERSION,
    SLUG_RE,
    Diagnostic,
    Target,
    ToolchainError,
    build_policy_env,
    environment_id,
    path_label,
    read_json_file,
    target_from_id,
)
from .catalog import load_catalog, load_lock, load_manifest, load_policy, validate_manifest_extensions
from .resolve import detect_target, check_requirements, resolve_tool
from .version import probe_version
from .cache import (
    cache_root,
    disk_usage,
    install_archive,
    plan_install,
    prepare,
    verify_cached_install,
)

PROJECT_VALIDATOR = None


def _load_project_validator():
    global PROJECT_VALIDATOR
    if PROJECT_VALIDATOR is not None:
        return PROJECT_VALIDATOR
    script = ROOT / "scripts" / "validate_manifests.py"
    if not script.is_file():
        return None
    spec = importlib.util.spec_from_file_location("langmetry_validate_manifests", script)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    PROJECT_VALIDATOR = mod
    return mod


def _split_values(values) -> list[str]:
    out = []
    for item in values or []:
        for part in str(item).split(","):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def _target_from_args(args) -> Target:
    env_name = getattr(args, "environment", None)
    if args.target:
        return target_from_id(args.target, env_name or "native")
    return detect_target(execution_environment=env_name)


def _dedupe_dict_diags(items: list[dict]) -> list[dict]:
    out = []
    seen = set()
    for d in items:
        key = (d.get("code"), d.get("message"))
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def _make_envelope(command: str, target_label: str, env_id: str, ok: bool,
                   diagnostics: list[Diagnostic], data: dict) -> dict:
    diags = _dedupe_dict_diags([d.as_dict() for d in diagnostics])
    ok = ok and not any(d.get("severity") == "error" for d in diags)
    return {
        "command": command,
        "schema_version": SCHEMA_VERSION,
        "target": target_label,
        "environment_id": env_id,
        "ok": ok,
        "diagnostics": diags,
        "data": data,
    }


def _emit(env: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(env, indent=2, sort_keys=False))
        return
    print(f"command: {env['command']}  target: {env['environment_id']}  status: {'OK' if env['ok'] else 'FAIL'}")
    data = env["data"]
    for row in data.get("tools", []) if isinstance(data.get("tools"), list) else []:
        print(f"  {row.get('id') or row.get('tool')}: state={row.get('state', row.get('status', row.get('action')))} version={row.get('pinned_version') or row.get('version') or '-'} path={row.get('path_label', '-')}")
    for row in data.get("results", []) if isinstance(data.get("results"), list) else []:
        print(f"  {row.get('tool', row.get('slug', '?'))}: {row.get('status', 'ok')}")
    for row in data.get("manifests", []) if isinstance(data.get("manifests"), list) else []:
        print(f"  {row.get('slug')}: {'PASS' if row.get('ok') else 'FAIL'}")
    for d in env["diagnostics"]:
        print(f"  [{d['severity'].upper()}] {d['code']}" + (f" ({d['tool']})" if d.get("tool") else "") + f": {d['message']}")


def _manifest_tools(args, root: Path, catalog) -> list[str]:
    tools = _split_values(getattr(args, "tools", None))
    langs = _split_values(getattr(args, "lang", None))
    for lang in langs:
        if not SLUG_RE.fullmatch(lang):
            raise ToolchainError(Diagnostic("INVALID_SLUG", "error", f"invalid slug {lang!r}"), exit_code=2)
        meta = load_manifest(lang, root=root)
        for t in meta.get("toolchain") or []:
            tid = catalog.canonical(str(t)) or str(t)
            if tid not in tools:
                tools.append(tid)
    return tools


def _cmd_doctor(args, target, catalog, lock, cdir) -> tuple[bool, list[Diagnostic], dict, int]:
    env = os.environ.copy()
    diags: list[Diagnostic] = []
    tools_in = _split_values(getattr(args, "tools", None))
    tool_ids = sorted({catalog.canonical(t) or t for t in tools_in}) if tools_in else sorted(catalog.tools)
    rows = []
    for tid in tool_ids:
        rt = resolve_tool(tid, target, lock, catalog, env=env, cache_dir=cdir)
        # Missing catalog tools are warnings in doctor (diagnostic detail, not host failure).
        for d in rt.diagnostics:
            if d.code == "TOOL_NOT_FOUND":
                diags.append(Diagnostic(d.code, "warning", d.message, tool=d.tool, hint="install manually or provide pinned archive lock entry"))
            else:
                diags.append(d)
        ver = None
        if rt.executable is not None and getattr(args, "probe", False):
            obs = probe_version(rt, target, env, catalog)
            ver = obs.version
            if obs.status != "passed":
                diags.append(Diagnostic("PROBE_FAILED", "warning", obs.reason or "probe failed", tool=tid))
        rows.append({
            "id": tid, "kind": catalog.spec(tid).get("kind"),
            "state": "cache" if rt.source == "cache" else ("system" if rt.executable else "missing"),
            "version": ver, "pinned_version": (lock.tools.get(tid) or {}).get("version"),
            "path_label": path_label(rt.executable, cdir),
        })
    policy = load_policy()
    _, stripped = build_policy_env(env, policy, purpose="run")
    usage = disk_usage(cdir)
    ok = not any(d.severity == "error" for d in diags)
    return ok, diags, {"cache_root": "<CACHE>", "usage": usage, "stripped_secret_env_count": len(stripped), "tools": rows}, (0 if ok else 1)


def _cmd_list(args, target, catalog, lock, cdir) -> tuple[bool, list[Diagnostic], dict, int]:
    env = os.environ.copy()
    tools_in = _split_values(getattr(args, "tools", None))
    ids = {t for t in (sorted({catalog.canonical(x) or x for x in tools_in}) if tools_in else sorted(set(catalog.tools) | set(lock.tools)))}
    usage = disk_usage(cdir)
    rows = []
    for tid in sorted(ids):
        rt = resolve_tool(tid, target, lock, catalog, env=env, cache_dir=cdir)
        entry = lock.tools.get(tid) or {}
        rows.append({
            "id": tid, "kind": catalog.spec(tid).get("kind"),
            "install": entry.get("install") or catalog.spec(tid).get("install", "system-only"),
            "pinned_version": entry.get("version"),
            "state": "cache" if rt.source == "cache" else ("system" if rt.executable else "missing"),
            "source": rt.source, "path_label": path_label(rt.executable, cdir),
            "size_bytes": usage["tools"].get(tid, 0),
        })
    data = {"tools": rows}
    if getattr(args, "usage", False):
        data["usage"] = usage
    return True, [], data, 0


def _project_manifest_errors(meta: dict, meta_path: Path, lang_dir: Path, root: Path) -> list[Diagnostic]:
    if root.resolve() != ROOT.resolve():
        return []
    mod = _load_project_validator()
    if mod is None:
        return []
    errors = mod.Errors()
    schema = mod.load_json(mod.SCHEMA_PATH, errors)
    if schema is None:
        return [Diagnostic("MANIFEST_INVALID", "error", e) for e in errors.items]
    mod.validate_manifest(meta, meta_path, lang_dir, schema, errors)
    return [Diagnostic("MANIFEST_INVALID", "error", e) for e in errors.items]


def _cmd_check(args, target, catalog, lock, cdir) -> tuple[bool, list[Diagnostic], dict, int]:
    root = Path(getattr(args, "root", None) or ROOT)
    slugs = _split_values(getattr(args, "lang", None))
    for s in slugs:
        if not SLUG_RE.fullmatch(s):
            raise ToolchainError(Diagnostic("INVALID_SLUG", "error", f"invalid slug {s!r}"), exit_code=2)

    all_diags: list[Diagnostic] = []
    manifest_rows = []
    if slugs:
        targets_to_check = []
        for slug in slugs:
            try:
                meta = load_manifest(slug, root=root)
            except ToolchainError as exc:
                if exc.diagnostic.code == "INVALID_SLUG":
                    raise
                all_diags.append(exc.diagnostic)
                manifest_rows.append({"slug": slug, "ok": False, "diagnostics": [exc.diagnostic.as_dict()]})
                continue
            targets_to_check.append((slug, meta))
    elif getattr(args, "all", False):
        impl_root = root / "implementations"
        paths = sorted(impl_root.glob("*/meta.json")) if impl_root.is_dir() else []
        if not paths:
            raise ToolchainError(Diagnostic("MANIFEST_NOT_FOUND", "error", f"no manifests found under {impl_root}"), exit_code=1)
        targets_to_check = []
        for mp in paths:
            meta = read_json_file(mp, missing_code="MANIFEST_INVALID", exit_code=1)
            targets_to_check.append((meta.get("slug") or mp.parent.name, meta))
    else:
        targets_to_check = []

    for slug, meta in targets_to_check:
        cwd = root / "implementations" / slug
        ext_diags = validate_manifest_extensions(meta, strict=getattr(args, "strict", False))
        req_diags = check_requirements(
            meta, target, lock, catalog, env=os.environ.copy(), cwd=cwd,
            cache_dir=cdir, probe=getattr(args, "probe", False),
        )
        proj_diags = _project_manifest_errors(meta, cwd / "meta.json", cwd, root)
        m_diags = ext_diags + req_diags + proj_diags
        m_diag_dicts = _dedupe_dict_diags([d.as_dict() for d in m_diags])
        m_ok = not any(d.get("severity") == "error" for d in m_diag_dicts)
        manifest_rows.append({"slug": slug, "ok": m_ok, "diagnostics": m_diag_dicts})
        all_diags.extend(Diagnostic(
            d["code"], d["severity"], d["message"], d.get("tool"), d.get("expected"), d.get("observed"),
        ) for d in m_diag_dicts)

    if not slugs and not getattr(args, "all", False):
        tool_names = _split_values(getattr(args, "tools", None))
        if not tool_names:
            raise ToolchainError(Diagnostic("CONFIG_INVALID", "error", "check requires --lang, --all or --tools"), exit_code=2)
        for t in tool_names:
            tool_ok = True
            rt = resolve_tool(t, target, lock, catalog, env=os.environ.copy(), cache_dir=cdir)
            tool_diags: list[Diagnostic] = []
            for d in rt.diagnostics:
                if d.severity == "error":
                    tool_diags.append(d)
                    tool_ok = False
            if getattr(args, "probe", False):
                if rt.executable is None:
                    tool_ok = False
                else:
                    obs = probe_version(rt, target, os.environ.copy(), catalog)
                    if obs.status != "passed":
                        d = Diagnostic("PROBE_FAILED", "error", obs.reason or "probe failed", tool=t)
                        tool_diags.append(d)
                        tool_ok = False
                    else:
                        pin = (lock.tools.get(rt.tool_id) or {}).get("version")
                        if pin and obs.version != pin:
                            d = Diagnostic("PIN_MISMATCH", "error", f"observed {obs.version} != lock pin {pin}", tool=t, expected=pin, observed=obs.version)
                            tool_diags.append(d)
                            tool_ok = False
            if not tool_ok and not tool_diags:
                tool_diags.append(Diagnostic("TOOL_NOT_FOUND", "error", f"tool {t} check failed", tool=t))
            tdicts = _dedupe_dict_diags([d.as_dict() for d in tool_diags])
            all_diags.extend(tool_diags)
            manifest_rows.append({"slug": f"tool:{t}", "ok": tool_ok and not any(d["severity"] == "error" for d in tdicts), "diagnostics": tdicts})

    all_diags = [Diagnostic(d["code"], d["severity"], d["message"], d.get("tool"), d.get("expected"), d.get("observed")) for d in _dedupe_dict_diags([d.as_dict() for d in all_diags])]
    ok = not any(d.severity == "error" for d in all_diags) and all(r["ok"] for r in manifest_rows)
    return ok, all_diags, {"manifests": manifest_rows}, (0 if ok else 1)


def _cmd_install(args, target, catalog, lock, cdir) -> tuple[bool, list[Diagnostic], dict, int]:
    root = Path(getattr(args, "root", None) or ROOT)
    selected = _manifest_tools(args, root, catalog) or sorted(lock.tools)
    if not selected:
        raise ToolchainError(Diagnostic("TOOLS_REQUIRED", "error", "install requires --tools or --lang (or non-empty lock)"), exit_code=2)
    dry_run = args.dry_run or not args.apply
    plan = plan_install(lock, target, catalog, selected_tools=selected, cache_dir=cdir)
    if dry_run:
        data = {"dry_run": True, "entries": plan.entries, "plan_diagnostics": [d.as_dict() for d in plan.diagnostics]}
        ok = not any(d.severity == "error" for d in plan.diagnostics)
        return ok, list(plan.diagnostics), data, (0 if ok else 1)

    results = []
    diags: list[Diagnostic] = []
    for entry in plan.entries:
        tool = entry["tool"]
        if entry["action"] == "manual-system-only":
            results.append({"tool": tool, "status": "manual-system-only", "hint": entry.get("hint")})
            continue
        if entry["action"] == "blocked":
            for d in plan.diagnostics:
                if d.tool == tool:
                    diags.append(d)
            results.append({"tool": tool, "status": "failed"})
            continue
        raw = lock.tools[tool]
        asset = dict(raw)
        asset.update({"tool": tool, "target": target.target_id, "environment": target.environment})
        if "install" not in asset and "archive" not in asset:
            asset["archive"] = catalog.spec(tool).get("archive")
        if "strip_components" not in asset:
            asset["strip_components"] = catalog.spec(tool).get("strip_components", 0)
        if "executables" not in asset:
            asset["executables"] = catalog.spec(tool).get("executables", {})
        try:
            out = install_archive(asset, cdir, dry_run=False, offline=args.offline)
            results.append({"tool": tool, "status": "reused" if out.get("reused") else "installed", "version": out.get("version")})
        except ToolchainError as exc:
            diags.append(exc.diagnostic)
            results.append({"tool": tool, "status": "failed", "error": exc.diagnostic.message})
    ok = not any(d.severity == "error" for d in diags) and all(r.get("status") != "failed" for r in results)
    return ok, diags, {"dry_run": False, "results": results}, (0 if ok else 1)


def _cmd_prepare(args, target, catalog, lock, cdir) -> tuple[bool, list[Diagnostic], dict, int]:
    root = Path(getattr(args, "root", None) or ROOT)
    selected = _manifest_tools(args, root, catalog) or sorted(lock.tools)
    if args.dry_run:
        plan = plan_install(lock, target, catalog, selected_tools=selected, cache_dir=cdir)
        ok = not any(d.severity == "error" for d in plan.diagnostics)
        return ok, list(plan.diagnostics), {"dry_run": True, "entries": plan.entries}, (0 if ok else 1)
    report = prepare(
        target, selected, lock, catalog, cdir,
        resume=args.resume, state_path=args.state, offline=args.offline,
        env=os.environ.copy(), probe=args.probe,
    )
    data = report.as_dict()
    data["dry_run"] = False
    return report.ok, list(report.diagnostics), data, (0 if report.ok else 1)


def _cmd_smoke(args, target, catalog, lock, cdir) -> tuple[bool, list[Diagnostic], dict, int]:
    root = Path(getattr(args, "root", None) or ROOT)
    selected = _manifest_tools(args, root, catalog) or sorted(lock.tools)
    if not selected:
        raise ToolchainError(Diagnostic("TOOLS_REQUIRED", "error", "smoke requires --tools or --lang (or non-empty lock)"), exit_code=2)
    results = []
    diags: list[Diagnostic] = []
    env = os.environ.copy()
    for tool in selected:
        rt = resolve_tool(tool, target, lock, catalog, env=env, cache_dir=cdir)
        if rt.executable is None:
            d = Diagnostic("TOOL_NOT_FOUND", "error", f"tool {tool} not found for smoke probe", tool=tool)
            diags.append(d)
            results.append({"tool": tool, "ok": False, "status": "unavailable", "version": None})
            continue
        obs = probe_version(rt, target, env, catalog, timeout=args.timeout)
        ok = obs.status == "passed"
        reason = obs.reason
        pin = (lock.tools.get(rt.tool_id) or {}).get("version")
        if ok and pin and obs.version != pin:
            ok = False
            reason = f"observed version {obs.version} != pinned {pin}"
            d = Diagnostic("PIN_MISMATCH", "error", reason, tool=tool, expected=pin, observed=obs.version)
            diags.append(d)
        elif not ok:
            diags.append(Diagnostic("PROBE_FAILED", "error", reason or "probe failed", tool=tool))
        results.append({"tool": tool, "ok": ok, "status": obs.status, "version": obs.version, "reason": reason})
    all_ok = all(r["ok"] for r in results)
    return all_ok, diags, {"results": results}, (0 if all_ok else 1)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="toolchain", description="V3.6 lightweight toolchain management (no untrusted scripts, no OS changes)")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--json", action="store_true")
        p.add_argument("--target", help="target id e.g. windows-x86_64, linux-x86_64, linux-arm64")
        p.add_argument("--environment", help="execution environment id: native, wsl2, container-linux")
        p.add_argument("--catalog", help="catalog JSON path")
        p.add_argument("--lock", help="lock JSON path")
        p.add_argument("--cache", help="cache root directory")
        p.add_argument("--tools", nargs="+", help="tool names/IDs (space or comma separated)")
        p.add_argument("--lang", nargs="+", help="implementation slugs from manifests")
        p.add_argument("--root", default=str(ROOT), help="repository root for manifests")

    p = sub.add_parser("doctor"); common(p); p.add_argument("--probe", action="store_true")
    p = sub.add_parser("list"); common(p); p.add_argument("--usage", action="store_true")
    p = sub.add_parser("check"); common(p); p.add_argument("--all", action="store_true"); p.add_argument("--probe", action="store_true"); p.add_argument("--strict", action="store_true")
    p = sub.add_parser("install"); common(p); p.add_argument("--dry-run", action="store_true"); p.add_argument("--apply", action="store_true"); p.add_argument("--offline", action="store_true")
    p = sub.add_parser("prepare"); common(p); p.add_argument("--dry-run", action="store_true"); p.add_argument("--resume", dest="resume", action="store_true", default=True); p.add_argument("--no-resume", dest="resume", action="store_false"); p.add_argument("--offline", action="store_true"); p.add_argument("--probe", action="store_true"); p.add_argument("--state")
    p = sub.add_parser("smoke"); common(p); p.add_argument("--timeout", type=float, default=5.0)
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "json", False))
    target_label = getattr(args, "target", None) or "unknown"
    env_id_label = target_label

    try:
        target = _target_from_args(args)
        target_label = target.target_id
        env_id_label = environment_id(target)
        catalog = load_catalog(args.catalog)
        lock = load_lock(args.lock, target.target_id)
        cdir = Path(args.cache) if args.cache else cache_root()

        handlers = {
            "doctor": _cmd_doctor, "list": _cmd_list, "check": _cmd_check,
            "install": _cmd_install, "prepare": _cmd_prepare, "smoke": _cmd_smoke,
        }
        ok, diags, data, code = handlers[args.command](args, target, catalog, lock, cdir)
        env = _make_envelope(args.command, target_label, env_id_label, ok, diags, data)
        _emit(env, as_json)
        return int(code)
    except ToolchainError as exc:
        code = exc.exit_code
        ok = False
        env = _make_envelope(getattr(args, "command", "toolchain"), target_label, env_id_label, ok, [exc.diagnostic], {"error": exc.diagnostic.message})
        _emit(env, as_json)
        return int(code)
    except (OSError, ValueError) as exc:
        code = 2
        env = _make_envelope(getattr(args, "command", "toolchain"), target_label, env_id_label, False, [Diagnostic("CONFIG_INVALID", "error", str(exc))], {})
        _emit(env, as_json)
        return code
    except Exception as exc:  # JSON-mode boundary: never leak tracebacks out of cli.main
        code = 1
        diag = Diagnostic("INTERNAL_ERROR", "error", f"{type(exc).__name__}: {exc}")
        env = _make_envelope(getattr(args, "command", "toolchain"), target_label, env_id_label, False, [diag], {})
        _emit(env, as_json)
        return code


if __name__ == "__main__":
    raise SystemExit(main())
