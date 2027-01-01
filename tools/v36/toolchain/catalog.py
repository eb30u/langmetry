"""Catalog, lock and manifest loading plus manifest extension checks."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .model import (
    KNOWN_TARGET_IDS,
    ROOT,
    SLUG_RE,
    VERSION_PIN_RE,
    Diagnostic,
    ToolchainError,
    read_json_file,
)

SCHEMA_VERSION = "1.0.0"
BUNDLED_CATALOG = Path(__file__).with_name("catalog.json")
BUNDLED_LOCK = Path(__file__).with_name("pins.lock.json")


class Catalog:
    def __init__(self, data: dict):
        if not isinstance(data, dict) or not isinstance(data.get("tools"), dict):
            raise ToolchainError(Diagnostic(
                "CONFIG_INVALID", "error", "catalog must be an object with a 'tools' object"
            ), exit_code=2)
        self.data = data
        self.tools: dict[str, dict] = data["tools"]
        self._alias_map: dict[str, str] = {}
        self._compiled_patterns: dict[str, re.Pattern] = {}
        for tool_id, spec in self.tools.items():
            if not isinstance(spec, dict):
                raise ToolchainError(Diagnostic(
                    "CONFIG_INVALID", "error", f"catalog tool {tool_id!r} must be an object"
                ), exit_code=2)
            vp = spec.get("version_pattern")
            if vp is not None:
                if not isinstance(vp, str):
                    raise ToolchainError(Diagnostic(
                        "CONFIG_INVALID", "error", f"catalog tool {tool_id!r} version_pattern must be a string"
                    ), exit_code=2)
                try:
                    self._compiled_patterns[tool_id] = re.compile(vp, flags=re.I)
                except re.error as exc:
                    raise ToolchainError(Diagnostic(
                        "CONFIG_INVALID", "error", f"catalog tool {tool_id!r} has invalid version_pattern: {exc}"
                    ), exit_code=2)
            if "probe" in spec and spec["probe"] is not None:
                probe = spec["probe"]
                if not isinstance(probe, list) or not all(isinstance(c, (list, tuple)) and c and all(isinstance(x, str) for x in c) for c in probe):
                    raise ToolchainError(Diagnostic(
                        "CONFIG_INVALID", "error", f"catalog tool {tool_id!r} probe must be a list of non-empty string lists"
                    ), exit_code=2)
            mode = spec.get("install", "system-only")
            if mode not in ("system-only", "archive"):
                raise ToolchainError(Diagnostic(
                    "CONFIG_INVALID", "error", f"catalog tool {tool_id!r} has invalid install mode {mode!r}"
                ), exit_code=2)
            aliases = spec.get("aliases", [tool_id]) or []
            if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
                raise ToolchainError(Diagnostic(
                    "CONFIG_INVALID", "error", f"catalog tool {tool_id!r} aliases invalid"
                ), exit_code=2)
            for alias in [tool_id, *aliases]:
                low = alias.strip().lower()
                if not low:
                    continue
                self._alias_map.setdefault(low, tool_id)
                if low.endswith(".exe"):
                    self._alias_map.setdefault(low[:-4], tool_id)
                elif not low.endswith((".bat", ".cmd", ".ps1")):
                    self._alias_map.setdefault(f"{low}.exe", tool_id)
        # Explicit tool IDs always win over another tool's implicit alias.
        for tool_id in self.tools:
            self._alias_map[tool_id.lower()] = tool_id

    def canonical(self, token: str | None) -> str | None:
        if not token or not isinstance(token, str):
            return None
        raw = token.strip().strip('"').lower()
        if raw in self._alias_map:
            return self._alias_map[raw]
        base = Path(raw.replace("\\", "/")).name.lower()
        return self._alias_map.get(base)

    def spec(self, tool_id: str) -> dict:
        return self.tools.get(tool_id, {})

    def compiled_pattern(self, tool_id: str) -> re.Pattern | None:
        return self._compiled_patterns.get(tool_id)

    def requirements_for_manifest(self, slug: str | None) -> dict:
        if not slug:
            return {}
        mr = self.data.get("manifest_requirements", {})
        if isinstance(mr, dict) and isinstance(mr.get(slug), dict):
            return mr[slug]
        return {}


@dataclass
class TargetLock:
    target_id: str | None
    tools: dict[str, dict]
    raw: dict = field(default_factory=dict)

    @property
    def pins(self) -> dict[str, str]:
        return {k: v["version"] for k, v in self.tools.items() if isinstance(v, dict) and v.get("version")}


def load_catalog(path: Path | str | None = None) -> Catalog:
    chosen = Path(path) if path is not None else (
        ROOT / "runtimes" / "toolchains.json"
        if (ROOT / "runtimes" / "toolchains.json").is_file() else BUNDLED_CATALOG
    )
    data = read_json_file(chosen, missing_code="CONFIG_INVALID", exit_code=2)
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ToolchainError(Diagnostic(
            "CONFIG_INVALID", "error", f"catalog schema_version must be {SCHEMA_VERSION!r} in {chosen}"
        ), exit_code=2)
    return Catalog(data)


def load_lock(path: Path | str | None = None, target_id: str | None = None) -> TargetLock:
    chosen = Path(path) if path is not None else (
        ROOT / "runtimes" / "toolchains.lock.json"
        if (ROOT / "runtimes" / "toolchains.lock.json").is_file() else BUNDLED_LOCK
    )
    data = read_json_file(chosen, missing_code="CONFIG_INVALID", exit_code=2)
    if data.get("schema_version") != SCHEMA_VERSION or not isinstance(data.get("targets", {}), dict):
        raise ToolchainError(Diagnostic(
            "CONFIG_INVALID", "error", f"invalid lock schema in {chosen}"
        ), exit_code=2)
    tools: dict[str, dict] = {}
    if target_id is not None:
        entry = data.get("targets", {}).get(target_id, {}) or {}
        if not isinstance(entry, dict) or not isinstance(entry.get("tools", {}), dict):
            raise ToolchainError(Diagnostic(
                "CONFIG_INVALID", "error", f"invalid lock target entry {target_id!r}"
            ), exit_code=2)
        tools = entry.get("tools", {}) or {}
        for key, val in tools.items():
            if not isinstance(val, dict):
                raise ToolchainError(Diagnostic(
                    "CONFIG_INVALID", "error", f"lock tool {key!r} must be an object"
                ), exit_code=2)
            ver = val.get("version")
            if ver is not None and (not isinstance(ver, str) or not VERSION_PIN_RE.match(ver)):
                raise ToolchainError(Diagnostic(
                    "INVALID_PIN", "error", f"lock pin for {key!r} is not an exact version: {ver!r}"
                ), exit_code=2)
            sha = val.get("sha256")
            if sha is not None and (not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", sha)):
                raise ToolchainError(Diagnostic(
                    "CHECKSUM_INVALID", "error", f"lock sha256 for {key!r} is malformed"
                ), exit_code=2)
    return TargetLock(target_id=target_id, tools=tools, raw=data)


def load_policy(root: Path = ROOT) -> dict:
    return read_json_file(Path(root) / "runtimes" / "policy.json", missing_code="CONFIG_INVALID", exit_code=2)


def load_manifest(slug: str, root: Path = ROOT) -> dict:
    if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug) or slug in (".", ".."):
        raise ToolchainError(Diagnostic(
            "INVALID_SLUG", "error", f"invalid implementation slug {slug!r}"
        ), exit_code=2)
    path = Path(root) / "implementations" / slug / "meta.json"
    if not path.is_file():
        raise ToolchainError(Diagnostic(
            "MANIFEST_NOT_FOUND", "error", f"manifest not found for slug {slug!r}"
        ), exit_code=1)
    meta = read_json_file(path, missing_code="MANIFEST_INVALID", exit_code=1)
    return meta


def load_manifests(root: Path = ROOT) -> list[dict]:
    impl = Path(root) / "implementations"
    if not impl.is_dir():
        return []
    out = []
    for path in sorted(impl.glob("*/meta.json")):
        meta = read_json_file(path, missing_code="MANIFEST_INVALID", exit_code=1)
        out.append(meta)
    return out


def _command_shape_ok(value, allow_none: bool = False) -> bool:
    if value is None and allow_none:
        return True
    if not isinstance(value, list) or not value:
        return False
    return all(isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd) for cmd in value)


def _iter_commands(meta: dict):
    for field_name in ("run", "build"):
        val = meta.get(field_name)
        if isinstance(val, list) and val and isinstance(val[0], str):
            yield field_name, val
        elif isinstance(val, list):
            for cmd in val:
                if isinstance(cmd, list):
                    yield field_name, cmd
    plats = meta.get("platforms")
    if isinstance(plats, dict):
        for entry in plats.values():
            if isinstance(entry, dict):
                for field_name in ("run", "build"):
                    val = entry.get(field_name)
                    if isinstance(val, list):
                        for cmd in val:
                            if isinstance(cmd, list):
                                yield field_name, cmd


def validate_manifest_extensions(meta: dict, strict: bool = False) -> list[Diagnostic]:
    """Validate optional platform/pin/placeholder extensions (legacy-safe)."""
    diags: list[Diagnostic] = []
    if not isinstance(meta, dict):
        return [Diagnostic("MANIFEST_INVALID", "error", "manifest must be an object")]

    for field_name in ("run", "build"):
        if field_name in meta and meta[field_name] is not None:
            if not _command_shape_ok(meta[field_name], allow_none=(field_name == "build")):
                diags.append(Diagnostic("COMMAND_SHAPE_INVALID", "error", f"{field_name} has invalid command shape"))

    plats = meta.get("platforms")
    if plats is not None:
        if not isinstance(plats, dict):
            diags.append(Diagnostic("COMMAND_SHAPE_INVALID", "error", "platforms must be an object"))
        else:
            for key, entry in plats.items():
                if key not in KNOWN_TARGET_IDS and key != "any":
                    diags.append(Diagnostic("TARGET_UNSUPPORTED", "error", f"unknown platform key {key!r}"))
                    continue
                if not isinstance(entry, dict):
                    diags.append(Diagnostic("COMMAND_SHAPE_INVALID", "error", f"platform {key!r} must be an object"))
                    continue
                for sub in ("run", "build"):
                    if sub in entry and entry[sub] is not None and not _command_shape_ok(entry[sub]):
                        diags.append(Diagnostic(
                            "COMMAND_SHAPE_INVALID", "error", f"platforms.{key}.{sub} has invalid command shape"
                        ))
                pins = entry.get("toolchain_pins")
                if pins is not None:
                    diags.extend(_validate_pin_map(pins))

    pins = meta.get("toolchain_pins")
    if pins is not None:
        diags.extend(_validate_pin_map(pins))

    dep_pins = meta.get("dependency_pins")
    if dep_pins is not None:
        if not isinstance(dep_pins, dict):
            diags.append(Diagnostic("DEP_PIN_INVALID", "error", "dependency_pins must be an object"))
        else:
            for dep_name, spec in dep_pins.items():
                if not isinstance(spec, dict) or not isinstance(spec.get("version"), str) or not VERSION_PIN_RE.fullmatch(spec["version"]):
                    diags.append(Diagnostic("DEP_PIN_INVALID", "error", f"dependency {dep_name!r} requires an exact version pin"))
                sha = spec.get("sha256") if isinstance(spec, dict) else None
                if sha is not None and (not isinstance(sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", sha)):
                    diags.append(Diagnostic("DEP_PIN_INVALID", "error", f"dependency {dep_name!r} sha256 must be 64 hex chars"))

    for _field, cmd in _iter_commands(meta):
        for idx, arg in enumerate(cmd):
            if not isinstance(arg, str):
                continue
            placeholders = re.findall(r"\{tool:([^}]*)\}", arg)
            cleaned = re.sub(r"\{tool:[^}]*\}", "", arg)
            if "{tool:" in cleaned:
                diags.append(Diagnostic("PLACEHOLDER_INVALID", "error", f"malformed tool placeholder in {arg!r}"))
            for ref in placeholders:
                if not TOOL_REF_OK(ref):
                    diags.append(Diagnostic("PLACEHOLDER_INVALID", "error", f"invalid tool reference {ref!r}"))
            parts = re.split(r"[\\/]", arg)
            if ".." in parts:
                diags.append(Diagnostic(
                    "COMMAND_PATH_ESCAPE", "error" if strict else "warning",
                    f"command argument escapes directory with '..': {arg!r}",
                    hint="prefer {tool:<id>} placeholders for portable roots",
                ))
            if re.match(r"^[A-Za-z]:[\\/]", arg) or arg.startswith("\\\\"):
                diags.append(Diagnostic(
                    "COMMAND_ABSOLUTE_PATH", "error" if strict else "warning",
                    f"command argument hardcodes machine absolute path: {arg!r}",
                    hint="prefer {tool:<id>} placeholders or PATH resolution",
                ))
    # De-duplicate repeated arg warnings deterministically.
    dedup = []
    keys = set()
    for d in diags:
        k = (d.code, d.message, d.severity)
        if k not in keys:
            keys.add(k)
            dedup.append(d)
    return dedup


TOOL_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def TOOL_REF_OK(ref: str) -> bool:
    return bool(TOOL_REF_RE.fullmatch(ref)) and ref not in (".", "..")


def _validate_pin_map(pins) -> list[Diagnostic]:
    out = []
    if not isinstance(pins, dict):
        return [Diagnostic("INVALID_PIN", "error", "toolchain_pins must be an object")]
    for key, val in pins.items():
        if not isinstance(val, str) or not VERSION_PIN_RE.fullmatch(val):
            out.append(Diagnostic(
                "INVALID_PIN", "error", f"pin for {key!r} must be an exact numeric version, got {val!r}",
                tool=str(key),
            ))
    return out
