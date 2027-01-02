"""Tests for OllamaConfig — the local Ollama fallback configuration."""
import pytest
from vertex_orchestrator.config import OllamaConfig, VertexAIConfig

_OLLAMA_ENV_VARS = (
    "OLLAMA_HOST",
    "OLLAMA_MODEL_ANALYSIS",
    "OLLAMA_MODEL_CONVERSATION",
    "OLLAMA_MODEL_EDIT",
    "OLLAMA_THINK",
)


@pytest.fixture(autouse=True)
def _clean_ollama_env(monkeypatch):
    """Keep these tests hermetic: strip any machine-local OLLAMA_* env."""
    for name in _OLLAMA_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


class TestOllamaConfigCreation:
    """OllamaConfig creation, defaults, and validation."""

    def test_creates_config_with_defaults(self):
        """OllamaConfig should create with sensible defaults."""
        cfg = OllamaConfig()
        assert cfg.endpoint == "127.0.0.1:11434"
        assert cfg.temperature == 0.2

    def test_default_model_mapping(self):
        """Default model mapping should map task types to Ollama models."""
        cfg = OllamaConfig()
        assert cfg.model_mapping["analysis"] == "gemma4:31b"
        assert cfg.model_mapping["conversation"] == "gemma4:26b"
        assert cfg.model_mapping["edit"] == "gemma4:26b"

    def test_custom_endpoint(self):
        """Custom endpoint should be stored."""
        cfg = OllamaConfig(endpoint="192.168.1.100:11434")
        assert cfg.endpoint == "192.168.1.100:11434"

    def test_missing_endpoint_raises(self):
        """Empty endpoint should raise ValueError."""
        with pytest.raises(ValueError, match="endpoint"):
            OllamaConfig(endpoint="")

    def test_empty_model_mapping_raises(self):
        """Empty model_mapping should raise ValueError."""
        with pytest.raises(ValueError, match="model_mapping"):
            OllamaConfig(model_mapping={})

    def test_api_base_adds_scheme(self):
        """api_base should prepend http:// if no scheme present."""
        cfg = OllamaConfig(endpoint="127.0.0.1:11434")
        assert cfg.api_base == "http://127.0.0.1:11434"

    def test_api_base_preserves_scheme(self):
        """api_base should not double-prefix an existing scheme."""
        cfg = OllamaConfig(endpoint="https://ollama.example.com:11434")
        assert cfg.api_base == "https://ollama.example.com:11434"


class TestOllamaConfigFromVertexConfig:
    """from_vertex_config factory should mirror Vertex settings."""

    def test_inherits_temperature(self):
        """from_vertex_config should inherit temperature from Vertex config."""
        vertex = VertexAIConfig(
            project_id="p", location="us-central1", temperature=0.7
        )
        ollama = OllamaConfig.from_vertex_config(vertex)
        assert ollama.temperature == 0.7

    def test_uses_default_endpoint(self):
        """from_vertex_config should use the default Ollama endpoint."""
        vertex = VertexAIConfig(project_id="p", location="us-central1")
        ollama = OllamaConfig.from_vertex_config(vertex)
        assert ollama.endpoint == "127.0.0.1:11434"

    def test_uses_default_model_mapping(self):
        """from_vertex_config should use the default model mapping."""
        vertex = VertexAIConfig(project_id="p", location="us-central1")
        ollama = OllamaConfig.from_vertex_config(vertex)
        assert ollama.model_mapping["analysis"] == "gemma4:31b"

    def test_vertex_config_ollama_fallback_property(self):
        """VertexAIConfig.ollama_fallback should produce an OllamaConfig."""
        vertex = VertexAIConfig(project_id="p", location="us-central1", temperature=0.5)
        ollama = vertex.ollama_fallback
        assert isinstance(ollama, OllamaConfig)
        assert ollama.temperature == 0.5


class TestOllamaConfigModelFor:
    """model_for() should return the correct Ollama model for a task type."""

    def test_analysis_returns_gemma4_31b(self):
        cfg = OllamaConfig()
        assert cfg.model_for("analysis") == "gemma4:31b"

    def test_conversation_returns_gemma4_26b(self):
        cfg = OllamaConfig()
        assert cfg.model_for("conversation") == "gemma4:26b"

    def test_edit_returns_gemma4_26b(self):
        cfg = OllamaConfig()
        assert cfg.model_for("edit") == "gemma4:26b"

    def test_case_insensitive(self):
        """model_for should accept uppercase task type values."""
        cfg = OllamaConfig()
        assert cfg.model_for("ANALYSIS") == "gemma4:31b"

    def test_unknown_task_type_raises(self):
        """Unknown task type should raise ValueError."""
        cfg = OllamaConfig()
        with pytest.raises(ValueError, match="No Ollama model mapped"):
            cfg.model_for("unknown")


class TestVertexAIConfigFallbackFlag:
    """VertexAIConfig should support fallback_enabled flag."""

    def test_fallback_defaults_to_true(self):
        """fallback_enabled should default to True."""
        cfg = VertexAIConfig(project_id="p", location="us-central1")
        assert cfg.fallback_enabled is True

    def test_fallback_can_be_disabled(self):
        """fallback_enabled should be settable to False."""
        cfg = VertexAIConfig(
            project_id="p", location="us-central1", fallback_enabled=False
        )
        assert cfg.fallback_enabled is False


class TestOllamaConfigEnvOverrides:
    """OLLAMA_* env vars should override host, model mapping, and think flag.

    These are read at construction time (dataclass default factories), so a
    plain ``OllamaConfig()``, ``from_vertex_config()``, and every downstream
    consumer (orchestrator fallback, server ``/fallback/status``) all honor
    the same overrides.
    """

    def test_ollama_host_overrides_endpoint(self, monkeypatch):
        monkeypatch.setenv("OLLAMA_HOST", "10.0.0.5:11434")
        cfg = OllamaConfig()
        assert cfg.endpoint == "10.0.0.5:11434"
        assert cfg.api_base == "http://10.0.0.5:11434"

    def test_model_env_vars_override_mapping_slots(self, monkeypatch):
        monkeypatch.setenv("OLLAMA_MODEL_ANALYSIS", "gemma4-agentic")
        monkeypatch.setenv("OLLAMA_MODEL_CONVERSATION", "qwen35-fast")
        monkeypatch.setenv("OLLAMA_MODEL_EDIT", "qwen35-fast")
        cfg = OllamaConfig()
        assert cfg.model_mapping == {
            "analysis": "gemma4-agentic",
            "conversation": "qwen35-fast",
            "edit": "qwen35-fast",
        }

    def test_partial_env_override_keeps_other_defaults(self, monkeypatch):
        """Slots without an env var keep the documented gemma4 defaults."""
        monkeypatch.setenv("OLLAMA_MODEL_ANALYSIS", "gemma4-agentic")
        cfg = OllamaConfig()
        assert cfg.model_mapping["analysis"] == "gemma4-agentic"
        assert cfg.model_mapping["conversation"] == "gemma4:26b"
        assert cfg.model_mapping["edit"] == "gemma4:26b"

    def test_think_env_var_true(self, monkeypatch):
        for value in ("1", "true", "YES", "on"):
            monkeypatch.setenv("OLLAMA_THINK", value)
            assert OllamaConfig().think is True

    def test_think_env_var_false_or_unset(self, monkeypatch):
        assert OllamaConfig().think is False
        for value in ("0", "false", "no", "off", ""):
            monkeypatch.setenv("OLLAMA_THINK", value)
            assert OllamaConfig().think is False

    def test_from_vertex_config_honors_env_overrides(self, monkeypatch):
        """The orchestrator's fallback builder must see the same overrides."""
        monkeypatch.setenv("OLLAMA_HOST", "127.0.0.1:11434")
        monkeypatch.setenv("OLLAMA_MODEL_ANALYSIS", "gemma4-agentic")
        vertex = VertexAIConfig(project_id="p", location="us-central1")
        ollama = OllamaConfig.from_vertex_config(vertex)
        assert ollama.endpoint == "127.0.0.1:11434"
        assert ollama.model_mapping["analysis"] == "gemma4-agentic"

    def test_explicit_mapping_beats_env(self, monkeypatch):
        monkeypatch.setenv("OLLAMA_MODEL_ANALYSIS", "gemma4-agentic")
        cfg = OllamaConfig(model_mapping={"analysis": "gemma4:31b"})
        assert cfg.model_mapping["analysis"] == "gemma4:31b"


class TestOllamaConfigBlankEnvTreatedAsUnset:
    """Blank or whitespace-only OLLAMA_* values should fall back to defaults."""

    @pytest.mark.parametrize("value", ("", "   ", "\t"))
    def test_blank_ollama_host_uses_default_endpoint(self, monkeypatch, value):
        monkeypatch.setenv("OLLAMA_HOST", value)
        cfg = OllamaConfig()
        assert cfg.endpoint == "127.0.0.1:11434"

    @pytest.mark.parametrize(
        "env_name,default",
        (
            ("OLLAMA_MODEL_ANALYSIS", "gemma4:31b"),
            ("OLLAMA_MODEL_CONVERSATION", "gemma4:26b"),
            ("OLLAMA_MODEL_EDIT", "gemma4:26b"),
        ),
    )
    @pytest.mark.parametrize("value", ("", "   ", "\t"))
    def test_blank_model_env_uses_slot_default(
        self, monkeypatch, env_name, default, value
    ):
        monkeypatch.setenv(env_name, value)
        cfg = OllamaConfig()
        assert cfg.model_mapping[env_name.removeprefix("OLLAMA_MODEL_").lower()] == default

    @pytest.mark.parametrize("value", ("", "   ", "\t"))
    def test_blank_ollama_think_defaults_false(self, monkeypatch, value):
        monkeypatch.setenv("OLLAMA_THINK", value)
        assert OllamaConfig().think is False

    def test_non_blank_env_values_still_apply(self, monkeypatch):
        monkeypatch.setenv("OLLAMA_HOST", "10.0.0.5:11434")
        monkeypatch.setenv("OLLAMA_MODEL_ANALYSIS", "custom-analysis")
        monkeypatch.setenv("OLLAMA_THINK", "true")
        cfg = OllamaConfig()
        assert cfg.endpoint == "10.0.0.5:11434"
        assert cfg.model_mapping["analysis"] == "custom-analysis"
        assert cfg.think is True