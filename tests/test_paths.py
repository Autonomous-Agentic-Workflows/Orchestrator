"""Tests for centralized path resolution and EDIT path confinement."""
from pathlib import Path

from vertex_orchestrator import paths


class TestNormalize:
    """Normalization must be absolute, symlink-free, and ..-collapsed."""

    def test_normalize_returns_absolute_path(self, tmp_path):
        """normalize should collapse a relative path to an absolute one."""
        assert paths.normalize("some/relative/file.txt").is_absolute()

    def test_normalize_collapses_parent_traversal(self, tmp_path):
        """normalize should collapse '..' segments during resolution."""
        base = tmp_path / "base"
        base.mkdir()
        target = base / ".." / "escape.txt"
        assert paths.normalize(target) == paths.normalize(tmp_path / "escape.txt")

    def test_normalize_strips_extended_length_prefix(self):
        """Windows \\\\?\\ paths should compare equal to drive-letter paths."""
        extended = "\\\\?\\C:\\Users\\jayla\\OneDrive\\ConsolidatedDevelopment\\a.py"
        plain = "C:\\Users\\jayla\\OneDrive\\ConsolidatedDevelopment\\a.py"
        assert paths.normalize(extended) == paths.normalize(plain)


class TestIsWithin:
    """EDIT confinement must accept only genuine descendants of the base."""

    def test_child_path_is_within_base(self, tmp_path):
        """A file inside the base should be permitted."""
        base = tmp_path / "base"
        base.mkdir()
        assert paths.is_within(base, base / "src" / "auth.py") is True

    def test_base_itself_is_within_base(self, tmp_path):
        """The base directory itself should be permitted."""
        base = tmp_path / "base"
        base.mkdir()
        assert paths.is_within(base, base) is True

    def test_sibling_prefix_directory_is_rejected(self, tmp_path):
        """A sibling sharing a name prefix must not pass the confinement check."""
        base = tmp_path / "base"
        base.mkdir()
        evil = tmp_path / "base-evil"
        evil.mkdir()
        assert paths.is_within(base, evil / "secrets.txt") is False

    def test_parent_traversal_is_rejected(self, tmp_path):
        """A path escaping via '..' must not pass the confinement check."""
        base = tmp_path / "base"
        base.mkdir()
        escape = base / ".." / ".." / "secrets.txt"
        assert paths.is_within(base, escape) is False

    def test_sibling_reached_via_traversal_is_rejected(self, tmp_path):
        """Resolving to a sibling prefix via '..' must not pass."""
        base = tmp_path / "base"
        base.mkdir()
        escape = base / ".." / "base-evil" / "secrets.txt"
        assert paths.is_within(base, escape) is False

    def test_unrelated_directory_is_rejected(self, tmp_path):
        """A path outside the base tree must not pass."""
        base = tmp_path / "base"
        base.mkdir()
        other = tmp_path / "other"
        other.mkdir()
        assert paths.is_within(base, other / "x.txt") is False


class TestAllowedBase:
    """The EDIT confinement root honors ORCHESTRATOR_ALLOWED_BASE."""

    def test_env_override_wins(self, tmp_path, monkeypatch):
        """ORCHESTRATOR_ALLOWED_BASE should take precedence over defaults."""
        target = tmp_path / "allowed"
        target.mkdir()
        monkeypatch.setenv("ORCHESTRATOR_ALLOWED_BASE", str(target))
        assert paths.allowed_base() == paths.normalize(target)

    def test_resolves_to_an_existing_directory(self, monkeypatch):
        """With no override, allowed_base must point at a real directory."""
        monkeypatch.delenv("ORCHESTRATOR_ALLOWED_BASE", raising=False)
        assert paths.allowed_base().is_dir()

    def test_blank_env_override_is_ignored(self, tmp_path, monkeypatch):
        """An empty ORCHESTRATOR_ALLOWED_BASE should behave like unset."""
        monkeypatch.setenv("ORCHESTRATOR_ALLOWED_BASE", "   ")
        blank_resolved = paths.allowed_base()
        monkeypatch.delenv("ORCHESTRATOR_ALLOWED_BASE", raising=False)
        unset_resolved = paths.allowed_base()
        assert blank_resolved == unset_resolved
        assert blank_resolved.is_absolute()
        assert blank_resolved.is_dir()


class TestDevelopmentBases:
    """Development discovery must not duplicate the repository root."""

    def test_repo_root_is_only_an_allowed_base_fallback(self, tmp_path, monkeypatch):
        monkeypatch.setattr(paths, "user_home", lambda: tmp_path)
        monkeypatch.delenv("ORCHESTRATOR_DEVELOPMENT_BASE", raising=False)
        monkeypatch.delenv("ORCHESTRATOR_ALLOWED_BASE", raising=False)

        assert paths.repo_root() not in paths.development_bases()
        assert paths.allowed_base() == paths.repo_root()


class TestRecoveryRepo:
    """Recovery repository lookup honors explicit overrides."""

    def test_env_override_wins(self, tmp_path, monkeypatch):
        """ORCHESTRATOR_RECOVERY_REPO should take precedence over discovery."""
        target = tmp_path / "recovery"
        target.mkdir()
        monkeypatch.setenv("ORCHESTRATOR_RECOVERY_REPO", str(target))
        assert paths.recovery_repo() == paths.normalize(target)

    def test_fallback_is_never_a_bare_relative_path(self, monkeypatch):
        """Discovery must never return '.', which depends on the working dir."""
        monkeypatch.delenv("ORCHESTRATOR_RECOVERY_REPO", raising=False)
        resolved = paths.recovery_repo()
        assert resolved.is_absolute()
        assert str(resolved) != "."

    def test_candidates_are_absolute(self, monkeypatch):
        """Every candidate should be an absolute path."""
        monkeypatch.delenv("ORCHESTRATOR_RECOVERY_REPO", raising=False)
        assert all(c.is_absolute() for c in paths.recovery_repo_candidates())


class TestUserHome:
    """Home resolution must tolerate unset or blank environment variables."""

    def test_blank_env_vars_do_not_produce_relative_home(self, monkeypatch):
        """Blank USERPROFILE/HOME should fall back to a real home directory."""
        monkeypatch.setenv("USERPROFILE", "  ")
        monkeypatch.setenv("HOME", "")
        assert paths.user_home().is_absolute()

    def test_userprofile_is_used_when_set(self, monkeypatch):
        """USERPROFILE should be preferred on Windows."""
        monkeypatch.setenv("USERPROFILE", r"C:\Users\jayla")
        assert paths.user_home() == Path(r"C:\Users\jayla")


class TestRepoRoot:
    """The repo root anchor should contain the src layout."""

    def test_repo_root_contains_src_and_pyproject(self):
        """repo_root should resolve to the project root, not the package dir."""
        root = paths.repo_root()
        assert (root / "src").is_dir()
        assert (root / "pyproject.toml").is_file()

class TestTelemetryLog:
    """The telemetry JSONL sink resolves through paths, never a hardcode."""

    def test_override_wins(self, monkeypatch, tmp_path):
        monkeypatch.setenv("ORCHESTRATOR_TELEMETRY_LOG", str(tmp_path / "t.jsonl"))
        assert paths.telemetry_log_file() == paths.normalize(tmp_path / "t.jsonl")

    def test_default_is_under_user_home(self, monkeypatch):
        monkeypatch.delenv("ORCHESTRATOR_TELEMETRY_LOG", raising=False)
        assert paths.telemetry_log_file() == paths.user_home() / "logs" / "telemetry.jsonl"
