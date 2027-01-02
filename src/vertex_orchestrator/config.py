"""Vertex AI, Ollama fallback, and OpenRouter configuration for enterprise agent connections."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean env var (accepts 1/true/yes, case-insensitive)."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_str(name: str, default: str) -> str:
    """Read a string env var; blank or whitespace-only values use ``default``."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw


def _default_ollama_endpoint() -> str:
    return _env_str("OLLAMA_HOST", "127.0.0.1:11434")


def _default_ollama_model_mapping() -> dict:
    """Default Ollama model mapping, overridable per task type via env.

    ``OLLAMA_MODEL_ANALYSIS`` / ``OLLAMA_MODEL_CONVERSATION`` /
    ``OLLAMA_MODEL_EDIT`` each override one slot; unspecified slots keep
    the documented gemma4 fleet defaults.
    """
    return {
        "analysis": _env_str("OLLAMA_MODEL_ANALYSIS", "gemma4:31b"),
        "conversation": _env_str("OLLAMA_MODEL_CONVERSATION", "gemma4:26b"),
        "edit": _env_str("OLLAMA_MODEL_EDIT", "gemma4:26b"),
    }


@dataclass
class VertexAIConfig:
    """Configuration for routing agent requests through Google Vertex AI.

    Holds the Google Cloud project boundary, model selection, and
    produces the model-string formats that CrewAI, AutoGen, and Aider
    each expect.

    ``fallback_enabled`` (default True) controls whether the
    orchestrator automatically retries failed Vertex AI requests on a
    local Ollama instance.
    """

    project_id: str = ""
    location: str = ""
    model: str = "gemini-2.5-pro"
    temperature: float = 0.2
    fallback_enabled: bool = True

    def __post_init__(self) -> None:
        if not self.project_id:
            raise ValueError("project_id is required")
        if not self.location:
            raise ValueError("location is required")

    @property
    def crewai_model_string(self) -> str:
        """Model string prefixed with vertex_ai/ for CrewAI's LLM class."""
        return f"vertex_ai/{self.model}"

    @property
    def aider_model_string(self) -> str:
        """Model string prefixed with vertex_ai/ for Aider CLI."""
        return f"vertex_ai/{self.model}"

    @property
    def autogen_config_entry(self) -> dict:
        """Config dict for AutoGen's config_list with google api_type."""
        return {
            "model": self.model,
            "api_type": "google",
        }

    @property
    def ollama_fallback(self) -> "OllamaConfig":
        """Convenience property: build the corresponding OllamaConfig."""
        return OllamaConfig.from_vertex_config(self)


@dataclass
class OllamaConfig:
    """Configuration for routing agent requests through a local Ollama instance.

    Used as a fallback when Vertex AI is unavailable or rate-limited.
    Each ``TaskType`` maps to a local Ollama model name, so the
    orchestrator can select a model appropriate to the task without
    re-negotiating the Vertex AI model string.
    """

    endpoint: str = field(
        default_factory=lambda: _default_ollama_endpoint()
    )
    temperature: float = 0.2
    # ``think`` toggles Ollama's thinking mode for models that support it
    # (OLLAMA_THINK env var). Passed to litellm only when True.
    think: bool = field(
        default_factory=lambda: _env_bool("OLLAMA_THINK")
    )
    # Defaults restored to the documented gemma4 fleet (matches tests,
    # ClineConfig's default, and server.py's SSE fallback model). Each
    # slot can be overridden via OLLAMA_MODEL_* env vars — see
    # _default_ollama_model_mapping.
    model_mapping: dict = field(
        default_factory=_default_ollama_model_mapping
    )

    def __post_init__(self) -> None:
        if not self.endpoint:
            raise ValueError("endpoint is required")
        if not self.model_mapping:
            raise ValueError("model_mapping is required")

    @classmethod
    def from_vertex_config(cls, vertex_config: VertexAIConfig) -> "OllamaConfig":
        """Build an OllamaConfig that mirrors a VertexAIConfig's settings."""
        return cls(
            temperature=vertex_config.temperature,
        )

    def model_for(self, task_type_value: str) -> str:
        """Return the Ollama model name for a given TaskType string value."""
        key = task_type_value.lower()
        if key not in self.model_mapping:
            raise ValueError(
                f"No Ollama model mapped for task type {task_type_value!r}; "
                f"available: {list(self.model_mapping)}"
            )
        return self.model_mapping[key]

    @property
    def api_base(self) -> str:
        """The Ollama OpenAI-compatible API base URL."""
        ep = self.endpoint
        if not ep.startswith("http://") and not ep.startswith("https://"):
            ep = f"http://{ep}"
        return ep

    @property
    def litellm_model_prefix(self) -> str:
        """The litellm model prefix for Ollama (``ollama/``)."""
        return "ollama"


@dataclass
class OpenRouterConfig:
    """Configuration for routing agent requests through OpenRouter.

    Provides access to hundreds of models (Claude 3.5 Sonnet, DeepSeek R1/V3,
    Llama 3.3, Gemini 2.5) via OpenAI-compatible endpoints with automated
    load balancing and fallback.
    """

    api_key: str = field(default_factory=lambda: os.environ.get("OPENROUTER_API_KEY", ""))
    base_url: str = "https://openrouter.ai/api/v1"
    model: str = "google/gemma-4-31b-it:free"
    site_url: str = "https://208fenceandgate.com"
    app_name: str = "ContractorOS-VertexOrchestrator"
    temperature: float = 0.2

    @property
    def headers(self) -> dict[str, str]:
        """Headers required by OpenRouter for ranking and attribution."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": self.site_url,
            "X-Title": self.app_name,
            "Content-Type": "application/json",
        }
        return headers

    @property
    def crewai_model_string(self) -> str:
        """Model string formatted for CrewAI's OpenAI-compatible router."""
        return f"openrouter/{self.model}"

    @property
    def aider_model_string(self) -> str:
        """Model string formatted for Aider CLI via OpenRouter."""
        return f"openrouter/{self.model}"

    @property
    def autogen_config_entry(self) -> dict:
        """Config dict for AutoGen config_list pointing to OpenRouter."""
        return {
            "model": self.model,
            "base_url": self.base_url,
            "api_key": self.api_key,
            "api_type": "openai",
        }