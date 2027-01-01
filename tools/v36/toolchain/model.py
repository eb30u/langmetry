"""Core data types and helpers for the V3.6 toolchain management layer.

Stdlib only. Never mutates OS configuration or runs shell scripts.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_VERSION = "1.0.0"
KNOWN_OS = frozenset({"windows", "linux", "macos"})
KNOWN_ARCH = frozenset({"x86_64", "arm64"})
KNOWN_TARGET_IDS = frozenset(f"{o}-{a}" for o in KNOWN_OS for a in KNOWN_ARCH)
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SAFE_COMPONENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
VERSION_PIN_RE = re.compile(r"^\d+(?:\.\d+){1,3}(?:[-+._][0-9A-Za-z._-]+)?$")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
TOOL_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

ESSENTIAL_BUILD_ENV = [
    "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "ProgramFiles",
    "ProgramFiles(x86)", "ProgramData", "ComSpec", "PATHEXT", "SystemDrive",
    "windir", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "USERNAME", "OS",
]
SENSITIVE_ENV_RE = re.compile(
    r"(TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API_?KEY|ACCESS_?KEY|PRIVATE_?KEY)", re.I
)


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str = "error"
    message: str = ""
    tool: str | None = None
    expected: str | None = None
    observed: str | None = None
    searched: tuple[str, ...] = ()
    hint: str | None = None

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "tool": self.tool,
            "expected": self.expected,
            "observed": self.observed,
            "searched": list(self.searched),
            "hint": self.hint,
        }


class ToolchainError(Exception):
    """Structured error carrying a diagnostic and process exit code."""

    def __init__(self, diagnostic: Diagnostic | str, exit_code: int = 1):
        if isinstance(diagnostic, str):
            diagnostic = Diagnostic(
                "CONFIG_INVALID" if exit_code == 2 else "TOOLCHAIN_ERROR",
                "error",
                diagnostic,
            )
        super().__init__(diagnostic.message or diagnostic.code)
        self.diagnostic = diagnostic
        self.exit_code = exit_code


@dataclass(frozen=True)
class Target:
    os: str
    arch: str
    environment: str = "native"

    def __post_init__(self):
        if self.os not in KNOWN_OS or self.arch not in KNOWN_ARCH:
            raise ToolchainError(Diagnostic(
                "TARGET_UNSUPPORTED", "error", f"unsupported target {self.os}-{self.arch}"
            ), exit_code=2)
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.environment or ""):
            raise ToolchainError(Diagnostic(
                "TARGET_UNSUPPORTED", "error", f"invalid environment id {self.environment!r}"
            ), exit_code=2)

    @property
    def target_id(self) -> str:
        return f"{self.os}-{self.arch}"


def target_from_id(target_id: str, environment: str = "native") -> Target:
    if not isinstance(target_id, str) or "-" not in target_id:
        raise ToolchainError(Diagnostic(
            "TARGET_UNSUPPORTED", "error", f"invalid target id {target_id!r}"
        ), exit_code=2)
    os_name, arch = target_id.split("-", 1)
    return Target(os_name.lower(), arch.lower(), environment)


def environment_id(target: Target) -> str:
    return f"{target.target_id}/{target.environment}"


@dataclass
class ResolvedCommand:
    argv: list[str]
    executable: Path | None
    source: str
    tool_id: str | None = None
    version: str | None = None
    rejections: list[Diagnostic] = field(default_factory=list)
    expected_version: str | None = None

    @property
    def ok(self) -> bool:
        return self.executable is not None

    def as_dict(self) -> dict:
        return {
            "argv": list(self.argv),
            "executable": str(self.executable) if self.executable is not None else None,
            "source": self.source,
            "tool_id": self.tool_id,
            "version": self.version,
            "expected_version": self.expected_version,
            "ok": self.ok,
            "rejections": [d.as_dict() for d in self.rejections],
        }


@dataclass
class ToolResolution:
    """Tool resolution result.

    ``version`` is populated ONLY by an explicit version observation (probe);
    lock pins live in ``expected_version``. For ``source == "cache"``,
    ``verified_sha256`` is the SHA-256 of the returned executable file and
    ``archive_sha256`` is the verified source-archive SHA-256 from the lock.
    """

    tool_id: str
    version: str | None
    executable: Path | None
    source: str
    verified_sha256: str | None = None
    diagnostics: list[Diagnostic] = field(default_factory=list)
    expected_version: str | None = None
    archive_sha256: str | None = None

    def __post_init__(self):
        self.diagnostics = list(self.diagnostics)

    def as_dict(self) -> dict:
        return {
            "tool_id": self.tool_id,
            "version": self.version,
            "expected_version": self.expected_version,
            "executable": str(self.executable) if self.executable is not None else None,
            "source": self.source,
            "verified_sha256": self.verified_sha256,
            "archive_sha256": self.archive_sha256,
            "diagnostics": [d.as_dict() for d in self.diagnostics],
        }


@dataclass
class VersionObservation:
    tool_id: str
    resolved_executable: Path | None
    version: str | None
    status: str
    command: tuple[str, ...] | None = None
    reason: str | None = None

    def as_dict(self) -> dict:
        return {
            "tool_id": self.tool_id,
            "resolved_executable": str(self.resolved_executable) if self.resolved_executable is not None else None,
            "version": self.version,
            "status": self.status,
            "command": list(self.command) if self.command else None,
            "reason": self.reason,
        }


@dataclass
class InstallPlan:
    target_id: str
    dry_run: bool
    entries: list[dict]
    diagnostics: list[Diagnostic] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "target": self.target_id,
            "dry_run": self.dry_run,
            "entries": self.entries,
            "diagnostics": [d.as_dict() for d in self.diagnostics],
        }


@dataclass
class PrepareReport:
    ok: bool
    target_id: str
    results: list[dict]
    diagnostics: list[Diagnostic] = field(default_factory=list)
    state_path: str | None = None

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "target": self.target_id,
            "results": self.results,
            "diagnostics": [d.as_dict() for d in self.diagnostics],
            "state_path": self.state_path,
        }


def env_get(env: dict, name: str) -> str | None:
    if not env:
        return None
    if name in env and env[name] is not None:
        return str(env[name])
    low = name.lower()
    for k, v in env.items():
        if str(k).lower() == low and v is not None:
            return str(v)
    return None


def build_policy_env(source_env: dict, policy: dict, purpose: str = "run",
                     extra_allow=()) -> tuple[dict[str, str], list[str]]:
    """Mirror benchmarks.runner.bench.build_env with optional extra allowlist."""
    allow = {str(x).lower() for x in policy.get("env_allowlist", [])}
    if purpose == "build":
        allow.update(x.lower() for x in ESSENTIAL_BUILD_ENV)
    allow.update(str(x).lower() for x in extra_allow)
    deny = policy.get("env_denylist", [])

    def denied(name: str) -> bool:
        low = name.lower()
        return any(fnmatch.fnmatch(low, str(p).lower()) for p in deny)

    env: dict[str, str] = {}
    stripped: list[str] = []
    for key, value in source_env.items():
        key = str(key)
        if denied(key):
            stripped.append(key)
            continue
        if key.lower() in allow:
            env[key] = str(value)
    env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    env["DOTNET_NOLOGO"] = "1"
    return env, sorted(set(stripped))


def clean_probe_env(source_env: dict) -> dict[str, str]:
    out = {}
    for k, v in (source_env or {}).items():
        if not SENSITIVE_ENV_RE.search(str(k)):
            out[str(k)] = str(v)
    return out


def read_json_file(path: Path, missing_code: str = "CONFIG_INVALID", exit_code: int = 2) -> dict:
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ToolchainError(Diagnostic(
            missing_code, "error", f"file not found: {path}"
        ), exit_code=exit_code)
    except OSError as exc:
        raise ToolchainError(Diagnostic(
            missing_code, "error", f"cannot read {path}: {exc}"
        ), exit_code=exit_code)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolchainError(Diagnostic(
            missing_code, "error", f"invalid JSON in {path}: {exc}"
        ), exit_code=exit_code)
    if not isinstance(data, dict):
        raise ToolchainError(Diagnostic(
            missing_code, "error", f"top-level JSON object required in {path}"
        ), exit_code=exit_code)
    return data


def write_json_atomic(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def sanitize_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    if parts.scheme == "file":
        return None
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def path_label(path: Path | str | None, cache_dir: Path | str | None = None) -> str | None:
    if path is None:
        return None
    p = Path(path)
    if cache_dir is not None:
        try:
            rel = p.relative_to(Path(cache_dir))
            return f"<CACHE>/{rel.as_posix()}"
        except ValueError:
            pass
    return str(p)
