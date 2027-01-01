"""Langmetry V3.6 lightweight section 9 toolchain management layer (stdlib only)."""
from .model import (
    Diagnostic,
    InstallPlan,
    PrepareReport,
    ResolvedCommand,
    Target,
    ToolchainError,
    ToolResolution,
    VersionObservation,
    build_policy_env,
    environment_id,
    target_from_id,
)
from .catalog import (
    Catalog,
    TargetLock,
    load_catalog,
    load_lock,
    load_manifest,
    load_manifests,
    load_policy,
    validate_manifest_extensions,
)
from .version import normalize_version, probe_version
from .resolve import (
    check_requirements,
    detect_target,
    pick_command,
    resolve_command,
    resolve_tool,
    select_alternative,
    verify_pins,
)
from .cache import (
    cache_root,
    disk_usage,
    find_cached_install,
    install_archive,
    plan_install,
    prepare,
    verify_archive_sha256,
    verify_cached_install,
)

__all__ = [
    "Catalog", "Diagnostic", "InstallPlan", "PrepareReport", "ResolvedCommand",
    "Target", "TargetLock", "ToolchainError", "ToolResolution", "VersionObservation",
    "build_policy_env", "cache_root", "check_requirements", "detect_target",
    "disk_usage", "environment_id", "find_cached_install", "install_archive",
    "load_catalog", "load_lock", "load_manifest", "load_manifests", "load_policy",
    "normalize_version", "pick_command", "plan_install", "prepare", "probe_version",
    "resolve_command", "resolve_tool", "select_alternative", "target_from_id",
    "validate_manifest_extensions", "verify_archive_sha256", "verify_cached_install",
    "verify_pins",
]
