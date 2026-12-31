"""Centralized filesystem path resolution for vertex_orchestrator.

Every filesystem boundary in this package resolves through this module so
that hardcoded, machine-specific locations are defined in exactly one
place and can be overridden with environment variables.

Environment overrides:
    ORCHESTRATOR_ALLOWED_BASE     Base directory EDIT tasks are confined to
    ORCHESTRATOR_DEVELOPMENT_BASE Root searched for recovery repositories
    ORCHESTRATOR_RECOVERY_REPO    Explicit recovery repository path
    ORCHESTRATOR_TELEMETRY_LOG    Telemetry JSONL sink (``/telemetry`` routes)
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

__all__ = [
    "RECOVERY_REPO_NAMES",
    "allowed_base",
    "development_bases",
    "is_within",
    "normalize",
    "recovery_repo",
    "recovery_repo_candidates",
    "repo_root",
    "telemetry_log_file",
    "user_home",
]

RECOVERY_REPO_NAMES = (
    "MasterRecovery3",
    "MasterRecovery3_SSOT",
    "MasterRecovery2",
)


def _env(name: str) -> str:
    """Read an environment variable, treating whitespace-only as unset."""
    return os.environ.get(name, "").strip()


def user_home() -> Path:
    """Return the current user's home directory across platforms.

    ``USERPROFILE`` wins on Windows and ``HOME`` elsewhere. A blank value is
    treated as unset so it cannot silently produce a relative or literal
    ``"  "`` path. ``HOMEDRIVE``/``HOMEPATH`` and ``Path.home()`` act as
    final fallbacks because ``Path.home()`` itself trusts ``USERPROFILE``
    verbatim and would otherwise return a relative path.
    """
    for var in ("USERPROFILE", "HOME"):
        raw = _env(var)
        if raw:
            return Path(raw)

    drive, home_path = _env("HOMEDRIVE"), _env("HOMEPATH")
    if drive and home_path:
        return Path(drive + home_path)

    home = Path.home()
    if str(home) not in ("", ".", "~") and not home.is_absolute():
        resolved = _env("USERPROFILE") or _env("HOME")
        if resolved:
            return Path(resolved)
    return home if home.is_absolute() else Path(os.path.abspath(os.path.expanduser("~")))


def normalize(path: str | os.PathLike) -> Path:
    """Fully resolve a path: absolute, symlink-free, and ``..``-collapsed.

    Strips a Windows ``\\\\?\\`` extended-length prefix on every platform so
    that the same logical path compares equal whether or not the prefix is
    present (including when path strings are normalized under Linux CI).
    """
    text = os.fspath(path)
    if text.startswith("\\\\?\\"):
        stripped = text[4:]
        if stripped.startswith("UNC\\"):
            stripped = "\\\\" + stripped[4:]
        text = stripped
    return Path(os.path.realpath(text))


def is_within(base: str | os.PathLike, target: str | os.PathLike) -> bool:
    """Return True only when ``target`` is ``base`` or sits beneath it.

    Unlike a string ``startswith`` comparison, this rejects sibling
    directories that merely share a name prefix (``.../base-evil``) and
    collapses ``..`` traversal before comparing. Comparison is
    case-insensitive where the platform is, and targets on a different
    drive raise inside ``commonpath`` and are reported as outside.
    """
    base_path = os.path.normcase(str(normalize(base)))
    target_path = os.path.normcase(str(normalize(target)))
    try:
        return os.path.commonpath([base_path, target_path]) == base_path
    except ValueError:
        return False


def repo_root() -> Path:
    """Return the repository root that contains the ``src`` layout."""
    return normalize(Path(__file__).resolve().parents[2])


def _env_path(name: str) -> Optional[Path]:
    raw = _env(name)
    return Path(raw).expanduser() if raw else None


def _first_existing(candidates: list[Path]) -> Optional[Path]:
    for candidate in candidates:
        if candidate.is_dir():
            return normalize(candidate)
    return None


def _default_development_bases() -> list[Path]:
    """Locations that historically held the ConsolidatedDevelopment tree."""
    home = user_home()
    return [
        home / "OneDrive" / "ConsolidatedDevelopment",
        home / "Documents" / "JayLang085MR4" / "OneDrive" / "ConsolidatedDevelopment",
        home / "StudioProjects",
    ]


def development_bases() -> list[Path]:
    """Return the ordered list of roots searched for sibling repositories.

    The ``ORCHESTRATOR_DEVELOPMENT_BASE`` override, when set, replaces the
    built-in defaults entirely. Only actual development roots are returned.
    The repository root is the EDIT confinement fallback, not a development
    base, so it cannot be visited twice during discovery.
    """
    override = _env_path("ORCHESTRATOR_DEVELOPMENT_BASE")
    if override is not None:
        return [override]
    return _default_development_bases()


def allowed_base() -> Path:
    """Return the directory that EDIT task ``file_path`` values are confined to.

    Resolution order: the ``ORCHESTRATOR_ALLOWED_BASE`` override, then the
    first existing development base. When none exist the repository root
    is used so that confinement still applies to a real directory.
    """
    override = _env_path("ORCHESTRATOR_ALLOWED_BASE")
    if override is not None:
        return normalize(override)
    found = _first_existing(development_bases())
    return found if found is not None else repo_root()


def recovery_repo_candidates() -> list[Path]:
    """Return every location that may hold a recovery repository."""
    override = _env_path("ORCHESTRATOR_RECOVERY_REPO")
    if override is not None:
        return [override]

    candidates: list[Path] = []
    for base in development_bases():
        for name in RECOVERY_REPO_NAMES:
            candidates.append(base / name)
        candidates.append(base / "FoundRepos" / "MasterRecovery2")
    return candidates


def recovery_repo() -> Path:
    """Return the recovery repository to operate on.

    Resolution order: the ``ORCHESTRATOR_RECOVERY_REPO`` override, then the
    first existing candidate, then the repository root. The final fallback
    keeps callers free of ``"."`` style paths that would otherwise depend
    on the process working directory.
    """
    override = _env_path("ORCHESTRATOR_RECOVERY_REPO")
    if override is not None:
        return normalize(override)
    found = _first_existing(recovery_repo_candidates())
    return found if found is not None else repo_root()


def telemetry_log_file() -> Path:
    """Return the telemetry JSONL sink used by ``/telemetry`` routes.

    Resolution order: the ``ORCHESTRATOR_TELEMETRY_LOG`` override, then
    ``<user home>/logs/telemetry.jsonl``. The engine must never write to a
    hard-coded authoring-machine directory.
    """
    override = _env_path("ORCHESTRATOR_TELEMETRY_LOG")
    if override is not None:
        return normalize(override)
    return user_home() / "logs" / "telemetry.jsonl"